"""Teaching/eval loop for the NVIDIA reviewer. Builds H4 candle cases whose correct answer is known (checked by an
independent reference solver), asks the model the breakout question using the SAME teaching it gets in production
(ai_review.sources()), grades the answers and prints where it goes wrong. Never touches the trading bot, the
database or Telegram."""
import argparse, json, os, random, re, sys
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import requests
from . import ai_review as ar

KINDS = ('WITH_ENTRY', 'WAIT_RETRACE', 'SWEEP_ONLY', 'NO_TAP')
VERDICT = {'WITH_ENTRY': 'BREAKOUT_WITH_ENTRY', 'WAIT_RETRACE': 'BREAKOUT_WAIT_RETEST',
           'SWEEP_ONLY': 'NO_BREAKOUT', 'NO_TAP': 'NO_TAP'}


def make_case(seed, kind=None, side=None):
    """One case: finished H4 candles + the daily level that is said to be tapped. Bearish geometry is built first,
    bullish cases are its exact mirror."""
    r = random.Random(seed)
    kind = kind or r.choice(KINDS)
    side = side or r.choice(('SELL', 'BUY'))
    base = r.choice([106.0, 1.0850, 2650.0, 152.3, 0.6650, 1.3320, 94.1])
    atr = base * r.uniform(0.0014, 0.0030)
    nd = 3 if base > 50 else 5
    cs = []

    def add(o, c, wu=None, wl=None):
        hi = max(o, c) + (r.uniform(.05, .35) * atr if wu is None else wu)
        lo = min(o, c) - (r.uniform(.05, .35) * atr if wl is None else wl)
        cs.append(dict(open=o, high=hi, low=lo, close=c))
        return c

    price = base
    for _ in range(r.randint(6, 10)):                       # noise before the structure
        body = r.uniform(.15, .8) * atr * r.choice((-1, 1))
        price = add(price, price + body)
    o = price
    v_level = add(o, o - r.uniform(.5, 1.0) * atr)          # R1: red candle, its close is the V level
    price = v_level
    price = add(price + r.uniform(-.05, .05) * atr, price + r.uniform(.6, 1.2) * atr)   # G1: green, V completes
    for _ in range(r.randint(1, 3)):                        # rally: only green candles
        price = add(price + r.uniform(-.03, .03) * atr, price + r.uniform(.5, 1.1) * atr)
    top = max(c['high'] for c in cs)
    level = top + r.uniform(.2, .5) * atr                   # daily key level above the rally
    if kind != 'NO_TAP' and r.random() < .35:               # an old touch of the same level, long before the real tap
        cs[0]['high'] = level + r.uniform(.05, .3) * atr
    t_open = price + r.uniform(-.05, .05) * atr
    if kind == 'NO_TAP':                                    # wick stops short of the daily level
        hi = level - r.uniform(.15, .45) * atr
        cs.append(dict(open=t_open, high=hi, low=t_open - r.uniform(.4, .9) * atr, close=t_open - r.uniform(.2, .5) * atr))
    else:                                                   # tap: wick through the level, close back below it
        cs.append(dict(open=t_open, high=level + r.uniform(.1, .4) * atr, low=t_open - r.uniform(.3, .7) * atr,
                       close=min(t_open - r.uniform(.05, .3) * atr, level - r.uniform(.3, .6) * atr)))
    price = cs[-1]['close']
    floor = v_level + .3 * atr                              # closes stay above the V level until the breakout

    def drift(n, lo_limit):
        nonlocal price
        for _ in range(n):
            tgt = max(lo_limit, price - r.uniform(.05, .35) * atr)
            price = add(price, tgt if r.random() < .8 else price + r.uniform(0, .15) * atr)
            price = max(price, lo_limit)
            cs[-1]['close'] = price
            cs[-1]['low'] = min(cs[-1]['low'], price)
            cs[-1]['high'] = max(cs[-1]['high'], cs[-1]['open'], price)

    if kind == 'SWEEP_ONLY':
        drift(r.randint(1, 2), floor)
        for _ in range(r.randint(2, 3)):                    # wicks pierce the V level, closes stay above it
            o2 = price
            c2 = v_level + r.uniform(.08, .35) * atr
            cs.append(dict(open=o2, high=max(o2, c2) + r.uniform(.05, .2) * atr, low=v_level - r.uniform(.1, .4) * atr, close=c2))
            price = c2
        price = add(price, price + r.uniform(.05, .3) * atr)
    else:
        drift(r.randint(0, 2), floor)
        b_open = price
        price = add(b_open, v_level - r.uniform(.4, .9) * atr, wu=r.uniform(.03, .12) * atr)   # BREAK: body closes below V
        if kind in ('WITH_ENTRY', 'NO_TAP') and not (kind == 'NO_TAP' and r.random() < .5):
            rt_open = price + r.uniform(0, .1) * atr
            rt_close = min(v_level - r.uniform(.1, .3) * atr, rt_open + r.uniform(.2, .5) * atr)
            cs.append(dict(open=rt_open, high=v_level + r.uniform(.03, .2) * atr, low=rt_open - r.uniform(.03, .1) * atr, close=rt_close))
            price = rt_close
            rj_open = price - r.uniform(0, .05) * atr
            rj_close = cs[-1]['low'] - r.uniform(.2, .6) * atr
            cs.append(dict(open=rj_open, high=rj_open + r.uniform(.03, .1) * atr, low=rj_close - r.uniform(.03, .15) * atr, close=rj_close))
            price = rj_close
            for _ in range(r.randint(1, 3)):
                price = add(price, price - r.uniform(.2, .6) * atr, wu=r.uniform(.02, .1) * atr)
        else:                                               # no retest yet: keep going down, never back to the level
            for _ in range(r.randint(1, 2)):
                price = add(price, price - r.uniform(.15, .5) * atr, wu=r.uniform(.02, .1) * atr)
    for c in cs:                                            # a candle's range always contains its body
        c['high'] = max(c['high'], c['open'], c['close'])
        c['low'] = min(c['low'], c['open'], c['close'])
    if side == 'BUY':                                       # exact mirror around the base price
        m = lambda x: 2 * base - x
        cs = [dict(open=m(c['open']), high=m(c['low']), low=m(c['high']), close=m(c['close'])) for c in cs]
        level = m(level)
    t0 = pd.Timestamp('2026-11-03T02:00:00Z') + pd.Timedelta(hours=4 * r.randint(0, 70))
    rows = []
    for i, c in enumerate(cs, 1):
        st = t0 + pd.Timedelta(hours=4 * (i - 1))
        rows.append(dict(n=i, start=st.strftime('%Y-%m-%dT%H:%M:%S.000Z'), **{k: round(v, nd) for k, v in c.items()}))
    return dict(seed=seed, kind=kind, side=side, level=round(level, nd), atr=atr, candles=rows, base=base,
                nd=nd, pair=r.choice(('AUDJPY', 'EURUSD', 'XAUUSD', 'GBPJPY', 'AUDUSD', 'GBPUSD', 'USDCAD')))


