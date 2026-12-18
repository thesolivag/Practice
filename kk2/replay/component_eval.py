"""Component-by-component validation of the kk2 engine against component_truth.json (what Kevin drew), no trade replay.

For every truth item the engine is run on the H1 data TRUNCATED at the item's `as_of` (bars with end <= as_of; the higher-TF bars
that would still be forming are dropped by bars.py), so no lookahead.  Each component is scored in isolation:
  swing  : LineStructure pivots (k=1, collapsed) -> recall / precision, native (close) price, wick price, bar-only
  bos    : LineStructure breaks (k=1 and k=2)
  level  : LevelBook levels formed (kind + price + creation time)
  fresh  : LevelBook state at as_of (fresh / used / flipped)
  tap    : reaction_level() replayed bar by bar on a private LevelBook (the engine's tap+reject rule)
  bref   : breakout_reference(R) given KEVIN'S tap level + first close beyond R (the engine's breakout rule)
  bias   : mrb[tf].direction (k=2, what the gate uses), structs[tf].direction (k=1), and a naive momentum baseline
Chance baseline: random (price, time-window) draws in the same window and price range, same tolerance, same count; lift = score / chance.
Usage: python3 -m kk2.replay.component_eval [--params DEFAULT|LEGACY] [--items component_truth.json] [--out component_eval.json] [--subset all|A|B]
"""
import argparse, json, os, sys
import numpy as np
import pandas as pd
from kk2.engine.bars import load_h1
from kk2.engine.engine import Engine
from kk2.engine.params import PRE_ALIGN as DEFAULT, LEGACY, CT_FIX   # pre-ENGINE_ALIGNMENT default, so the reports written with it reproduce
from kk2.engine.levels import LevelBook, reaction_level, FRESH_STATES, SELL, BUY
from kk2.engine.structure import LineStructure, breakout_reference

PRICES = os.environ.get("KK2_PRICES", "/tmp/claude-0/s/439278906345/scratchpad/prices")
HERE = os.path.dirname(__file__)
LOOKBACK = {"M": 36, "W": 80, "D": 120, "4H": 150, "1H": 200}
rng = np.random.default_rng(20261205)
_h1 = {}


def pip(pair):
    return 0.01 if pair.endswith("JPY") else 0.0001


def h1(pair):
    if pair not in _h1:
        _h1[pair] = load_h1(f"{PRICES}/{pair}_H1.csv.gz")
    return _h1[pair]


_snap = {}


def snapshot(pair, as_of, params):
    """Engine run on H1 truncated at as_of: returns the Engine (structs, mrb, books, mtf hold the state AT as_of)."""
    k = (pair, as_of, id(params))
    if k not in _snap:
        cut = pd.Timestamp(as_of)
        d = h1(pair)
        d = d[d.time + pd.Timedelta(hours=1) <= cut].reset_index(drop=True)
        e = Engine(pair, d, params)
        e.run()
        _snap[k] = e
    return _snap[k]


def T(s):
    ts = pd.Timestamp(s)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return np.datetime64(ts.tz_localize(None))


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0, c - h), min(1, c + h))


# ---------------------------------------------------------------------------------------------- windows & chance
def window(e, it, group_items):
    """bar-index window [i0, n) of the item's TF used for precision and for the chance baseline."""
    b = e.mtf[it["tf"]]
    n = b.n
    t0 = min(T(g["t_lo"]) for g in group_items if g.get("t_lo"))
    i_first = int(np.searchsorted(b.start, t0, side="left"))
    i0 = max(0, min(i_first - 3, n - LOOKBACK[it["tf"]]))
    i0 = max(0, i_first - 3)
    return i0, n


def price_range(e, it, i0):
    b = e.mtf[it["tf"]]
    return float(b.l[i0:].min()), float(b.h[i0:].max())


