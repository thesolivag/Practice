"""Matched-entry filter study; research only, not a production strategy change."""
import argparse, csv, json, re
from pathlib import Path
from collections import Counter, defaultdict
from bisect import bisect_left
import numpy as np
import pandas as pd
from .kk_full_replay import PAIRS, END, frame, read, dump, digest, load_pair, outcome
from . import entry, live, candles

ARMS=('entry_only','direction_only','direction_and_no_trade')
TFS=('H1','H2','H4','D')
EXACT_ERL_ARMS = ('direction_no_trade_enforced', 'direction_erl_only_bypass')

def target_for(px, sell, price, stop):
    """Confirmed close pivots identify swings; their wick extremes are liquidity targets.
    Check subsequent H1 wicks as well as completed higher timeframe bars."""
    risk=abs(price-stop); choices=[]
    for tf in ('H4','D'):
        B=px.bars(tf)
        for i,kind,_,known in px.piv(tf):
            if kind!=('L' if sell else 'H'): continue
            level=float(B['low' if sell else 'high'][i])
            reward=price-level if sell else level-price
            if reward<risk or reward<=0: continue
            later=px.h1['start']>=B['end'][i]
            touched=np.any(px.h1['low'][later]<=level) if sell else np.any(px.h1['high'][later]>=level)
            if not touched: choices.append((reward,level,tf,str(B['start'][i]),str(B['end'][known])))
    return min(choices) if choices else None

def fresh_patterns(px, now):
    """Every new confirmation, not the first historical filled entry of a story.
    QM recognition reuses the existing provisional trigger implementation."""
    until=np.datetime64('2262-01-01','ns'); out=[]
    for sell in (False,True):
        side='SELL' if sell else 'BUY'
        # QMR candidate builder needs a story-shaped input; no bias requirement is imposed here.
        # Use a real observed price extreme as its temporary bound; final liquidity target is below.
        H=px.h1
        bound=float(np.min(H['low']) if sell else np.max(H['high']))
        origin=H['start'][0]
        st=dict(story='D',side=side,tap_time=str(origin),confirm_time=str(origin),target=bound)
        for tf in TFS:
            B=px.bars(tf)
            for p in px.pats(tf,sell):
                if B['end'][p['bo']]!=now: continue
                stop,at=entry._stop(p,sell,px.cfg,px.P)
                out.append(dict(tf=tf,model='continuation',entry=float(p['line']),stop=float(stop),stop_at=at,
                                active=now,c1_time=str(B['start'][p['c1']]),side=side))
            got,_=entry._qmr_candidates(px,tf,st,sell,origin,until)
            for c in got:
                if c['active']==now: out.append({**c,'side':side})
    return out

