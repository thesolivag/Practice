"""FORENSICS: why the kk2 engine does not see Kevin's own setups.  Stage 1 = engine state dump at his first post (no lookahead).

python3 -m kk2.telegram.forensics dump [ids]   -> scratch JSON per trade (engine state at A = first_post_time)

For each studied trade the engine (TAUGHT = primary, 4H+2H entries; and the same with gate_mode="none", diagnostic) is run on M15 bars that
END at or before A, with debug tracing on (Engine(trace=True): story / entry / gate events; no behaviour change).  The dump holds, side by side
with what Kevin drew: engine key levels near each of his prices (M/W/D/4H books, kind + state at A), the same prices on 2H/1H/30m/15m pair
levels (diagnostic: the engine keeps no book below 4H), swing pivots and the last close-break per TF, MRB directions, every storyline
machine alive in the last 30 days, alignment-gate blocks, entry attempts / rejects and orders in [A-5d, A].
"""
import json, os, sys
from dataclasses import replace

import numpy as np
import pandas as pd

from kk2.engine.bars import load_bars, build_mtf_m15, drop_off_session
from kk2.engine.engine import Engine
from kk2.engine.entry import pip_size
from kk2.engine.levels import detect_levels
from kk2.engine.params import TAUGHT
from kk2.telegram.build import HERE

BARS = os.environ.get("KK2_BARS", "/tmp/claude-0/s/439278906345/scratchpad/bars")
SCR = os.environ.get("KK2_FOR_SCRATCH", "/tmp/claude-0/s/439278906345/scratchpad/forensics")
PRE17 = ["T002", "T004", "T007", "T009", "T086", "T110", "T112", "T120", "T122", "T126", "T131", "T136", "T138", "T149", "T154", "T202", "T219"]
LIVE30 = ["T032", "T080", "T111", "T113", "T132", "T137", "T143", "T145", "T148", "T165", "T166", "T169", "T173", "T181", "T182", "T201", "T218",
          "T229", "T247", "T249", "T252", "T266", "T269", "T272", "T281", "T286", "T296", "T298", "T299", "T304"]
TFS = ("M", "W", "D", "4H", "2H", "1H")
_M15 = {}


def trades():
    return {t["trade_id"]: t for t in json.load(open(os.path.join(HERE, "kevin_trades.json")))["trades"]}


def m15(pair):
    if pair not in _M15:
        _M15[pair] = load_bars(os.path.join(BARS, f"{pair}_M15.csv.gz"))
    return _M15[pair]


def upto(pair, A):
    m = m15(pair)
    return m[m.time + pd.Timedelta(minutes=15) <= A].reset_index(drop=True)


def ts(x):
    if x is None:
        return None
    try:
        return str(pd.Timestamp(x, tz="UTC"))[:16]
    except Exception:
        return str(x)


def num(x):
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    if isinstance(x, (np.datetime64,)):
        return ts(x)
    if isinstance(x, tuple):
        return [num(v) for v in x]
    if isinstance(x, dict):
        return {k: num(v) for k, v in x.items()}
    if isinstance(x, list):
        return [num(v) for v in x]
    return x


def his_prices(t):
    out = []
    for k in ("entry", "stop", "target"):
        if t.get(k) is not None:
            out.append((k, float(t[k])))
    for d in t.get("drawn_levels") or []:
        p = d.get("price")
        try:
            p = float(str(p).replace("~", ""))
        except (TypeError, ValueError):
            continue
        out.append((f"drawn:{d.get('type')}:{d.get('tf')}", p))
    return out


def run(pair, A, p):
    e = Engine(pair, upto(pair, A), p, trace=True)
    r = e.run()
    return e, r


