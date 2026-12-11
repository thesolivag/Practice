"""Replay Kevin King ground-truth calls against the kk2 engine.

Usage (repo root):  python3 -m kk2.replay.run_replay --tag default [--params '{"min_rr": 3.0}'] [--splits all|train]

No lookahead: the engine is a causal bar-by-bar driver (bars.py drops unfinished bars; a truncated-data test is run by
`--causality-check`).  The engine is run once per pair over the whole file and every observation is read from state/orders
stamped at or before the record's window end, which is equivalent to running "up to the window".
Scoring rules are documented in REPORT.md (section Method) and in the functions below.
"""
import argparse, hashlib, json, os, pickle, sys
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

from kk2.engine.bars import load_h1, TF_ORDER
from kk2.engine.engine import Engine
from kk2.engine.params import PRE_ALIGN as DEFAULT   # pre-ENGINE_ALIGNMENT default (target_mode="nearest"), so the reports written with it reproduce
from kk2.engine.story import LADDER
from kk2.engine.entry import pip_size

HERE = os.path.dirname(os.path.abspath(__file__))
PRICES = os.environ.get("KK2_PRICES", "/tmp/claude-0/s/439278906345/scratchpad/prices")
CACHE = os.environ.get("KK2_CACHE", "/tmp/claude-0/s/439278906345/scratchpad/replay_cache")

TOL_T = pd.Timedelta(hours=24)       # +-1 day around the record window
TOL_ENTRY = 0.001                    # entry within 0.1% of price (~spread-ish tolerance requested)
FP_MAX_WINDOW_DAYS = 14              # windows longer than this are bias/context windows, not trade-sample windows
DIRMAP = {"buy": 1, "sell": -1}
TFMAP_BIAS = {"W": "W", "D": "D", "1D": "D", "M": "M", "4H": "4H", "H4": "4H"}


# ----------------------------------------------------------------------------------------------- engine run
class SnapEngine(Engine):
    """Engine.run() copy that also records bias / direction snapshots at every higher-TF event bar."""

    def run(self):
        b1 = self.mtf["1H"]
        snaps = []
        self.rej_log = []
        _orig_rej = self.entry._rej
        cur_t = {}

        def _rej(why, _o=_orig_rej, _c=cur_t, _log=self.rej_log):
            _log.append((pd.Timestamp(_c["t"], tz="UTC"), why)); _o(why)
        self.entry._rej = _rej
        _orig_on = self.entry.on_tf_close

        def _on(tf, i, bias, _o=_orig_on, _c=cur_t, _m=self.mtf):
            _c["t"] = _m[tf].end[i]
            return _o(tf, i, bias)
        self.entry.on_tf_close = _on
        last = None
        for n in range(b1.n):
            t64 = b1.end[n]
            self._manage(n)
            events = []
            for tf in self.ptr:
                bars = self.mtf[tf]
                while self.ptr[tf] < bars.n and bars.end[self.ptr[tf]] <= t64:
                    events.append((bars.end[self.ptr[tf]], TF_ORDER[tf], tf, self.ptr[tf]))
                    self.ptr[tf] += 1
            events.sort()
            entry_ev = []
            from kk2.engine.story import LADDER as LAD
            for _, _, tf, i in events:
                bars = self.mtf[tf]
                if tf in self.story.build:
                    self.story.on_B_close(tf, i)
                for B in self.story.build:
                    if LAD[B] == tf:
                        self.story.on_L_close(B, i)
                if tf in self.books:
                    self.books[tf].on_bar(bars.o[i], bars.h[i], bars.l[i], bars.c[i], bars.end[i])
                    self.mrb[tf].update(bars.o[i], bars.h[i], bars.l[i], bars.c[i], bars.end[i])
                self.structs[tf].update(bars.o[i], bars.h[i], bars.l[i], bars.c[i], bars.end[i])
                if tf in ("4H", "2H", "1H"):
                    entry_ev.append((tf, i))
            self._ladder_hooks(events, n)
            if events:
                dirs = self.dirs()
                biases = self._biases(dirs, t64)
                bias = next((b for b in biases if b["ladder"] == "WT"), None)
                if entry_ev:
                    for b_ in biases:
                        for tf, i in entry_ev:
                            o = self.entry.on_tf_close(tf, i, b_)
                            if o is not None:
                                self._place(o, n)
                last = (pd.Timestamp(t64, tz="UTC"), {k: int(v) for k, v in dirs.items()},
                        None if bias is None else (bias["dir"], bias["driving_tf"], bias["grade"], bool(bias["counter_trend"]),
                                                   bias["machine"].id),
                        tuple(sorted((m.B, m.dir) for m in self.story.machines if m.state == "CONFIRMED")),
                        {b_["ladder"]: b_["dir"] for b_ in biases if b_["ladder"] != "WT"})
                snaps.append(last)
        res = self._result()
        levels = []
        for tf, bk in self.books.items():
            for lv in bk.all:
                levels.append((tf, float(lv.price), pd.Timestamp(lv.t_form, tz="UTC"), lv.kind, lv.n_flips))
        machines = [(m.id, m.B, m.dir, m.state, m.grade, pd.Timestamp(m.confirm_end, tz="UTC") if m.confirm_end is not None else None,
                     pd.Timestamp(m.t_formed, tz="UTC")) for m in self.story.machines]
        mK = {m.id: float(m.K.price) for m in self.story.machines}
        mK.update({k: float(m.K.price) for k, m in self.ladder_machines.items()})
        return {"sig": res.signals, "trades": res.trades, "rejects": res.rejects, "snaps": snaps, "levels": levels,
                "machines": machines, "rej_log": self.rej_log, "mK": mK}