def scan(root,out,group,month):
    config=read(root/'config.json')
    cfg={**entry.DEFAULT,**config['ecfg'],'max_stop_pips':float('inf'),'causal_open_horizon':True,
         'story_cfg':{**entry.STORY_DEFAULT,**config['cfg']},'entry_tfs':{'D':TFS},'min_rr_tp2':0.0,'enumerate_qm_triggers':True}
    lo=pd.Timestamp(month+'-01',tz='UTC');hi=min(lo+pd.offsets.MonthBegin(1),END)
    for pair in PAIRS[group*3:group*3+3]:
        raw=load_pair(root,pair)
        if raw is None: dump(out/(pair+'-'+month+'.json'),dict(pair=pair,unavailable=True,signals=[]));continue
        h=frame(raw);clocks=h.index+pd.Timedelta(hours=1);clocks=clocks[(clocks>=lo)&(clocks<hi)]
        signals=[];audit=[];seen=set();counts=Counter();memo={};original=entry.resample
        for n,now in enumerate(clocks):
            prefix=h[(h.index+pd.Timedelta(hours=1)<=now)&(h.index>=now-pd.Timedelta(days=live.HISTORY_DAYS))]
            with candles.market(pair):
                biases=live.pair_state(pair,prefix,now,live.state_stories(config['stories'],config['cfg']),config['cfg'],memo)
                confirmed=[b for b in biases if b['story'] in config['stories'] and b['status']=='CONFIRMED']
                entry.resample=lambda data,tf:original(live.drop_forming(data,tf,now),tf)
                try:
                    cfg["candidate_active_at"]=np.datetime64(now.tz_convert(None),"ns")
                    px=entry._Pair(pair,prefix,cfg)
                    fresh=fresh_patterns(px,np.datetime64(now.tz_convert(None),'ns'))
                    legacy=[]
                    detailed=pair=='GBPUSD' and pd.Timestamp('2026-02-09',tz='UTC')<=now<pd.Timestamp('2026-02-17',tz='UTC')
                    if detailed:
                        src=[b['_story'] for b in confirmed if not b.get('no_trade') and b.get('_story')]
                        legacy=entry.find_entries(pair,prefix,src,cfg=config['ecfg']|{'max_stop_pips':float('inf'),'causal_open_horizon':True},story_cfg=config['cfg'],sim=False)
                    for c in fresh:
                        sell=c['side']=='SELL';risk=(c['stop']-c['entry']) if sell else (c['entry']-c['stop'])
                        if risk<=0: counts['invalid_stop']+=1;continue
                        if pair in cfg['avoid_pairs']:counts['configured_avoided_pair']+=1;continue
                        target=target_for(px,sell,c['entry'],c['stop'])
                        if target is None:counts['no_unswept_target_1R']+=1;continue
                        same=[b for b in confirmed if b['side']==c['side']]
                        aligned=px.aligned(sell,c['active'],config['ecfg'].get('alignment','off')) if c['model']=='continuation' else True
                        direction=bool(same) and aligned
                        allowed=direction and any(not b.get('no_trade') for b in same)
                        key=digest({k:str(c.get(k)) for k in ('side','tf','model','entry','stop','active','c1_time')})
                        if key in seen:continue
                        seen.add(key)
                        signals.append(dict(id=pair+key,pair=pair,observed_at=int(now.timestamp()),created_time=str(now),
                            side=c['side'],tf=c['tf'],model=c['model'],entry=c['entry'],stop=c['stop'],stop_at=c['stop_at'],
                            tp1=target[1],tp2=target[1],target_tf=target[2],target_swing_at=target[3],target_known_at=target[4],
                            entry_only=True,direction_only=direction,direction_and_no_trade=allowed,
                            alignment_pass=aligned,confirmed_same_direction=len(same),
                            no_trade_reasons=sorted({str(b.get('no_trade_reason')) for b in same if b.get('no_trade')})))
                    if detailed:
                        audit.append(dict(at=str(now),fresh_patterns=[{k:str(v) for k,v in c.items()} for c in fresh],
                            original_scanner=legacy,biases=[{k:b.get(k) for k in ('story','side','status','tap_time','confirm_time','no_trade','no_trade_reason','target')} for b in biases]))
                finally:entry.resample=original
            if n%100==0:print(pair,month,n,'entries',len(signals),flush=True)
        dump(out/(pair+'-'+month+'.json'),dict(pair=pair,signals=signals,counts=dict(counts),config_sha=digest(config)))
        if audit:dump(out/'GBPUSD-February-audit.json',audit)

def read_signal_candidates(source, pair):
    """Read monthly candidate manifests. The separate hourly chart audit isn't a manifest."""
    monthly_name = re.compile(rf"{re.escape(pair)}-\d{{4}}-(?:0[1-9]|1[0-2])\.json")
    for path in sorted(source.rglob(f"{pair}-*.json")):
        if not monthly_name.fullmatch(path.name):
            continue
        data = read(path)
        if not isinstance(data, dict) or data.get("pair") != pair or not isinstance(data.get("signals"), list):
            raise ValueError(f"Invalid signal manifest: {path}")
        yield from data["signals"]