def solve(case, tol=0.0):
    """Reference answer straight from the rules (independent of the generator): returns dict with verdict and the
    candle numbers the model is asked for."""
    cs = [dict(c) for c in case['candles']]
    level = case['level']
    if case['side'] == 'BUY':
        m = lambda x: 2 * case['base'] - x
        cs = [dict(c, open=m(c['open']), high=m(c['low']), low=m(c['high']), close=m(c['close'])) for c in cs]
        level = m(level)
    touch = [i for i, c in enumerate(cs) if c['high'] >= level - tol]      # tol: brokers quote slightly different prices
    tap = None
    if touch:                                               # the MOST RECENT approach: last touching candle, back to the start of its cluster
        tap = touch[-1]
        while tap - 1 in touch:
            tap -= 1
    if tap is None or cs[tap]['close'] >= level + tol:
        return dict(verdict='NO_TAP', tap=None, shape=None, brk=None, rej=None)
    v = None
    for j in range(tap - 2, -1, -1):                        # last red candle followed by a green one, before the tap
        if cs[j]['close'] < cs[j]['open'] and cs[j + 1]['close'] > cs[j + 1]['open']:
            v = j
            break
    if v is None:
        return dict(verdict='NO_TAP', tap=None, shape=None, brk=None, rej=None)
    shape = cs[v]['close']
    shown = 2 * case['base'] - shape if case['side'] == 'BUY' else shape   # reported in the case's own prices
    brk = next((k for k in range(tap + 1, len(cs)) if cs[k]['close'] < shape), None)
    if brk is None:
        return dict(verdict='NO_BREAKOUT', tap=tap + 1, shape=shown, brk=None, rej=None)
    for k in range(brk + 1, len(cs) - 1):                   # retest that wicks into the level, then a rejecting candle
        if cs[k]['high'] >= shape and cs[k]['close'] < shape and cs[k + 1]['close'] < cs[k]['low']:
            return dict(verdict='BREAKOUT_WITH_ENTRY', tap=tap + 1, shape=shown, brk=brk + 1, rej=k + 2)
    return dict(verdict='BREAKOUT_WAIT_RETEST', tap=tap + 1, shape=shown, brk=brk + 1, rej=None)