def _engine_hash():
    d = os.path.join(os.path.dirname(HERE), "engine")
    h = hashlib.sha1()
    for f in sorted(os.listdir(d)):
        if f.endswith(".py"):
            h.update(open(os.path.join(d, f), "rb").read())
    h.update(open(os.path.abspath(__file__), "rb").read())
    return h.hexdigest()


def params_key(p):                      # includes the engine source hash: a code change can never reuse a stale cache pickle
    return hashlib.sha1((repr(p) + _engine_hash()).encode()).hexdigest()[:10]


def run_pair(args):
    pair, p = args
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, f"{pair}_{params_key(p)}.pkl")
    if os.path.exists(f):
        return pair, pickle.load(open(f, "rb"))
    h1 = load_h1(os.path.join(PRICES, f"{pair}_H1.csv.gz"))
    out = SnapEngine(pair, h1, p).run()
    pickle.dump(out, open(f, "wb"))
    return pair, out


# ----------------------------------------------------------------------------------------------- helpers
def ts(s):
    return pd.Timestamp(s, tz="UTC")


def snap_at(res, t):
    snaps = res["snaps"]
    lo, hi, k = 0, len(snaps), -1
    while lo < hi:
        mid = (lo + hi) // 2
        if snaps[mid][0] <= t:
            k, lo = mid, mid + 1
        else:
            hi = mid
    return snaps[k] if k >= 0 else None


def order_table(res):
    sig = res["sig"]
    if sig is None or len(sig) == 0:
        return pd.DataFrame()
    s = sig.copy()
    tr = res["trades"]
    if tr is not None and len(tr):
        m = tr.set_index("order")
        s["fill_time"] = s["order"].map(m["entry_time"])
        s["exit_time"] = s["order"].map(m["exit_time"])
        s["r"] = s["order"].map(m["r"])
        s["exit_reason"] = s["order"].map(m["reason"])
    else:
        s["fill_time"] = pd.NaT; s["exit_time"] = pd.NaT; s["r"] = np.nan; s["exit_reason"] = None
    return s


def in_win(t, a, b):
    return pd.notna(t) and a <= t <= b


def candidates(ot, rec, a, b, direction=None):
    """orders of the record's pair whose creation OR fill time lies in [a,b]; optionally same direction."""
    if len(ot) == 0:
        return ot
    m = ot.apply(lambda r: in_win(r["time"], a, b) or in_win(r["fill_time"], a, b), axis=1)
    c = ot[m]
    if direction in (1, -1):
        c = c[c["dir"] == direction]
    return c


def num_levels(rec):
    out = []
    for k, v in (rec.get("levels") or {}).items():
        vs = v if isinstance(v, list) else [v]
        for x in vs:
            if isinstance(x, (int, float)) and not isinstance(x, bool):
                out.append((k, float(x)))
    return out


TFWORD = [("monthly", "M"), ("weekly", "W"), ("daily", "D"), ("4H", "4H"), ("H4", "4H"), ("3D", None), ("1H", None)]