def dump_one(t, p=TAUGHT):
    pair, A = t["pair"], pd.Timestamp(t["first_post_time"])
    pip = pip_size(pair)
    d = 1 if t["direction"] == "buy" else -1
    sd = abs(t["entry"] - t["stop"]) if t.get("stop") is not None else 10 * pip
    tol = max(0.5 * sd, 3 * pip)
    A64 = np.datetime64(A.tz_convert("UTC").tz_localize(None))
    lo5, lo30 = A64 - np.timedelta64(5, "D"), A64 - np.timedelta64(30, "D")
    e, r = run(pair, A, p)
    e0, r0 = run(pair, A, replace(p, gate_mode="none"))
    out = {"trade_id": t["trade_id"], "pair": pair, "dir": t["direction"], "A": ts(A64), "pip": pip, "tol_pips": round(tol / pip, 1),
           "his": {k: t.get(k) for k in ("entry", "stop", "target", "stop_pips", "rr_planned", "chart_tfs", "htf_story_all", "drawn_levels")}}
    # MRB directions (alignment) and when they last flipped
    out["dirs"] = {tf: int(s.direction) for tf, s in e.mrb.items()}
    out["mrb_last_break"] = {tf: (num(dict(dir=b.dir, level=b.level, t=ts(b.t_end))) if (b := (s.breaks[-1] if s.breaks else None)) else None) for tf, s in e.mrb.items()}
    # swing structure per TF (k = swing_n), last 4 pivots and last break
    st = {}
    for tf in TFS:
        if tf not in e.structs:
            continue
        s = e.structs[tf]
        st[tf] = {"pivots": [num(dict(k=q.kind, close=q.price, wick=q.wick, t=ts(q.t_end))) for q in s.pivots[-4:]],
                  "last_break": num(dict(dir=s.breaks[-1].dir, level=s.breaks[-1].level, t=ts(s.breaks[-1].t_end))) if s.breaks else None,
                  "last_close": float(s.c[-1]) if s.c else None}
    out["structure"] = st
    # key levels near each of his prices
    lv = []
    for nm, px in his_prices(t):
        row = {"his": nm, "price": px, "engine": []}
        for tf, bk in e.books.items():
            for x in bk.all:
                if abs(x.price - px) <= tol and x.t_form <= A64:
                    row["engine"].append(num(dict(tf=tf, kind=x.kind, price=x.price, d_pips=round((x.price - px) / pip, 1), state=x.state_at(A64),
                                                  role=x.role, flips=x.n_flips, retired=x.retired, t_form=ts(x.t_form))))
        row["engine"].sort(key=lambda z: (["M", "W", "D", "4H", "3D"].index(z["tf"]) if z["tf"] in ("M", "W", "D", "4H", "3D") else 9, abs(z["d_pips"])))
        lv.append(row)
    out["levels_near_his"] = lv
    # lower-TF pair levels at his entry (diagnostic: no book below 4H in the engine)
    bars = drop_off_session(upto(pair, A))
    ltf = {}
    mt = build_mtf_m15(bars, ["1H", "4H", "D", "W", "M", "2H", "30m", "15m"])
    for tf in ("2H", "1H", "30m", "15m"):
        b = mt[tf]
        arr = list(zip(b.o, b.h, b.l, b.c, b.end))[-600:]
        hits = []
        for x in detect_levels(arr, tf, p.tol_overlap_frac):
            if abs(x.price - t["entry"]) <= max(2 * pip, 0.3 * sd):
                hits.append(dict(kind=x.kind, price=float(x.price), d_pips=round((x.price - t["entry"]) / pip, 1), t_form=ts(x.t_form)))
        ltf[tf] = hits[-4:]
    out["ltf_levels_at_entry"] = ltf
    # storylines (machines) alive in the last 30 days
    ms = []
    for m in r.machines:
        if m.t_formed is None or m.t_formed < lo30:
            continue
        ms.append(num(dict(id=m.id, B=m.B, dir=m.dir, K=m.K.price, K_kind=m.K.kind, K_tf=m.K.tf, state=m.state, rej=ts(m.rej_end),
                           rej_range=m.rej_range, R=m.R.price, R_t=ts(e.mtf[m.L].end[m.R.idx]), same_candle=m.same_candle,
                           confirm=ts(m.confirm_end), grade=m.grade, targets=m.targets, target_ref=m.target_ref, flags={k: v for k, v in m.flags.items() if v})))
    out["machines"] = ms
    out["story_trace"] = [num({k: (ts(v) if k == "t" else v) for k, v in ev.items()}) for ev in e.story.trace if ev.get("t") is not None and ev["t"] >= lo30]
    # gate blocks in [A-5d, A]
    g = [x for x in e.trace_gate if x["t"] >= lo5]
    out["gate_blocks"] = {}
    for x in g:
        k = x["id"]
        z = out["gate_blocks"].setdefault(k, dict(B=x["B"], dir=x["dir"], n=0, first=ts(x["t"]), last=None, dirs=None))
        z["n"] += 1; z["last"] = ts(x["t"]); z["dirs"] = x["dirs"]
    # entry trace [A-5d, A]
    def etrace(eng):
        rows = [num({k: (ts(v) if k == "t" else v) for k, v in ev.items()}) for ev in eng.entry.trace if ev.get("t") is not None and ev["t"] >= lo5]
        return rows
    out["entry_trace"] = etrace(e)
    out["entry_trace_nogate"] = etrace(e0)
    sig = r.signals
    out["orders"] = num(sig[(sig.time >= A - pd.Timedelta(days=5))].to_dict("records")) if len(sig) else []
    for o in out["orders"]:
        o["time"] = ts(o["time"])
    s0 = r0.signals
    out["orders_nogate"] = num(s0[(s0.time >= A - pd.Timedelta(days=5))][["time", "tf_e", "dir", "entry", "stop", "target", "rr", "story", "status"]].to_dict("records")) if len(s0) else []
    for o in out["orders_nogate"]:
        o["time"] = ts(o["time"])
    out["machines_nogate_confirmed"] = [num(dict(id=m.id, B=m.B, dir=m.dir, K=m.K.price, confirm=ts(m.confirm_end), state=m.state)) for m in r0.machines
                                        if m.confirm_end is not None and m.confirm_end >= lo30]
    return out