def chance_hit(events, n_bars_win, i0, n, lo, hi, tol, nb, trials=3000):
    """P(random (price, nb-bar window) matches at least one event) ; events = list of (bar_idx_lo, bar_idx_hi, price) (price may be a list)."""
    if not events or hi <= lo:
        return 0.0
    ev_i = np.array([[a, b] for a, b, _ in events])
    ev_p = np.array([p for _, _, p in events])
    hit = 0
    for _ in range(trials):
        s = rng.integers(i0, max(i0 + 1, n - nb + 1))
        px = rng.uniform(lo, hi)
        ok = (ev_i[:, 1] >= s) & (ev_i[:, 0] <= s + nb - 1) & (np.abs(ev_p - px) <= tol)
        hit += bool(ok.any())
    return hit / trials


def chance_precision(events, i0, n, lo, hi, tol, nb, k_truth, trials=1500):
    """expected share of engine events that a random truth set of the same size would 'confirm'."""
    if not events:
        return 0.0
    ev_i = np.array([[a, b] for a, b, _ in events])
    ev_p = np.array([p for _, _, p in events])
    tot = 0.0
    for _ in range(trials):
        covered = np.zeros(len(events), bool)
        for _k in range(max(1, k_truth)):
            s = rng.integers(i0, max(i0 + 1, n - nb + 1))
            px = rng.uniform(lo, hi)
            covered |= (ev_i[:, 1] >= s) & (ev_i[:, 0] <= s + nb - 1) & (np.abs(ev_p - px) <= tol)
        tot += covered.mean()
    return tot / trials


# ---------------------------------------------------------------------------------------------- engine item extractors
def swing_events(e, tf, kind, variant):
    """(bar_lo, bar_hi, close_price, wick_price) of engine pivots of `kind` ('H'/'L'); variant: k1 (structs, collapsed), k1raw, k2 (mrb)"""
    s = e.structs[tf] if variant in ("k1", "k1raw") else e.mrb[tf]
    pv = s.raw if variant == "k1raw" else s.pivots
    return [(p.idx, p.idx, p.price, p.wick) for p in pv if p.kind == kind]


def break_events(e, tf, d, variant):
    s = e.structs[tf] if variant == "k1" else e.mrb[tf]
    out = []
    for br in s.breaks:
        if br.dir != d:
            continue
        piv = next((p for p in s.raw if p.idx == br.level_idx), None)
        out.append((br.idx, br.idx, br.level, piv.wick if piv else br.level, br.kind))
    return out


def level_events(e, tf, lk=None):
    b = e.books[tf]
    res = []
    for lv in b.all:
        if lk is not None and lv.kind != lk:
            continue
        res.append(lv)
    return res


def tap_events(e, tf):
    """Replay a private LevelBook on the TF bars and ask reaction_level() before each bar is fed (exactly the engine order)."""
    bars = e.mtf[tf]
    book = LevelBook(tf, e.p)
    ev = []
    for i in range(bars.n):
        for side, nm in ((SELL, "SELL"), (BUY, "BUY")):
            r = reaction_level(book, bars.start[i], bars.h[i], bars.l[i], bars.c[i], side, bars.start[i])
            if r is not None:
                ev.append((i, i, r[0].price, nm, r[0], r[1]))
        book.on_bar(bars.o[i], bars.h[i], bars.l[i], bars.c[i], bars.end[i])
    return ev


def bar_idx(e, tf, s):
    return int(np.searchsorted(e.mtf[tf].start, T(s), side="left"))


def bar_idx_end(e, tf, s):
    return int(np.searchsorted(e.mtf[tf].end, T(s), side="left"))