def level_tf(name):
    n = name.lower()
    for w, tf in [("monthly", "M"), ("weekly", "W"), ("daily", "D"), ("4h", "4H"), ("h4", "4H")]:
        if n.startswith(w) or n == w:
            return tf
    if n in ("d_level", "d_kl", "d", "daily_zone", "daily_level", "daily_levels"):
        return "D"
    if n in ("w", "w_target", "weekly_level", "weekly_levels"):
        return "W"
    if n in ("m", "monthly_oc", "monthly_levels", "monthly_low", "monthly_level"):
        return "M"
    return None


# ----------------------------------------------------------------------------------------------- scoring
def window_diag(rec, res, d):
    a, b = ts(rec["date_window"]["start_utc"]), ts(rec["date_window"]["end_utc"])
    sn = [x for x in res["snaps"] if a <= x[0] <= b]
    n = len(sn)
    out = {"bias_frac_dir": (sum(1 for x in sn if x[2] and x[2][0] == d) / n) if n and d else None,
           "bias_frac_any": (sum(1 for x in sn if x[2]) / n) if n else None}
    rc = {}
    for t, w in res.get("rej_log", []):
        if a - TOL_T <= t <= b + TOL_T:
            rc[w] = rc.get(w, 0) + 1
    out["rejects_in_window"] = rc
    return out


def score_trade(rec, res, ot):
    a = ts(rec["date_window"]["start_utc"]) - TOL_T
    b = ts(rec["date_window"]["end_utc"]) + TOL_T
    d = DIRMAP.get(rec["direction"])
    out = {"scored": True}
    if d is None:
        return {"scored": False, "why": "direction unknown"}
    cand = candidates(ot, rec, a, b, d)
    anyc = candidates(ot, rec, a, b, None)
    out["n_same_dir_orders"] = int(len(cand)); out["n_opp_dir_orders"] = int(len(anyc) - len(cand))
    # diagnostics: engine bias direction during window (at window start / end)
    s0, s1 = snap_at(res, ts(rec["date_window"]["start_utc"])), snap_at(res, ts(rec["date_window"]["end_utc"]))
    out["bias_dir_start"] = None if s0 is None or s0[2] is None else s0[2][0]
    out["bias_dir_end"] = None if s1 is None or s1[2] is None else s1[2][0]
    out["dir_match_dir"] = bool(len(cand) > 0)
    out.update(window_diag(rec, res, d))
    e = rec.get("entry")
    if e:
        tol = TOL_ENTRY * e
        near = cand[(cand["entry"] - e).abs() <= tol] if len(cand) else cand
        out["entry_scored"] = True
        out["match_full"] = bool(len(near) > 0)
        if len(cand):
            j = (cand["entry"] - e).abs().idxmin()
            out["closest_entry_dist_pips"] = float(abs(cand.loc[j, "entry"] - e) / pip_size(rec["pair"]))
        if len(near):
            j = (near["entry"] - e).abs().idxmin()
            o = near.loc[j]
            pip = pip_size(rec["pair"])
            out["engine"] = {"order": o["order"], "tf_e": o["tf_e"], "model": o["model"], "entry": float(o["entry"]),
                             "stop": float(o["stop"]), "target": float(o["target"]), "rr": float(o["rr"]),
                             "grade": o["grade"], "status": o["status"], "created": str(o["time"]),
                             "fill": None if pd.isna(o["fill_time"]) else str(o["fill_time"]), "r": None if pd.isna(o["r"]) else float(o["r"])}
            if rec.get("stop"):
                out["stop_pips_kevin"] = abs(e - rec["stop"]) / pip
                out["stop_pips_engine"] = abs(o["entry"] - o["stop"]) / pip
            if rec.get("target"):
                out["tgt_pips_kevin"] = abs(rec["target"] - e) / pip
                out["tgt_pips_engine"] = abs(o["target"] - o["entry"]) / pip
            if rec.get("stop") and rec.get("target"):
                out["rr_kevin_calc"] = abs(rec["target"] - e) / abs(e - rec["stop"])
            out["rr_engine"] = float(o["rr"])
    else:
        out["entry_scored"] = False
    return out