# ------------------------------------------------------------------ stage 2: first divergence (automatic, reviewed against the photos)
STAGES = ["level", "story", "rejection", "breakout", "lifecycle", "alignment", "entry_zone", "stop", "target", "rr", "match"]


def outcome(tid, vm):
    v = vm.get(tid, {})
    if v.get("first_kind") == "pre-trade":
        return ("W" if (v.get("r_sf") or 0) > 0 else "L"), v.get("r_sf")
    lt = v.get("last_touch") or {}
    r = lt.get("r_sf")
    return (("W" if r > 0 else "L") if r is not None else "?"), r


def first_divergence(o, look_days=10):
    """Pipeline stages at A, in his direction (engine run on bars ending <= A):
    level      no M/W/D/4H engine level within tol of his entry or of any HTF level he drew
    story      no D/W/M storyline machine in his direction created in [A-10d, A] (no HTF tap + close-back rejection credited)
    rejection  machines created but every one abandoned by a B close beyond K before its breakout
    breakout   machines pending / CHoCH-only / abandoned because the target was tagged before the breakout (no confirmation)
    lifecycle  confirmed in his direction, but none still CONFIRMED at A (DONE at its final target, replaced, invalidated)
    alignment  a CONFIRMED storyline in his direction is alive at A but the W+D+4H gate blocks it
    entry_zone gate passes but no order within tol of his entry (no entry-TF break, zone used / outside HTF zone, or the zone sits elsewhere)
    stop / target / rr   the nearest entry attempt was rejected for the stop cap / no target / min RR
    match      an engine order within tol of his entry exists in [A-5d, A]"""
    d = 1 if o["dir"] == "buy" else -1
    A = pd.Timestamp(o["A"], tz="UTC")
    lo = A - pd.Timedelta(days=look_days)
    tol_pips = o["tol_pips"]
    pipv = o["pip"]
    E = o["his"]["entry"]
    lv_hit = any(x["tf"] in ("M", "W", "D", "4H") and abs(x["d_pips"]) <= tol_pips for r in o["levels_near_his"] for x in r["engine"])
    ms = [m for m in o["machines"] if m["dir"] == d and pd.Timestamp(m["rej"], tz="UTC") >= lo]
    ev = {}
    for e in o["story_trace"]:
        if e.get("id"):
            ev.setdefault(e["id"], []).append(e["ev"])
    alive = [m for m in ms if m["state"] == "CONFIRMED"]
    alive_all = [m for m in o["machines"] if m["dir"] == d and m["state"] == "CONFIRMED"]
    conf = [m for m in ms if m["confirm"] is not None]
    orders = [x for x in o["orders"] if x["dir"] == d]
    near_orders = [x for x in orders if abs(x["entry"] - E) / pipv <= max(tol_pips * 2, 5)]
    det = {"level_hit": lv_hit, "n_story": len(ms), "n_confirmed": len(conf), "alive": [m["id"] for m in alive_all]}
    if near_orders:
        return "match", det
    if not lv_hit:
        return "level", det
    if alive_all:
        dirs = o["dirs"]
        if not (dirs.get("W") == d and dirs.get("D") == d and dirs.get("4H") == d):
            det["gate_fail"] = [tf for tf in ("W", "D", "4H") if dirs.get(tf) != d]
            return "alignment", det
        et = [x for x in o["entry_trace"] if x["dir"] == d and x["ev"] == "reject"]
        why = [x["why"] for x in et]
        det["rejects"] = why
        if not et:
            return "entry_zone", det
        near = sorted(et, key=lambda x: abs(((x["zone"][1] if d > 0 else x["zone"][0]) - E)) if x.get("zone") else 1e9)[0]
        w = near["why"]
        return {"stop_cap": "stop", "no_target": "target", "min_rr": "rr"}.get(w, "entry_zone"), det
    if not ms:
        return "story", det
    if conf:
        det["ended"] = sorted({e for m in conf for e in ev.get(m["id"], []) if e in ("done_final_target", "done_replaced_same_dir", "invalidated_B_close_beyond_K", "invalidated_by_opposite", "invalidated_monthly")})
        return "lifecycle", det
    evs = [e for m in ms for e in ev.get(m["id"], [])]
    if all(("abandon_B_close_beyond_K" in ev.get(m["id"], [])) for m in ms):
        return "rejection", det
    det["pending"] = sorted({m["state"] for m in ms}) + sorted({e for e in evs if e.startswith("abandon") or e == "superseded"})
    return "breakout", det