# ---------------------------------------------------------------------------------------------- scoring per component
def score_items(items, params):
    groups = {}
    for it in items:
        groups.setdefault((it["pair"], it["tf"], it["comp"], it["as_of"]), []).append(it)
    rows = []
    for (pair, tf, comp, as_of), g in groups.items():
        e = snapshot(pair, as_of, params)
        if comp == "bias":
            for it in g:
                rows.append(score_bias(e, it, params))
            continue
        if comp == "bref":
            rows += score_bref(e, g, None, None, None, None, params)
            continue
        i0, n = window(e, g[0], g)
        lo, hi = price_range(e, g[0], i0)
        fn = {"swing": score_swing, "bos": score_bos, "level": score_level, "fresh": score_fresh, "tap": score_tap, "bref": score_bref}[comp]
        rows += fn(e, g, i0, n, lo, hi, params)
    return rows


def _tol(it):
    return it["tol_pips"] * pip(it["pair"])


def score_swing(e, g, i0, n, lo, hi, params):
    out = []
    tf = g[0]["tf"]
    evs = {}
    for side in "HL":
        for var in ("k1", "k2", "k1raw"):
            evs[(side, var)] = swing_events(e, tf, side, var)
    matched_prec = {v: [0, 0] for v in ("k1", "k2")}
    for it in g:
        tol = _tol(it)
        b_lo, b_hi = bar_idx(e, tf, it["t_lo"]), bar_idx(e, tf, it["t_hi"])
        nb = b_hi - b_lo + 1
        r = {"id": it["id"], "comp": "swing", "pair": it["pair"], "tf": tf, "anchor": it["anchor"], "nb": nb}
        for var in ("k1", "k2", "k1raw"):
            ev = [x for x in evs[(it["side"], var)]]
            bar_ok = [x for x in ev if b_lo <= x[0] <= b_hi]
            r[f"{var}_bar"] = bool(bar_ok)
            r[f"{var}_native"] = any(abs(x[2] - it["price"]) <= tol for x in bar_ok)       # engine anchor = close
            r[f"{var}_wick"] = any(abs(x[3] - it["price"]) <= tol for x in bar_ok)
            r[f"{var}_any"] = r[f"{var}_native"] or r[f"{var}_wick"]
            r[f"{var}_best_dev_pips"] = (min(abs(x[2] - it["price"]) for x in bar_ok) / pip(it["pair"])) if bar_ok else None
        # chance (engine k1 events of that kind, native price)
        evk = [(x[0], x[1], x[2]) for x in evs[(it["side"], "k1")] if x[0] >= i0]
        r["chance_native"] = chance_hit(evk, None, i0, n, lo, hi, tol, nb)
        evw = [(x[0], x[1], x[2]) for x in evs[(it["side"], "k1")] if x[0] >= i0] + [(x[0], x[1], x[3]) for x in evs[(it["side"], "k1")] if x[0] >= i0]
        r["chance_any"] = chance_hit(evw, None, i0, n, lo, hi, tol, nb)
        out.append(r)
    # precision (group level): engine pivots (both kinds) in the window, matched to any truth item of the group
    for var in ("k1", "k2"):
        allev = [(x, "H") for x in evs[("H", var)] if x[0] >= i0] + [(x, "L") for x in evs[("L", var)] if x[0] >= i0]
        tot = len(allev)
        ok_native = ok_any = 0
        for x, kind in allev:
            m_n = m_a = False
            for it in g:
                if it["side"] != kind:
                    continue
                b_lo, b_hi = bar_idx(e, tf, it["t_lo"]), bar_idx(e, tf, it["t_hi"])
                if b_lo <= x[0] <= b_hi:
                    tol = _tol(it)
                    if abs(x[2] - it["price"]) <= tol:
                        m_n = True
                    if abs(x[2] - it["price"]) <= tol or abs(x[3] - it["price"]) <= tol:
                        m_a = True
            ok_native += m_n
            ok_any += m_a
        evk = [(x[0], x[1], x[2]) for x, kd in allev]
        cp = chance_precision(evk, i0, n, lo, hi, _tol(g[0]), max(1, bar_idx(e, tf, g[0]["t_hi"]) - bar_idx(e, tf, g[0]["t_lo"]) + 1), len(g))
        out.append({"id": "PREC:" + g[0]["id"], "comp": "swing_prec", "var": var, "n_engine": tot, "ok_native": ok_native, "ok_any": ok_any, "chance": cp, "pair": g[0]["pair"], "tf": tf})
    return out