def score_no_trade(rec, res, ot):
    a, b = ts(rec["date_window"]["start_utc"]), ts(rec["date_window"]["end_utc"])
    d = DIRMAP.get(rec["direction"])
    anyc = candidates(ot, rec, a, b, None)
    same = candidates(ot, rec, a, b, d) if d else anyc
    return {**window_diag(rec, res, d), "scored": True, "n_any": int(len(anyc)), "n_same_dir": int(len(same)), "pass_any": len(anyc) == 0,
            "pass_same": len(same) == 0,
            "orders": [] if len(anyc) == 0 else [{"dir": int(r["dir"]), "entry": float(r["entry"]), "created": str(r["time"]),
                                                  "status": r["status"]} for _, r in anyc.head(5).iterrows()]}


def score_bias(rec, res):
    d = DIRMAP.get(rec["direction"])
    if d is None:
        return {"scored": False, "why": "direction unknown/none"}
    t = ts(rec["date_window"]["end_utc"])
    s = snap_at(res, t)
    out = {"scored": True}
    if s is None:
        return {"scored": True, "tf_dir": None, "story_dir": None, "match_tf": False, "match_story": False, "why": "no engine state yet"}
    dirs, bias = s[1], s[2]
    tf = TFMAP_BIAS.get(rec["signal_tf"])
    out["signal_tf"] = rec["signal_tf"]
    out["engine_dirs"] = dirs
    if tf is None:
        out["tf_scored"] = False
    else:
        out["tf_scored"] = True
        out["tf_dir"] = dirs.get(tf)
        out["match_tf"] = dirs.get(tf) == d
    out["story_dir"] = None if bias is None else bias[0]
    out["story"] = None if bias is None else {"B": bias[1], "grade": bias[2], "counter": bias[3]}
    out["match_story"] = bias is not None and bias[0] == d
    out["story_none"] = bias is None
    # strict: full alignment (M/W/D agree with stated dir) -- stack check
    out["stack_agree_WD"] = dirs.get("W") == d and dirs.get("D") == d
    return out


def score_levels(rec, res, tol_frac, rng):
    t = ts(rec["date_window"]["end_utc"])
    lv = [x for x in res["levels"] if x[2] <= t]
    out = {"prices": [], "scored": True}
    pr = num_levels(rec)
    if not pr:
        return {"scored": False, "why": "no numeric levels"}
    for name, p in pr:
        tol = tol_frac * p
        any_hit = any(abs(x[1] - p) <= tol for x in lv)
        tf = level_tf(name)
        tf_hit = None if tf is None else any(abs(x[1] - p) <= tol and x[0] == tf for x in lv)
        htf_hit = any(abs(x[1] - p) <= tol and x[0] in ("M", "W", "D") for x in lv)
        out["prices"].append({"name": name, "price": p, "hit_any_tf": any_hit, "named_tf": tf, "hit_named_tf": tf_hit, "hit_htf": htf_hit})
    # chance baseline: random prices inside the window's observed range
    wr = (rec.get("verification") or {}).get("window_data_range")
    base = None
    if wr and wr[1] > wr[0] and lv:
        arr = np.array(sorted(x[1] for x in lv))
        arr_h = np.array(sorted(x[1] for x in lv if x[0] in ("M", "W", "D")))
        rp = rng.uniform(wr[0], wr[1], 400)
        mid = 0.5 * (wr[0] + wr[1])
        tol = tol_frac * mid
        idx = np.searchsorted(arr, rp)
        lo = np.abs(arr[np.clip(idx - 1, 0, len(arr) - 1)] - rp)
        hi = np.abs(arr[np.clip(idx, 0, len(arr) - 1)] - rp)
        base = float((np.minimum(lo, hi) <= tol).mean())
        if len(arr_h):
            idh = np.searchsorted(arr_h, rp)
            dh = np.minimum(np.abs(arr_h[np.clip(idh - 1, 0, len(arr_h) - 1)] - rp), np.abs(arr_h[np.clip(idh, 0, len(arr_h) - 1)] - rp))
            out["chance_rate_htf"] = float((dh <= tol).mean())
    out["chance_rate"] = base
    return out


# ----------------------------------------------------------------------------------------------- main
def agg_rate(items, key):
    items = [i for i in items if i is not None]
    return (sum(1 for i in items if i.get(key)), len(items))


def fmt(n_d):
    n, d = n_d
    return f"{n}/{d}" + (f" ({100*n/d:.0f}%)" if d else "")