EVAL_SYSTEM = '''You are an independent chart analyst who has studied Kevin King's method from the supplied sources. You are given finished H4 candles (numbered n=1 is the oldest) and a daily key level that is said to have been tapped. Apply the method exactly as the sources teach and answer ONLY with one JSON object:
{"work": ["<step 1: tap check with numbers>", "<step 2: list every red-then-green pair (sell) or green-then-red pair (buy) before the tap by n, then pick the nearest one to the tap>", "<step 3: breakout check>", "<step 4: retest check>"], "tap_candle": <n of the H4 candle that tapped the daily level, or null>, "shape_level": <price of the last opposite-shape (V for a sell, A for a buy) key level formed just before that tap candle, or null>, "breakout_candle": <n of the first candle whose BODY CLOSE is beyond that level after the tap, or null>, "retest_rejection_candle": <n of the candle that rejects the retest of the broken level, or null>, "verdict": "BREAKOUT_WITH_ENTRY" | "BREAKOUT_WAIT_RETEST" | "NO_BREAKOUT" | "NO_TAP", "reasoning": "<=40 words"}
Do the work in the "work" array FIRST, writing the actual numbers, before you fill the other fields. Every candle has a "color" (red = close below open, green = close above open) already worked out for you; use it.
Use only the supplied candles and sources. Sell story: the daily level is resistance above price; buy story: it is support below price.'''


def ask(case, model, thinking=False):
    side = 'bearish (sell)' if case['side'] == 'SELL' else 'bullish (buy)'
    where = 'resistance above price' if case['side'] == 'SELL' else 'support below price'
    user = {'sources': ar.sources(),
            'question': {'pair': case['pair'], 'timeframe': 'H4', 'story': side,
                         'daily_key_level': case['level'], 'level_is': where,
                         'candles': [{**{k: c[k] for k in ('n', 'start', 'open', 'high', 'low', 'close')}, 'color': 'red' if c['close'] < c['open'] else 'green' if c['close'] > c['open'] else 'flat'} for c in case['candles']]}}
    body = {'model': model, 'messages': [{'role': 'system', 'content': EVAL_SYSTEM}, {'role': 'user', 'content': json.dumps(user)}],
            'temperature': .1, 'max_tokens': 12000 if thinking else 2500, 'stream': False,
            'chat_template_kwargs': {'enable_thinking': bool(thinking)}}
    r = requests.post(ar.BASE + '/chat/completions', headers={'Authorization': 'Bearer ' + os.environ['NVIDIA_API_KEY'].strip()}, json=body, timeout=170)
    if not r.ok:
        raise RuntimeError('HTTP ' + str(r.status_code))
    return ar.parse(r.json()['choices'][0]['message'].get('content') or '')


def grade(case, got):
    exp = solve(case)
    tol = .25 * case['atr']
    ok = dict(verdict=got.get('verdict') == exp['verdict'])
    ok['tap'] = (got.get('tap_candle') == exp['tap'])
    if exp['shape'] is not None:
        try:
            ok['level'] = abs(float(got.get('shape_level')) - exp['shape']) <= tol
        except (TypeError, ValueError):
            ok['level'] = False
    if exp['brk'] is not None:
        ok['break'] = got.get('breakout_candle') == exp['brk']
    return exp, ok


def run_case(args):
    case, model, thinking = args
    try:
        got = ask(case, model, thinking)
    except Exception as exc:                                # network / parse failure counts as a miss, with the reason
        return case, None, 'ERROR ' + type(exc).__name__ + ': ' + str(exc)[:100]
    return case, got, None