def bo_levels(pair, A, d, tfs=("D", "4H", "2H", "1H", "30m", "15m"), nbars=300):
    """Broken swings on the line chart (k=1 close pivots) in his direction, per TF, up to A: buy -> swing HIGHS later closed above
    (a breakout level he can buy the retest of), sell -> swing LOWS later closed below.  Also un-swept swing wicks beyond (liquidity)."""
    from kk2.engine.structure import pivots_from_closes
    bars = drop_off_session(upto(pair, A))
    mt = build_mtf_m15(bars, ["1H", "4H", "D", "W", "M", "2H", "30m", "15m"])
    out = {}
    for tf in tfs:
        b = mt[tf]
        n0 = max(0, b.n - nbars)
        c, h, l = b.c[n0:], b.h[n0:], b.l[n0:]
        pv = pivots_from_closes(c, 1, collapse=False)
        brk, liq_hi, liq_lo, piv = [], [], [], []
        for p in pv:
            later = c[p.idx + 1:]
            piv.append((p.kind, float(c[p.idx]), float(h[p.idx] if p.kind == "H" else l[p.idx]), int(n0 + p.idx)))
            if d > 0 and p.kind == "H":
                k = np.flatnonzero(later > c[p.idx])
                if len(k):
                    brk.append((float(c[p.idx]), float(h[p.idx]), int(n0 + p.idx), int(n0 + p.idx + 1 + k[0])))
            if d < 0 and p.kind == "L":
                k = np.flatnonzero(later < c[p.idx])
                if len(k):
                    brk.append((float(c[p.idx]), float(l[p.idx]), int(n0 + p.idx), int(n0 + p.idx + 1 + k[0])))
            if p.kind == "H" and not (h[p.idx + 1:] >= h[p.idx]).any():
                liq_hi.append(float(h[p.idx]))
            if p.kind == "L" and not (l[p.idx + 1:] <= l[p.idx]).any():
                liq_lo.append(float(l[p.idx]))
        out[tf] = dict(brk=brk, liq_hi=liq_hi, liq_lo=liq_lo, n=b.n, end=b.end, piv=piv)
    return out


def anchors(t, o, B, shift=0.0):
    """His entry / stop / target vs engine objects.  shift (price units) moves all his prices (chance control)."""
    d = 1 if t["direction"] == "buy" else -1
    pipv = o["pip"]
    sd = abs(t["entry"] - t["stop"])
    tol = max(2 * pipv, 0.25 * sd)
    E, S, T = t["entry"] + shift, t["stop"] + shift, t["target"] + shift
    res = {}
    # entry = retest of a broken swing (close or wick) on some TF, broken within the last 60 bars of that TF
    hit = []
    for tf, z in B.items():
        for pc, pw, i, j in z["brk"]:
            if z["n"] - j > 60:
                continue
            if abs(pc - E) <= tol or abs(pw - E) <= tol:
                hit.append((tf, "close" if abs(pc - E) <= abs(pw - E) else "wick"))
    res["entry_bo_retest"] = hit
    # entry = engine HTF key level (M/W/D/4H book)
    res["entry_engine_level"] = [(r["tf"], r["kind"]) for rr in o["levels_near_his"] if rr["his"] == "entry" for r in rr["engine"]
                                 if r["tf"] in ("M", "W", "D", "4H") and abs(r["price"] - E) <= tol] if shift == 0 else None
    # entry = R (breakout reference) or K of an engine storyline in his direction (30d)
    res["entry_story_R"] = [m["id"] for m in o["machines"] if m["dir"] == d and abs(m["R"] - E) <= tol]
    res["entry_story_K"] = [m["id"] for m in o["machines"] if m["dir"] == d and abs(m["K"] - E) <= tol]
    # target = un-swept swing wick (liquidity) beyond the entry on some TF, or a swing close
    tl = []
    for tf, z in B.items():
        for x in (z["liq_hi"] if d > 0 else z["liq_lo"]):
            if abs(x - T) <= tol:
                tl.append((tf, "unswept_wick"))
        for k, pc, pw, i in z["piv"]:
            if (k == "H") == (d > 0) and abs(pc - T) <= tol:
                tl.append((tf, "swing_close"))
    res["target_liq"] = tl
    # stop = just beyond a swing wick (opposite side) between stop and entry, within tol of the stop
    sl = []
    for tf, z in B.items():
        for k, pc, pw, i in z["piv"]:
            if (k == "L") == (d > 0) and z["n"] - i <= 60 and abs(pw - S) <= tol:
                sl.append(tf)
    res["stop_swing"] = sl
    res["stop_pips"] = sd / pipv
    return res