def build_fp(recs, scored, orders_by_pair, split_ids):
    """Engine orders inside sample windows that match no Kevin trade record. Per split group."""
    out = {}
    all_trade = [r for r in recs if r["call_type"] == "trade" and r["pair"] in orders_by_pair]
    for gname, ids in split_ids.items():
        pairs = {}
        for r in recs:
            if r["id"] not in ids or r["call_type"] not in ("trade", "no_trade", "level") or r["pair"] not in orders_by_pair:
                continue
            a, b = ts(r["date_window"]["start_utc"]), ts(r["date_window"]["end_utc"])
            if (b - a).days > FP_MAX_WINDOW_DAYS:
                continue
            pairs.setdefault(r["pair"], []).append((a, b))
        tot_days, n_orders, n_fp, n_fill, n_fp_fill = 0.0, 0, 0, 0, 0
        per_pair = {}
        for pair, ws in pairs.items():
            ws.sort()
            merged = []
            for a, b in ws:
                if merged and a <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], b)
                else:
                    merged.append([a, b])
            ot = orders_by_pair[pair]
            days = sum((b - a).total_seconds() / 86400 for a, b in merged)
            cnt = fpc = fl = fpf = 0
            for a, b in merged:
                if len(ot) == 0:
                    continue
                m = ot.apply(lambda r: in_win(r["time"], a, b), axis=1)
                for _, o in ot[m].iterrows():
                    cnt += 1
                    filled = pd.notna(o["fill_time"])
                    fl += int(filled)
                    matched = False
                    for r in all_trade:
                        if r["pair"] != pair or DIRMAP.get(r["direction"]) != o["dir"]:
                            continue
                        ra, rb = ts(r["date_window"]["start_utc"]) - TOL_T, ts(r["date_window"]["end_utc"]) + TOL_T
                        if not (in_win(o["time"], ra, rb) or in_win(o["fill_time"], ra, rb)):
                            continue
                        if r.get("entry") and abs(o["entry"] - r["entry"]) > TOL_ENTRY * r["entry"]:
                            continue
                        matched = True; break
                    if not matched:
                        fpc += 1; fpf += int(filled)
            per_pair[pair] = {"days": round(days, 1), "orders": cnt, "fp_orders": fpc, "fp_filled": fpf}
            tot_days += days; n_orders += cnt; n_fp += fpc; n_fill += fl; n_fp_fill += fpf
        out[gname] = {"pair_days": round(tot_days, 1), "pair_weeks": round(tot_days / 7, 2), "orders": n_orders, "fp_orders": n_fp,
                      "fp_filled": n_fp_fill, "fp_orders_per_pair_week": round(n_fp / (tot_days / 7), 2) if tot_days else None,
                      "fp_filled_per_pair_week": round(n_fp_fill / (tot_days / 7), 2) if tot_days else None, "per_pair": per_pair}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="default")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--only", default="all", help="all | train (hold-out never touched)")
    ap.add_argument("--causality-check", action="store_true")
    a = ap.parse_args()
    p = replace(DEFAULT, **json.loads(a.params))
    recs = json.load(open(os.path.join(HERE, "ground_truth.json")))
    split = json.load(open(os.path.join(HERE, "split.json")))
    sid = {"TRAIN": set(split["train"]), "HOLD-OUT": set(split["holdout"])}
    if a.only == "train":
        sid = {"TRAIN": sid["TRAIN"]}
    use = [r for r in recs if any(r["id"] in s for s in sid.values())]
    pairs = sorted({r["pair"] for r in use if os.path.exists(os.path.join(PRICES, f"{r['pair']}_H1.csv.gz"))})
    with Pool(min(8, len(pairs))) as pool:
        runs = dict(pool.map(run_pair, [(pr, p) for pr in pairs]))
    obp = {pr: order_table(runs[pr]) for pr in pairs}
    rng = np.random.default_rng(12345)
    results = {}
    for r in use:
        sp = "TRAIN" if r["id"] in split["train"] else "HOLD-OUT"
        row = {"id": r["id"], "split": sp, "pair": r["pair"], "call_type": r["call_type"], "conf": r["confidence"],
               "signal_tf": r["signal_tf"], "entry_tf": r["entry_tf"], "dir": r["direction"]}
        if r["pair"] not in runs:
            row["scored"] = False; row["why"] = "no price file (data limit)"
            results[r["id"]] = row
            continue
        res, ot = runs[r["pair"]], obp[r["pair"]]
        ct = r["call_type"]
        if ct == "trade":
            row.update(score_trade(r, res, ot))
        elif ct == "no_trade":
            row.update(score_no_trade(r, res, ot))
        elif ct == "bias":
            row.update(score_bias(r, res))
        elif ct == "level":
            row.update(score_levels(r, res, DEFAULT.tol_overlap_frac, rng))
            row["loose"] = score_levels(r, res, 5e-4, rng)
        # supplementary level recall for non-level records
        if ct != "level":
            lv = score_levels(r, res, DEFAULT.tol_overlap_frac, rng)
            row["levels_supp"] = lv
        results[r["id"]] = row
    fp = build_fp(use, results, obp, {k: v for k, v in sid.items()})
    summary = summarize(results, fp, sid)
    outdir = os.path.join(HERE, "out")
    os.makedirs(outdir, exist_ok=True)
    json.dump({"params": a.params, "results": results, "fp": fp, "summary": summary}, open(os.path.join(outdir, f"replay_{a.tag}.json"), "w"), indent=1, default=str)
    open(os.path.join(outdir, f"summary_{a.tag}.md"), "w").write(summary_md(summary, fp, a.tag, a.params))
    print(summary_md(summary, fp, a.tag, a.params))
    if a.causality_check:
        causality_check(p)