def score_bos(e, g, i0, n, lo, hi, params):
    out = []
    tf = g[0]["tf"]
    for it in g:
        tol = _tol(it)
        b_lo, b_hi = bar_idx_end(e, tf, it["t_lo"]), bar_idx_end(e, tf, it["t_hi"])
        nb = b_hi - b_lo + 1
        r = {"id": it["id"], "comp": "bos", "pair": it["pair"], "tf": tf, "nb": nb}
        for var in ("k1", "k2"):
            ev = break_events(e, tf, it["dir"], var)
            bar_ok = [x for x in ev if b_lo <= x[0] <= b_hi]
            r[f"{var}_bar"] = bool(bar_ok)
            r[f"{var}_native"] = any(abs(x[2] - it["price"]) <= tol for x in bar_ok)
            r[f"{var}_any"] = r[f"{var}_native"] or any(abs(x[3] - it["price"]) <= tol for x in bar_ok)
            r[f"{var}_kind_ok"] = (any(x[4] == it.get("kind") for x in bar_ok if abs(x[2] - it["price"]) <= tol)) if it.get("kind") and r[f"{var}_native"] else None
            evk = [(x[0], x[1], x[2]) for x in ev if x[0] >= i0]
            r[f"chance_{var}"] = chance_hit(evk, None, i0, n, lo, hi, tol, nb)
        out.append(r)
    for var in ("k1", "k2"):
        allev = [x for d in (1, -1) for x in break_events(e, tf, d, var) if x[0] >= i0]
        dirs = [d for d in (1, -1) for x in break_events(e, tf, d, var) if x[0] >= i0]
        ok = 0
        for x, d in zip(allev, dirs):
            for it in g:
                if it["dir"] != d:
                    continue
                if bar_idx_end(e, tf, it["t_lo"]) <= x[0] <= bar_idx_end(e, tf, it["t_hi"]) and abs(x[2] - it["price"]) <= _tol(it):
                    ok += 1
                    break
        evk = [(x[0], x[1], x[2]) for x in allev]
        cp = chance_precision(evk, i0, n, lo, hi, _tol(g[0]), 2, len(g))
        out.append({"id": "PREC:" + g[0]["id"], "comp": "bos_prec", "var": var, "n_engine": len(allev), "ok_native": ok, "ok_any": ok, "chance": cp, "pair": g[0]["pair"], "tf": tf})
    return out


def _lv_match(lv, it, e, tf, tol, b_lo_t, b_hi_t, kind_strict=True):
    t = T(lv.t_form)
    return (not kind_strict or lv.kind == it["lk"]) and abs(lv.price - it["price"]) <= tol and b_lo_t <= t <= b_hi_t