def classify(ids):
    T = trades()
    vm = {r["trade_id"]: r for r in json.load(open(os.path.join(HERE, "verify_m1.json")))["trades"]}
    rows = []
    rng = np.random.default_rng(11)
    for i in ids:
        o = json.load(open(os.path.join(SCR, f"{i}.json")))
        t = T[i]
        st, det = first_divergence(o)
        w, r = outcome(i, vm)
        d = 1 if t["direction"] == "buy" else -1
        B = bo_levels(t["pair"], pd.Timestamp(t["first_post_time"]), d)
        an = anchors(t, o, B)
        sd = abs(t["entry"] - t["stop"])
        ctrl = []
        for k in (-4, -3, -2, 2, 3, 4):           # chance control: same prices shifted by k stop distances (k*stop, both sides)
            a2 = anchors(t, o, B, shift=k * sd)
            ctrl.append({kk: bool(v) for kk, v in a2.items() if kk in ("entry_bo_retest", "entry_story_R", "entry_story_K", "target_liq", "stop_swing")})
        rows.append(dict(trade_id=i, pair=t["pair"], dir=t["direction"], set="pre" if i in PRE17 else "live", outcome=w, r=r,
                         split="TRAIN" if pd.Timestamp(t["first_post_time"]) < pd.Timestamp("2025-12-02 09:20:35", tz="UTC") else "TEST",
                         chart_tfs=t["chart_tfs"], stage=st, det=det, anchors=num(an), ctrl=ctrl))
    return rows