def summarize(results, fp, sid):
    S = {}
    for g in sid:
        rows = [r for r in results.values() if r["split"] == g]
        s = {"records": len(rows), "unscorable": sum(1 for r in rows if not r.get("scored"))}
        T = [r for r in rows if r["call_type"] == "trade" and r.get("scored")]
        s["trade_dir"] = agg_rate(T, "dir_match_dir")
        TE = [r for r in T if r.get("entry_scored")]
        s["trade_full"] = agg_rate(TE, "match_full")
        NT = [r for r in rows if r["call_type"] == "no_trade" and r.get("scored")]
        s["no_trade_pass_any"] = agg_rate(NT, "pass_any")
        s["no_trade_pass_same"] = agg_rate(NT, "pass_same")
        B = [r for r in rows if r["call_type"] == "bias" and r.get("scored")]
        s["bias_story"] = agg_rate(B, "match_story")
        BT = [r for r in B if r.get("tf_scored")]
        s["bias_tf"] = agg_rate(BT, "match_tf")
        s["bias_story_none"] = agg_rate(B, "story_none")
        L = [r for r in rows if r["call_type"] == "level" and r.get("scored")]
        pr = [x for r in L for x in r["prices"]]
        s["level_price_any"] = (sum(x["hit_any_tf"] for x in pr), len(pr))
        prn = [x for x in pr if x["hit_named_tf"] is not None]
        s["level_price_named"] = (sum(x["hit_named_tf"] for x in prn), len(prn))
        lo = [x for r in L for x in r["loose"]["prices"]]
        s["level_price_loose"] = (sum(x["hit_any_tf"] for x in lo), len(lo))
        ch = [r["chance_rate"] for r in L if r.get("chance_rate") is not None]
        s["level_chance"] = float(np.mean(ch)) if ch else None
        s["level_price_htf"] = (sum(x["hit_htf"] for x in pr), len(pr))
        ch3 = [r["chance_rate_htf"] for r in L if r.get("chance_rate_htf") is not None]
        s["level_chance_htf"] = float(np.mean(ch3)) if ch3 else None
        sup = [r["levels_supp"] for r in rows if "levels_supp" in r and r["levels_supp"].get("scored")]
        sp = [x for r in sup for x in r["prices"]]
        s["supp_level_price_any"] = (sum(x["hit_any_tf"] for x in sp), len(sp))
        ch2 = [r["chance_rate"] for r in sup if r.get("chance_rate") is not None]
        s["supp_level_chance"] = float(np.mean(ch2)) if ch2 else None
        # by confidence
        bc = {}
        for c in "HML":
            tt = [r for r in T if r["conf"] == c]
            bb = [r for r in B if r["conf"] == c]
            nn = [r for r in NT if r["conf"] == c]
            bc[c] = {"trade_dir": agg_rate(tt, "dir_match_dir"), "trade_full": agg_rate([r for r in tt if r.get("entry_scored")], "match_full"),
                     "bias_story": agg_rate(bb, "match_story"), "no_trade_pass": agg_rate(nn, "pass_any")}
        s["by_conf"] = bc
        S[g] = s
    return S