def score_level(e, g, i0, n, lo, hi, params):
    out = []
    tf = g[0]["tf"]
    book = e.books[tf]
    t_win0 = e.mtf[tf].end[min(max(i0, 0), e.mtf[tf].n - 1)]
    for it in g:
        tol = _tol(it)
        lo_t, hi_t = T(it["t_lo"]), T(it["t_hi"])
        i_lo, i_hi = bar_idx_end(e, tf, it["t_lo"]), bar_idx_end(e, tf, it["t_hi"])
        nb = max(1, i_hi - i_lo + 1)
        lvs = [lv for lv in book.all if lv.form_idx >= i0]
        strict = [lv for lv in lvs if _lv_match(lv, it, e, tf, tol, lo_t, hi_t)]
        any_kind = [lv for lv in lvs if _lv_match(lv, it, e, tf, tol, lo_t, hi_t, False)]
        near = [lv for lv in lvs if abs(lv.price - it["price"]) <= 3 * tol and lo_t - np.timedelta64(7, "D") <= T(lv.t_form) <= hi_t + np.timedelta64(7, "D")]
        r = {"id": it["id"], "comp": "level", "pair": it["pair"], "tf": tf, "lk": it["lk"], "strict": bool(strict), "any_kind": bool(any_kind),
             "engine_near": [(lv.kind, round(lv.price, 5), str(lv.t_form)[:16]) for lv in near][:4]}
        evk = [(lv.form_idx, lv.form_idx, lv.price) for lv in lvs if lv.kind == it["lk"]]
        r["chance_strict"] = chance_hit(evk, None, i0, n, lo, hi, tol, nb)
        out.append(r)
    lvs = [lv for lv in book.all if lv.form_idx >= i0]
    ok = sum(1 for lv in lvs if any(_lv_match(lv, it, e, tf, _tol(it), T(it["t_lo"]), T(it["t_hi"])) for it in g))
    evk = [(lv.form_idx, lv.form_idx, lv.price) for lv in lvs]
    cp = chance_precision(evk, i0, n, lo, hi, _tol(g[0]), 2, len(g))
    out.append({"id": "PREC:" + g[0]["id"], "comp": "level_prec", "n_engine": len(lvs), "ok_native": ok, "ok_any": ok, "chance": cp, "pair": g[0]["pair"], "tf": tf})
    return out


def score_fresh(e, g, i0, n, lo, hi, params):
    out = []
    tf = g[0]["tf"]
    for it in g:
        tol = _tol(it)
        lo_t, hi_t = T(it["t_lo"]), T(it["t_hi"])
        m = [lv for lv in e.books[tf].all if _lv_match(lv, it, e, tf, tol, lo_t, hi_t)]
        r = {"id": it["id"], "comp": "fresh", "pair": it["pair"], "tf": tf, "truth": it["state"], "found": bool(m)}
        if m:
            lv = m[0]
            if it["state"] == "fresh":
                r["engine_state"] = lv.state
                r["ok"] = lv.state in FRESH_STATES and not lv.retired
            elif it["state"] == "used":
                r["engine_state"] = lv.state
                r["ok"] = lv.state not in FRESH_STATES
            else:  # flipped
                r["engine_state"] = lv.state
                r["ok"] = lv.n_flips > 0 or lv.retired
        else:
            r["ok"] = False
        out.append(r)
    return out


def score_tap(e, g, i0, n, lo, hi, params):
    out = []
    tf = g[0]["tf"]
    ev = [x for x in tap_events(e, tf)]
    for it in g:
        tol = _tol(it)
        b_lo, b_hi = bar_idx(e, tf, it["t_lo"]), bar_idx(e, tf, it["t_hi"])
        nb = b_hi - b_lo + 1
        bar_ok = [x for x in ev if b_lo <= x[0] <= b_hi and x[3] == it["side"]]
        r = {"id": it["id"], "comp": "tap", "pair": it["pair"], "tf": tf, "bar_side": bool(bar_ok),
             "strict": any(abs(x[2] - it["price"]) <= tol for x in bar_ok),
             "engine_K": [(round(x[2], 5), x[4].kind, x[5]) for x in bar_ok]}
        evk = [(x[0], x[1], x[2]) for x in ev if x[3] == it["side"] and x[0] >= i0]
        r["chance_strict"] = chance_hit(evk, None, i0, n, lo, hi, tol, nb)
        out.append(r)
    evk = [x for x in ev if x[0] >= i0]
    ok = sum(1 for x in evk if any(x[3] == it["side"] and bar_idx(e, tf, it["t_lo"]) <= x[0] <= bar_idx(e, tf, it["t_hi"]) and abs(x[2] - it["price"]) <= _tol(it) for it in g))
    cp = chance_precision([(x[0], x[1], x[2]) for x in evk], i0, n, lo, hi, _tol(g[0]), 1, len(g))
    out.append({"id": "PREC:" + g[0]["id"], "comp": "tap_prec", "n_engine": len(evk), "ok_native": ok, "ok_any": ok, "chance": cp, "pair": g[0]["pair"], "tf": tf})
    return out