def resolve(root,source,out,pair):
    from ctrader.client import CTraderClient
    raw=load_pair(root,pair)
    if raw is None:dump(out/(pair+'.json'),dict(pair=pair,unavailable=True,results=[]));return
    signals = {p['id']: p for p in read_signal_candidates(source, pair)}
    times=[b[0] for b in raw]; cache={};results=[]
    with CTraderClient(env='demo') as client:
        def minute(t):
            if t not in cache:
                try:cache[t]=[list(r[:5]) for r in client.trendbar_rows(pair,'M1',pd.Timestamp(t,unit='s',tz='UTC').to_pydatetime(),pd.Timestamp(t+3600,unit='s',tz='UTC').to_pydatetime()) if t<=r[0]<t+3600]
                except Exception:cache[t]=[]
            return cache[t]
        for n,p in enumerate(sorted(signals.values(),key=lambda p:p['observed_at'])):
            result=outcome(raw[bisect_left(times,p['observed_at']):],p,p['tp1'],minute)
            results.append({**p,**result,'month':pd.Timestamp(p['observed_at'],unit='s',tz='UTC').strftime('%Y-%m')})
            if n%50==0:print(pair,n,len(signals),'M1',len(cache),flush=True)
    dump(out/(pair+'.json'),dict(pair=pair,results=results));dump(out/(pair+'-minutes.json.gz'),cache)

def _tradeable_direction(biases, story_types, side):
    return any(b["story"] in story_types and b["status"] == "CONFIRMED"
               and b["side"] == side and not b.get("no_trade") for b in biases)


def add_exact_erl_arms(inputs, sources):
    """Re-evaluate permissions on the original decision clocks without rescanning entries or fills."""
    config = read(inputs / "config.json")
    story_types = set(config["stories"]) & {"D", "W"}
    baseline = config["cfg"] | {"erl_taken_no_trade": True}
    bypass = baseline | {"erl_taken_no_trade": False}
    for source in sources:
        at_clock = defaultdict(list)
        for row in source["results"]:
            row.update(dict.fromkeys(EXACT_ERL_ARMS, False))
            # The discovery cohort already requires alignment and a confirmed same-side story.
            # Removing this permission flag cannot create a confirmed story or alter alignment.
            if row["direction_only"]:
                at_clock[row["observed_at"]].append(row)
        if not at_clock:
            continue
        pair = source["pair"]
        raw = load_pair(inputs, pair)
        if raw is None:
            raise ValueError(f"Missing frozen history for {pair}")
        history = frame(raw)
        memories = [{}, {}]
        with candles.market(pair):
            for ts, rows in sorted(at_clock.items()):
                now = pd.Timestamp(ts, unit="s", tz="UTC")
                prefix = history[(history.index + pd.Timedelta(hours=1) <= now)
                                 & (history.index >= now - pd.Timedelta(days=live.HISTORY_DAYS))]
                if prefix.empty:
                    raise ValueError(f"Missing history for {pair} at {now}")
                for arm, cfg, memo in zip(EXACT_ERL_ARMS, (baseline, bypass), memories):
                    bias = live.pair_state(pair, prefix, now, live.state_stories(config["stories"], cfg), cfg, memo)
                    for row in rows:
                        row[arm] = _tradeable_direction(bias, story_types, row["side"])
        print(f"{pair}: rechecked exact ERL permission at {len(at_clock)} discovery clocks", flush=True)