def main():
    if sys.argv[1] == "classify":
        rows = classify(PRE17 + LIVE30)
        json.dump(rows, open(os.path.join(SCR, "classify.json"), "w"), indent=1, default=str)
        json.dump(rows, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "forensics_classify.json"), "w"), indent=1, default=str)
        return
    ids = sys.argv[2].split(",") if len(sys.argv) > 2 else PRE17 + LIVE30
    T = trades()
    os.makedirs(SCR, exist_ok=True)
    for i in ids:
        o = dump_one(T[i])
        json.dump(o, open(os.path.join(SCR, f"{i}.json"), "w"), indent=1, default=str)
        print(i, "machines", len(o["machines"]), "orders", len(o["orders"]), "nogate orders", len(o["orders_nogate"]), flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("dump", "classify"):
        main()


# ------------------------------------------------------------------ (A) what Kevin drew / said, read from his photos (first post, plus follow-ups where the
# first post has no levels).  Fields: htf = HTF level (price, TF, type) the story rests on; tap = tap/rejection he points to; bo = breakout he cites;
# entry = entry zone and why; stop = stop anchor; target = target anchor.  "BO retest" = limit at a level that price has just closed through.
NOTES = {
    "T002": dict(htf="4H line 0.57311 = top of the 28 Aug 4H base (the last 4H swing close before the daily low was tapped)", tap="daily low 0.5706 area tapped/rejected 28 Aug (engine D451B472)",
                 bo="4H rally closed above 0.5731 on 29 Aug, ran to 0.5786", entry="BO retest: limit at 0.57311 after the expansion ('LTF confirmation')", stop="7.9 pips below the line",
                 target="0.57708, below the 4H high 0.57864"),
    "T004": dict(htf="4H lower high under 0.67924 (daily A level)", tap="0.6792-0.6798 rejected 30 Aug-2 Sep", bo="4H closed below the 0.6758 range low on 3 Sep",
                 entry="BO retest: sell 0.67581 = the broken range low, after an IDM sweep (drawn M-shape)", stop="13.5 pips above, beyond the IDM high", target="0.67038/0.6641 = prior 4H swing-low wick (22 Aug)"),
    "T007": dict(htf="daily level 0.66334 (D A of 14 Aug = the daily swing that the 23 Aug rally broke)", tap="none yet: limit placed before price reached it", bo="daily rally of 23 Aug broke it (old BO)",
                 entry="BO retest on D: limit at the broken daily level", stop="13.9 pips below", target="0.6704/0.67057 = daily body low of 21-22 Aug (next daily level)"),
    "T009": dict(htf="daily 1.30096 = July daily high (D A of 17-18 Jul)", tap="none yet (pullback toward it)", bo="Aug weekly rally closed above it",
                 entry="BO retest on D of the July high", stop="11.2 pips below", target="1.31197 (drawn 'GU Daily' path to ~1.325 = the Aug high)"),
    "T086": dict(htf="4H body-junction (V/OC) 2.0707 at the base of the 11 Jun bull candle", tap="CPI dip into the level", bo="4H close above the 10-11 Jun minor highs ('market structure ABC')",
                 entry="4H level itself (limit), 'just 1 line on the chart'", stop="10 pips below", target="2.0813 = origin of the 10 Jun drop (4H swing high)"),
    "T110": dict(htf="daily A 148.141 (11-12 Aug body junction)", tap="22 Aug wick 148.8 then 25 Aug bearish close (daily rejection)", bo="'H4 BO level' 147.71 (1H chart)",
                 entry="limit at the daily key level 148.14 (retest from below)", stop="148.249, 11 pips above", target="146.22 = daily swing-low wick of 14 Aug"),
    "T112": dict(htf="4H zone 3365.7-3367.5 = body junction at the base of the 26 Aug breakout candle; 3356 lower 4H level", tap="none (anticipated)", bo="4H bull candle closed above the 25 Aug range",
                 entry="limit at the 4H zone top (BO candle base)", stop="(not drawn) lower key level 3356", target="3404 = above the 4H high"),
    "T120": dict(htf="96.004 key level (1H double top at an older HTF line); 96.300 above", tap="1H double top at 96.0 on 27 Aug, no daily close yet", bo="none drawn ('if you get your LTF confirmation')",
                 entry="current price 95.93 under the level", stop="(not drawn) the 96.004 level", target="95.30 = range low (1H swing lows)"),
    "T122": dict(htf="lows 1.1575/1.1583 swept on 27 Aug (daily levels)", tap="27 Aug sweep below 1.1583 and close back", bo="2H close above the 27 Aug consolidation high ~1.162",
                 entry="BO retest: 2H line 1.162 ('buy continuation')", stop="(not drawn) 1.15834 level", target="1.174 line (1.177 above)"),
    "T126": dict(htf="0.93293 long HTF line (daily/weekly level)", tap="27-28 Aug wick to 0.9318 and close back above", bo="'H4 BO' line ~0.9346 (4H swing high before the tap)",
                 entry="2H line 0.93395 just above the level (retest zone under the H4 BO)", stop="0.93293 HTF line", target="'DBO' 0.9396 = daily breakout level (the daily swing high)"),
    "T131": dict(htf="weekly OC/V 0.86574 (Aug weekly body junction); 0.86361 weekly level below", tap="expected: sweep of the 4H low 0.8660 into the weekly level", bo="none (anticipated)",
                 entry="limit at the weekly level", stop="(not drawn) 0.86361 weekly level", target="0.87256 weekly level (July body)"),
    "T136": dict(htf="4H level 147.94 (3 Sep body junction / range neckline); 148.88 key level above", tap="expected: sweep of minor 4H highs 147.55/147.88 into 147.94", bo="4H close below 146.6-147.0 lows on 9 Sep",
                 entry="limit at the 4H level after IDM sweeps", stop="(not drawn) 148.88 key level", target="145.85, below the 146.3 swing-low wick"),
    "T138": dict(htf="15m/1H line 1.3536 = 11 Sep range high (prior swing high)", tap="11 Sep sweep of 1.3505 low", bo="impulsive close above 1.3536 on 11 Sep",
                 entry="BO retest of 1.3536", stop="11 pips below (1.3525)", target="1.35903, just below the 1.3595 line"),
    "T149": dict(htf="30m line 178.319 = 11 Nov early swing-high close; 178.826 HTF line", tap="re-entry after the 178.15 buy", bo="30m close above 178.32",
                 entry="BO retest of 178.319 ('precise entry, good stacking')", stop="6.4 pips below", target="178.826 HTF line"),
    "T154": dict(htf="2H range: 1.40062 older line, range high 1.4066", tap="18 Nov dip to the range low", bo="'DRD H4 BO' (19:12 post)",
                 entry="2H line 1.40115 (range-low level)", stop="1.40062 line", target="1.4066 range high"),
    "T202": dict(htf="15m range 1.0568 (28 Jan consolidation highs); 1.06151 HTF line", tap="28 Jan low 1.0537 swept", bo="15m spike close above 1.0568",
                 entry="BO retest of 1.05685 ('my entries are simply break out retest', post 5777)", stop="8.5 pips below", target="1.06152 HTF line (Tp1 1.0597)"),
    "T219": dict(htf="daily zone 0.54421 (D level); 4H minor low 0.5445", tap="reaction from the daily zone", bo="'we need a proper H4 alignment = H4 breakout after reacting from our daily zone' (DRD H4 BO)",
                 entry="0.54465 just above the daily zone (planned, conditional on the H4 BO)", stop="0.54404 below the daily zone", target="0.54978 = 4H swing high"),
    "T032": dict(htf="daily line-chart level 169.613 (30-31 Jan close), broken 4-5 Feb", tap="12-14 Feb retest from below, wick above, close back", bo="none needed (flipped daily level)",
                 entry="sell at the flipped daily level", stop="12.5 pips above", target="167.63 daily level, 166.42 low"),
    "T080": dict(htf="30m line 0.8172 = 5 Jun range top", tap="6 Jun sweep below", bo="rally above 0.8172 earlier", entry="BO retest of 0.8172 after the sweep", stop="7 pips below", target="0.8229 prior high"),
    "T111": dict(htf="15m level 1.16405 (26 Aug consolidation close)", tap="sweep of the minor 15m high 1.1638", bo="15m close below 1.1624 swing low", entry="15m level after the IDM sweep", stop="8 pips above", target="1.15976 ('EU should sell till we take out 1.15971')"),
    "T113": dict(htf="4H zone 3365.7 (from T112); 15m range 3370.7", tap="15m sweep of the 26 Aug low", bo="15m close above the range", entry="15m range top 3370.67 (BO retest)", stop="3367.37 just above the 4H zone", target="3404.5 HTF line; Tp1 15m high"),
    "T132": dict(htf="H4 open-close 0.65822 (8 Sep body junction)", tap="1H dip into it", bo="1H bullish engulfing", entry="the H4 OC level", stop="5 pips below", target="0.66249 HTF line"),
    "T137": dict(htf="45m A-level 1.35621 (9 Sep drop origin, 'fresh vs unfresh key level')", tap="10 Sep wick into it", bo="45m drop below 1.3530", entry="limit at the fresh 45m level", stop="12 pips above", target="'D BO' 1.34335 = daily breakout level (daily swing low)"),
    "T143": dict(htf="'H4' level ~173.71 (4H body junction)", tap="22 Sep 1H dip into the H4 level", bo="'H1BO' 173.858 = 1H swing-high close", entry="BO retest of the H1BO line", stop="6.6 pips below", target="174.291 HTF line; TP1 = 1H high wick 174.17"),
    "T145": dict(htf="weekly level 0.80125, levels 0.80147/0.80386", tap="27 Oct sweep of the 0.8040 low", bo="15m close above the consolidation 0.8055", entry="BO retest 0.80553", stop="5.3 pips below", target="0.80959 = 26 Oct swing-high wick"),
    "T148": dict(htf="45m level 2.026; 2.0283 swept low", tap="5-6 Nov sweep of the low (circle marks the level touch)", bo="45m close above 2.030", entry="45m level 2.03009 (retest)", stop="9.4 pips below", target="2.04874 HTF line"),
    "T165": dict(htf="daily confirmed bullish 24 Nov; 1H sweep of 2.02605", tap="1H sweep low", bo="1H close above the 25 Nov consolidation 2.0284", entry="BO retest 2.02844", stop="below the consolidation low", target="2.0366 = 21 Nov swing-high wick (DOL); Tp1 prior 1H high"),
    "T166": dict(htf="15m IRL 110.589 (range swing low); BO 110.8", tap="26 Nov dip to IRL", bo="15m close above 110.8", entry="IRL level 110.589 (1st), BO retest 110.93 (2nd)", stop="10 pips below", target="111.445"),
    "T169": dict(htf="daily key level after PDL sweep (post 4263)", tap="27 Nov 15m sweep of 0.9318", bo="15m impulsive close above the 0.9325 range high", entry="BO retest 0.93251", stop="range low 0.93212", target="0.9347 prior high"),
    "T173": dict(htf="2H base 193.24-193.42 (1-2 Dec lows)", tap="2 Dec 2H sweep below", bo="2H close above the base", entry="2H level 193.422 (top of base bodies)", stop="11 pips below", target="194.524 = 28 Nov swing-high wick (DOL)"),
    "T181": dict(htf="daily BO bearish + 1H key level + PDH (post 4888)", tap="11 Dec 15m range top 1.8486", bo="15m break of 1.8464", entry="15m level 1.84792 under the range high", stop="range high 1.84863", target="1.83798 HTF line"),
    "T182": dict(htf="45m key level 155.094 (11 Dec drop base, alert icon)", tap="expected dip into it", bo="none drawn (projection)", entry="limit at the 45m level", stop="10 pips below", target="156.168 above the 155.949 swing high"),
    "T201": dict(htf="1H level 91.83 (27 Jan base under the drop candle); 91.5 level", tap="27 Jan wick to 91.45 and close back", bo="1H close back above 91.83", entry="1H level 91.83", stop="9.8 pips below", target="92.584 above the 92.3 swing high"),
    "T218": dict(htf="4H level 109.19 (20 Feb V close); 107.80 level", tap="22-23 Feb dip to it", bo="(advanced-structure zig-zag projection)", entry="4H level 109.19", stop="109.081", target="110.66 HTF line"),
    "T229": dict(htf="1H swing high 0.5940-0.5943 (5 Mar)", tap="5 Mar top", bo="1H drop below the 4 Mar low (7R mark)", entry="sell at the swing-high level", stop="9 pips above", target="0.58362 below the Mar lows"),
    "T247": dict(htf="15m range 2.2945-2.2990 (17 Apr morning box); 2.29371 range low", tap="17 Apr sweep below the range", bo="15m close back above 2.2937 ('inter and ext BO')", entry="retest of the range low 2.29326", stop="16.5 pips below", target="2.3057 HTF line"),
    "T249": dict(htf="(no lines drawn) 30m pullback low 0.5742", tap="26 Apr 30m higher low", bo="'simple alignment' (multi-TF)", entry="30m higher-low level 0.57423", stop="5.7 pips below", target="0.57941"),
    "T252": dict(htf="1H range top 116.664 (22-24 Apr)", tap="28 Apr dip back to it", bo="27 Apr rally above the range", entry="BO retest 116.664", stop="8.7 pips below", target="117.205 (Tp1 117.08 recent high)"),
    "T266": dict(htf="15m levels 1.88458/1.88218/1.88024 (lines from 11 May)", tap="12 May rally into 1.8802", bo="'Breakout -> H4 QMR -> M45 alignment'", entry="15m level 1.88024", stop="1.881", target="1.87389 line (Tp1 prior low)"),
    "T269": dict(htf="1H higher low 0.78442 (15 May pullback close); 0.7814/0.78094 levels", tap="18-19 May dip to it", bo="'breakout of May 17 high' 0.7877", entry="1H level 0.78442", stop="5.5 pips below", target="0.7925 prior high line"),
    "T272": dict(htf="2H breakdown level 1.98498 (20 May first close below); 1.98853/1.99103 above", tap="21 May retest from below", bo="2H close below 1.985 on 20 May", entry="BO retest 1.98498 ('entry later came')", stop="15.6 pips above", target="1.97191 (Tp1 prior low 1.9772)"),
    "T281": dict(htf="2H lower-high level 213.445 (23-24 Jun)", tap="24 Jun wick into it", bo="2H lower highs, 'all TFs same direction'", entry="2H level 213.445", stop="13 pips above", target="212.401 = swing-low wick line"),
    "T286": dict(htf="double line 0.7025 (HTF top)", tap="28 Jul lower high under it", bo="1H turn down", entry="0.70069 lower-high level", stop="6 pips above", target="0.69625 just above the swing-low line"),
    "T296": dict(htf="daily level 4348.32 (lows)", tap="8-9 Sep 4H wick below and close back", bo="none drawn", entry="limit at the daily level", stop="$8.4 below", target="4437.31 = 4H lower-high close"),
    "T298": dict(htf="4H range-top 1.1211 (old 4H body level)", tap="14 Oct wick into it", bo="SLK bot alert", entry="range-top level", stop="5.4 pips above", target="1.11522 range low"),
    "T299": dict(htf="4H range-top 1.32726", tap="14 Oct wick into it", bo="SLK bot alert", entry="range-top level", stop="7.6 pips above", target="1.31806 range low"),
    "T304": dict(htf="15m level 1.54403 (break level of the 3 Dec consolidation); 1.5462 swing high", tap="3 Dec retest from below", bo="15m close below 1.544", entry="BO retest 1.54403", stop="8.5 pips above", target="1.53919 above the lower line"),
}