LTF = {"M": "W", "W": "D", "D": "4H", "4H": "1H"}


def score_bref(e, g, i0, n, lo, hi, params):
    """isolated: Kevin's tap level K (item.k_ref -> its truth item) -> engine breakout_reference + first close beyond R."""
    out = []
    items_all = TRUTH_BY_ID
    for it in g:
        tapit = items_all[it["k_tap"]]
        Btf, Ltf = tapit["tf"], it["tf"]
        Bb, Lb = e.mtf[Btf], e.mtf[Ltf]
        ib = bar_idx(e, Btf, tapit["t_lo"])
        start, end = Bb.start[ib], Bb.end[ib]
        d = it["dir"]
        K = tapit["price"]
        lo_i = int(np.searchsorted(Lb.end, start, side="right"))
        hi_i = int(np.searchsorted(Lb.end, end, side="right"))
        tap_idx = hi_i
        for j in range(lo_i, hi_i):
            if (d < 0 and Lb.h[j] >= K) or (d > 0 and Lb.l[j] <= K):
                tap_idx = j
                break
        ref = breakout_reference(Lb.c, Lb.h, Lb.l, tap_idx, d, params.swing_n, K, d > 0, params.max_lookback_bars)
        r = {"id": it["id"], "comp": "bref", "pair": it["pair"], "tf": Ltf, "has_R": ref is not None}
        if ref is not None:
            R = ref["R"]
            brk = None
            for j in range(tap_idx, Lb.n):
                if (d > 0 and Lb.c[j] > R.price) or (d < 0 and Lb.c[j] < R.price):
                    brk = j
                    break
            r["R"] = round(float(R.price), 5)
            r["R_wick"] = round(float(R.wick), 5)
            r["same_candle"] = bool(ref["same_candle"])
            r["break_end"] = str(Lb.end[brk])[:16] if brk is not None else None
            r["time_ok"] = None if it.get("t_lo") is None else bool(brk is not None and T(it["t_lo"]) <= Lb.end[brk] <= T(it["t_hi"]) + np.timedelta64(4, "h"))
            if it.get("price") is not None:
                tol = _tol(it)
                r["price_ok"] = bool(abs(R.price - it["price"]) <= tol or abs(R.wick - it["price"]) <= tol)
                r["price_native"] = bool(abs(R.price - it["price"]) <= tol)
            else:
                r["price_ok"] = None
                r["price_native"] = None
            # chance: a random candidate swing of the right kind in the lookback before the tap
            want = "H" if d > 0 else "L"
            from kk2.engine.structure import pivots_before
            cand = [p for p in pivots_before(Lb.c, tap_idx, params.swing_n) if p.kind == want and p.idx >= tap_idx - params.max_lookback_bars]
            r["n_cand"] = len(cand)
            if it.get("price") is not None and cand:
                r["chance_price"] = sum(1 for p in cand if abs(p.price - it["price"]) <= _tol(it)) / len(cand)
            # chance on time: a random L bar in [tap, as_of] falls in the break window
            span = max(1, Lb.n - tap_idx)
            if it.get("t_lo") is not None:
                nbw = int(np.searchsorted(Lb.end, T(it["t_hi"]) + np.timedelta64(4, "h")) - np.searchsorted(Lb.end, T(it["t_lo"])))
                r["chance_time"] = min(1.0, max(1, nbw) / span)
        # integrated: did the engine's own storyline machine produce this breakout?
        if it.get("t_lo") is not None:
            r["machine"] = [(m.id, m.state, round(float(m.R.price), 5), str(m.confirm_end)[:16]) for m in e.story.machines
                            if m.L == Ltf and m.dir == d and m.confirm_end is not None and T(it["t_lo"]) - np.timedelta64(1, "D") <= np.datetime64(m.confirm_end) <= T(it["t_hi"]) + np.timedelta64(6, "h")]
        else:
            r["machine"] = [(m.id, m.state, round(float(m.R.price), 5), str(m.K.price)) for m in e.story.machines
                            if m.L == Ltf and m.dir == d and m.R is not None and abs(m.R.price - it["price"]) <= _tol(it)]
        out.append(r)
    return out