def report(root,out,exact_erl_inputs=None):
    sources=[read(f) for f in root.rglob('*.json') if f.stem in PAIRS]
    assert len(sources)==30 and len({d['pair'] for d in sources})==30,'Missing pair outputs'
    if exact_erl_inputs is not None:
        add_exact_erl_arms(exact_erl_inputs, sources)
    arms = ARMS if exact_erl_inputs is None else (*ARMS, *EXACT_ERL_ARMS)
    rows=[r for d in sources for r in d['results']];assert rows,'No entries: invalid empty study'
    groups=defaultdict(list)
    for r in rows:
        for arm in arms:
            if not r[arm]:continue
            for pair,month,model in {(r['pair'],r['month'],r['model']),('ALL',r['month'],'ALL'),('ALL','ALL','ALL'),(r['pair'],'ALL','ALL'),('ALL','ALL',r['model'])}:
                groups[arm,pair,month,model].append(r)
    for arm in arms:
        groups.setdefault((arm, 'ALL', 'ALL', 'ALL'), [])
    summary=[]
    for (arm,pair,month,model),rr in sorted(groups.items()):
        counts=Counter(r['status'] for r in rr);closed=counts['WIN']+counts['LOSS']
        summary.append(dict(arm=arm,pair=pair,month=month,model=model,setups=len(rr),wins=counts['WIN'],losses=counts['LOSS'],
            unknown=counts['UNKNOWN'],open=counts['OPEN'],unfilled=sum(v for k,v in counts.items() if k.startswith('UNFILLED')),
            filled_known=sum(r.get('fill_at') is not None for r in rr),
            win_rate=counts['WIN']/closed if closed else None,gross_r=sum(r.get('r',0) for r in rr)))
    out.mkdir(parents=True,exist_ok=True)
    for name,data in [('trades',rows),('comparison',summary)]:
        with (out/(name+'.csv')).open('w') as f:
            w=csv.DictWriter(f,fieldnames=sorted({k for r in data for k in r}));w.writeheader();w.writerows(data)
    dump(out/'summary.json',dict(overall=[r for r in summary if r['pair']==r['month']==r['model']=='ALL'],unavailable=[d['pair'] for d in sources if d.get('unavailable')]))
    (out/'README.txt').write_text('Research matched-entry study, not an exact replay of production or proof of Kevin source fidelity. Every fresh H1/H2/H4/D continuation or provisional QM trigger is considered independently, including later continuations. Entry-only bypasses confirmed directional bias, alignment and NO_TRADE gates; direction-only requires a current confirmed same-side D/W story and existing alignment; full gates also require a same-side story without NO_TRADE. All groups share identical entries, structural stops, nearest untouched confirmed H4/D swing wick target >=1R, two-hour order expiry, and M1 resolution. These target rules are research assumptions. No historical costs, portfolio cap or compounding. Overlapping entries and different TF confirmations are separate observations, not account returns. Configured avoided pairs remain avoided. Unknown outcomes are excluded from returns; missing data never become losses. GBPUSD Feb9-16 hourly diagnosis is in the signal artifacts.\n')
    if exact_erl_inputs is not None:
        with (out / "README.txt").open("a") as notes:
            notes.write(
                "\nThe two direction_no_trade_enforced / direction_erl_only_bypass cohorts require a configured "
                "confirmed same-side daily or weekly story. Only the initial external liquidity NO_TRADE flag "
                "is toggled. All other gates are re-evaluated using the frozen history and scan-time rules. "
                "The existing entry, stop, and unswept target remain the same. Entry discovery and execution "
                "come from the earlier filter study, including its provisional QMR model; these reports do "
                "not backtest the later CHFJPY research rule. filled_known counts only recorded fills.\n"
            )
    print(json.dumps(read(out/'summary.json')),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['scan','resolve','report']);p.add_argument('--inputs',type=Path,default=Path('inputs'));p.add_argument('--source',type=Path,default=Path('signals'));p.add_argument('--out',type=Path,default=Path('out'));p.add_argument('--group',type=int);p.add_argument('--month');p.add_argument('--pair');p.add_argument('--exact-erl',action='store_true');a=p.parse_args()
    if a.stage=='scan':scan(a.inputs,a.out,a.group,a.month)
    elif a.stage=='resolve':resolve(a.inputs,a.source,a.out,a.pair)
    else:report(a.source,a.out,a.inputs if a.exact_erl else None)