def real_case(pair, level, side, tail=40):
    """The latest finished H4 candles of a real pair from the saved candle store (the same data the live bot uses)."""
    from . import store, candles
    now = pd.Timestamp.now(tz='UTC')
    try:
        store.update(pair, now=now, days=60, source='ctrader')
        print('fresh candles fetched from cTrader')
    except Exception as exc:
        print('cTrader refresh failed, using the saved candles:', store._safe(exc, 160))
    h = store.load(pair).frame()
    h = h[h.index + pd.Timedelta(hours=1) <= now]
    with candles.market(pair):
        b = ar.closed_bars(h, 'H4', now).tail(tail)
    rows = []
    for i, (_, r) in enumerate(b.iterrows(), 1):
        rows.append(dict(n=i, start=pd.Timestamp(r['start']).strftime('%Y-%m-%dT%H:%M:%S.000Z'),
                         **{k: round(float(r[k]), 3) for k in ('open', 'high', 'low', 'close')}))
    base = sum(c['close'] for c in rows) / len(rows)
    atr = sum(c['high'] - c['low'] for c in rows) / len(rows)
    return dict(seed=0, kind='REAL', side=side, level=level, atr=atr, candles=rows, base=base, nd=3, pair=pair)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=12)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--model', default='')
    ap.add_argument('--thinking', default='0')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--real', default='', help='PAIR:LEVEL:SELL|BUY, e.g. AUDJPY:106.524:SELL')
    a = ap.parse_args(argv)
    model = a.model or ar.VISION[0]
    if a.real:
        pair, lvl, side = a.real.split(':')
        case = real_case(pair.upper(), float(lvl), side.upper())
        exp = solve(case)
        print('REAL', pair, 'level', lvl, side, 'candles', len(case['candles']))
        for c in case['candles']:
            print('  n=%d %s o=%s h=%s l=%s c=%s %s' % (c['n'], c['start'][5:16], c['open'], c['high'], c['low'], c['close'], 'R' if c['close'] < c['open'] else 'G'))
        print('KEY (rules applied by code):', exp)
        got = None
        for think in (a.thinking == '1', a.thinking != '1'):
            try:
                got = ask(case, model, think)
                print('MODEL (thinking=%s):' % think, json.dumps(got)[:1500])
                break
            except Exception as exc:
                print('model call failed', type(exc).__name__, str(exc)[:100])
        if got:
            print('AGREES' if all(grade(case, got)[1].values()) else 'DIFFERS', grade(case, got)[1])
        return
    cases = [make_case(a.seed * 1000 + i, KINDS[i % len(KINDS)]) for i in range(a.n)]   # balanced kinds, both sides
    print('model', model, 'thinking', a.thinking, 'cases', a.n, 'seed', a.seed, flush=True)
    with ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(run_case, [(c, model, a.thinking == '1') for c in cases]))
    tot = {k: [0, 0] for k in KINDS}
    full = 0
    for case, got, err in results:
        exp = solve(case)
        tot[case['kind']][1] += 1
        if got is None:
            print('CASE', case['seed'], case['kind'], case['side'], '->', err)
            continue
        _, ok = grade(case, got)
        good = all(ok.values())
        tot[case['kind']][0] += good
        full += good
        print('CASE', case['seed'], case['kind'], case['side'], 'OK' if good else 'MISS',
              '| expected', exp['verdict'], 'tap', exp['tap'], 'level', None if exp['shape'] is None else round(exp['shape'], case['nd']), 'break', exp['brk'],
              '| got', got.get('verdict'), 'tap', got.get('tap_candle'), 'level', got.get('shape_level'), 'break', got.get('breakout_candle'),
              '| checks', ok)
        if not good:
            print('   WHY:', str(got.get('reasoning'))[:420].replace('\n', ' '))
    print('SUMMARY', 'full-score', full, '/', a.n, {k: '%d/%d' % tuple(v) for k, v in tot.items()}, flush=True)
    os.makedirs('ai-eval-output', exist_ok=True)
    with open('ai-eval-output/results.json', 'w') as f:
        json.dump([dict(seed=c['seed'], kind=c['kind'], side=c['side'], expected=solve(c), got=g, error=e) for c, g, e in results], f, default=str)


if __name__ == '__main__':
    main()