def momentum(e, tf, lookback=20):
    b = e.mtf[tf]
    if b.n <= lookback:
        return 0
    return int(np.sign(b.c[-1] - b.c[-1 - lookback]))


def score_bias(e, it, params):
    tf = it["tf"]
    r = {"id": it["id"], "comp": "bias", "pair": it["pair"], "tf": tf, "truth": it["dir"],
         "k2": e.mrb[tf].direction, "k1": e.structs[tf].direction, "mom": momentum(e, tf),
         "trend_k1": e.structs[tf].trend()}
    r["k2_ok"] = r["k2"] == it["dir"]
    r["k1_ok"] = r["k1"] == it["dir"]
    r["mom_ok"] = r["mom"] == it["dir"]
    r["chance"] = 0.5
    return r


# ---------------------------------------------------------------------------------------------- aggregation
def agg(rows, comp, key_hit, key_chance):
    rs = [r for r in rows if r["comp"] == comp]
    n = len(rs)
    k = sum(1 for r in rs if r.get(key_hit))
    ch = float(np.mean([r[key_chance] for r in rs])) if rs else 0
    lo, hi = wilson(k, n)
    return {"n": n, "hits": k, "recall": round(k / n, 3) if n else None, "ci95": [round(lo, 3), round(hi, 3)], "chance": round(ch, 4),
            "lift": round((k / n) / ch, 1) if n and ch > 0 else None, "lift_ci_lo": round(lo / ch, 1) if ch > 0 else None}


def agg_prec(rows, comp, var=None):
    rs = [r for r in rows if r["comp"] == comp and (var is None or r.get("var") == var)]
    ne = sum(r["n_engine"] for r in rs)
    ok = sum(r["ok_native"] for r in rs)
    ok_any = sum(r["ok_any"] for r in rs)
    ch = sum(r["chance"] * r["n_engine"] for r in rs) / ne if ne else 0
    return {"n_engine": ne, "matched": ok, "precision": round(ok / ne, 3) if ne else None, "precision_any": round(ok_any / ne, 3) if ne else None,
            "chance": round(ch, 4), "lift": round((ok / ne) / ch, 1) if ne and ch > 0 else None}