def summary_md(S, fp, tag, params):
    L = [f"## Replay summary `{tag}` params override: `{params}`", ""]
    keys = [("trade_dir", "trade: same-dir signal in window +-1d"), ("trade_full", "trade: + entry within 0.1% (entry-given records)"),
            ("no_trade_pass_any", "no_trade: no signal at all in window"), ("no_trade_pass_same", "no_trade: no same-dir signal"),
            ("bias_story", "bias: engine storyline dir == stated"), ("bias_tf", "bias: signal-TF MRB dir == stated"),
            ("bias_story_none", "bias: engine had NO storyline bias"),
            ("level_price_any", "level: price has engine level (0.01%, any TF)"), ("level_price_named", "level: ... named TF only"), ("level_price_htf", "level: ... M/W/D levels only"),
            ("level_price_loose", "level: ... loose 0.05%"), ("supp_level_price_any", "all other records' level prices (0.01%, any TF)")]
    L.append("| metric | " + " | ".join(S) + " |")
    L.append("|---|" + "---|" * len(S))
    for k, lab in keys:
        L.append(f"| {lab} | " + " | ".join(fmt(S[g][k]) for g in S) + " |")
    L.append("| chance rate level (random price in window range) | " + " | ".join(f"{S[g]['level_chance']:.2f}" if S[g]["level_chance"] is not None else "-" for g in S) + " |")
    L.append("| chance rate level, M/W/D only | " + " | ".join(f"{S[g]['level_chance_htf']:.2f}" if S[g]["level_chance_htf"] is not None else "-" for g in S) + " |")
    L.append("| chance rate supp levels | " + " | ".join(f"{S[g]['supp_level_chance']:.2f}" if S[g]["supp_level_chance"] is not None else "-" for g in S) + " |")
    L.append("| unscorable records (no price file / unknown dir) | " + " | ".join(str(S[g]["unscorable"]) for g in S) + " |")
    L += ["", "By confidence:", ""]
    for g in S:
        for c in "HML":
            b = S[g]["by_conf"][c]
            L.append(f"- {g} conf {c}: trade dir {fmt(b['trade_dir'])}, trade full {fmt(b['trade_full'])}, bias {fmt(b['bias_story'])}, no_trade pass {fmt(b['no_trade_pass'])}")
    L += ["", "False positives (engine orders in sampled trade/no_trade/level windows <=14d, matching no Kevin trade record):", ""]
    for g, f in fp.items():
        L.append(f"- {g}: {f['pair_weeks']} pair-weeks, {f['orders']} orders, {f['fp_orders']} unmatched ({f['fp_orders_per_pair_week']}/pair-week), "
                 f"{f['fp_filled']} unmatched and filled ({f['fp_filled_per_pair_week']}/pair-week)")
    return "\n".join(L) + "\n"


def causality_check(p):
    """Run EURUSD on data truncated at 2025-06-01: orders created before the cut must be identical to the full run."""
    h1 = load_h1(os.path.join(PRICES, "EURUSD_H1.csv.gz"))
    cut = pd.Timestamp("2025-06-01", tz="UTC")
    full = SnapEngine("EURUSD", h1, p).run()
    part = SnapEngine("EURUSD", h1[h1["time"] < cut].reset_index(drop=True), p).run()
    f = full["sig"]; q = part["sig"]
    f = f[f["time"] <= part["snaps"][-1][0] - pd.Timedelta(days=7)].reset_index(drop=True) if len(f) else f
    q = q[q["time"] <= part["snaps"][-1][0] - pd.Timedelta(days=7)].reset_index(drop=True) if len(q) else q
    cols = ["time", "dir", "entry", "stop", "target", "tf_e", "model"]
    same = len(f) == len(q) and (len(f) == 0 or f[cols].equals(q[cols]))
    sn = [(s[0], s[1], s[2]) for s in full["snaps"] if s[0] <= part["snaps"][-1][0]]
    same_snaps = sn[: len(part["snaps"]) - 1] == [(s[0], s[1], s[2]) for s in part["snaps"]][: len(sn)][: len(part["snaps"]) - 1]
    print(f"CAUSALITY: orders identical before cut: {same} (n={len(f)}); snapshots identical: {same_snaps}")


if __name__ == "__main__":
    main()