def summarise(rows):
    S = {}
    for var in ("k1", "k2", "k1raw"):
        S[f"swing[{var}] native-close"] = agg(rows, "swing", f"{var}_native", "chance_native")
        S[f"swing[{var}] close-or-wick"] = agg(rows, "swing", f"{var}_any", "chance_any")
        S[f"swing[{var}] bar-only"] = agg(rows, "swing", f"{var}_bar", "chance_any")
    for var in ("k1", "k2"):
        S[f"bos[{var}] native"] = agg(rows, "bos", f"{var}_native", f"chance_{var}")
        S[f"bos[{var}] bar-only"] = agg(rows, "bos", f"{var}_bar", f"chance_{var}")
    S["level strict(kind+price+time)"] = agg(rows, "level", "strict", "chance_strict")
    S["level any-kind"] = agg(rows, "level", "any_kind", "chance_strict")
    S["tap strict(price)"] = agg(rows, "tap", "strict", "chance_strict")
    S["tap side-only(bar)"] = agg(rows, "tap", "bar_side", "chance_strict")
    for c in ("swing_prec", "bos_prec", "level_prec", "tap_prec"):
        for var in (("k1", "k2") if c in ("swing_prec", "bos_prec") else (None,)):
            S[f"{c}[{var}]"] = agg_prec(rows, c, var)
    fr = [r for r in rows if r["comp"] == "fresh"]
    S["fresh (state correct | all items)"] = {"n": len(fr), "hits": sum(r["ok"] for r in fr), "found_level": sum(r["found"] for r in fr)}
    fm = [r for r in fr if r["found"]]
    S["fresh (state correct | level found)"] = {"n": len(fm), "hits": sum(r["ok"] for r in fm)}
    br = [r for r in rows if r["comp"] == "bref"]
    S["bref R-price ok (native|wick)"] = {"n": sum(1 for r in br if r.get("price_ok") is not None), "hits": sum(1 for r in br if r.get("price_ok")),
                                          "chance": round(float(np.mean([r["chance_price"] for r in br if r.get("chance_price") is not None])), 3) if any("chance_price" in r for r in br) else None}
    S["bref R-price native close"] = {"n": sum(1 for r in br if r.get("price_native") is not None), "hits": sum(1 for r in br if r.get("price_native"))}
    bt = [r for r in br if r.get("time_ok") is not None]
    S["bref break-time ok"] = {"n": len(bt), "hits": sum(1 for r in bt if r.get("time_ok")), "chance": round(float(np.mean([r.get("chance_time", 0) for r in bt])), 3) if bt else None}
    S["bref engine machine (integrated)"] = {"n": len(br), "hits": sum(1 for r in br if r.get("machine"))}
    bi = [r for r in rows if r["comp"] == "bias"]
    for k in ("k2", "k1", "mom"):
        h = sum(r[f"{k}_ok"] for r in bi)
        lo, hi = wilson(h, len(bi))
        S[f"bias[{k}]"] = {"n": len(bi), "hits": h, "acc": round(h / len(bi), 3), "ci95": [round(lo, 3), round(hi, 3)], "chance": 0.5, "lift": round(h / len(bi) / 0.5, 2)}
    for tf in ("M", "W", "D", "4H"):
        sub = [r for r in bi if r["tf"] == tf]
        if sub:
            S[f"bias[k2] TF={tf}"] = {"n": len(sub), "hits": sum(r["k2_ok"] for r in sub), "k1_hits": sum(r["k1_ok"] for r in sub)}
    return S


TRUTH_BY_ID = {}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", default="DEFAULT")
    ap.add_argument("--items", default=os.path.join(HERE, "component_truth.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "component_eval.json"))
    ap.add_argument("--subset", default="all", help="all | A | B (items split in component_split.json)")
    a = ap.parse_args(argv)
    params = {"DEFAULT": DEFAULT, "LEGACY": LEGACY, "CT_FIX": CT_FIX}[a.params]
    T_ = json.load(open(a.items))["items"]
    for it in T_:
        TRUTH_BY_ID[it["id"]] = it
    items = T_
    if a.subset != "all":
        sp = json.load(open(os.path.join(HERE, "component_split.json")))
        items = [it for it in T_ if it["id"] in set(sp[a.subset])]
        for it in items:                       # bref items need their tap item to be in the run
            if it["comp"] == "bref":
                TRUTH_BY_ID[it["k_tap"]] = TRUTH_BY_ID[it["k_tap"]]
    rows = score_items(items, params)
    for r in rows:
        if r["id"] in TRUTH_BY_ID:
            r["conf"] = TRUTH_BY_ID[r["id"]]["conf"]
    S = summarise([r for r in rows if r.get("conf", "H") in ("H", "M") or r["comp"].endswith("_prec")])
    json.dump({"params": a.params, "subset": a.subset, "summary": S, "rows": rows}, open(a.out, "w"), indent=1, default=str)
    for k, v in S.items():
        print(f"{k:42s} {v}")
    return rows, S


if __name__ == "__main__":
    main()
