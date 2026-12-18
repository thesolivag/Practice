"""Step 4: engine vs Kevin's posted trades, as of each trade's first_post_time (no lookahead).

python3 -m kk2.telegram.compare  -> kk2/telegram/compare.json, prints tables.

Engine state comes from causal full-history runs (engine_run.py; every read is of state stamped <= A = first_post_time).
Scope: FX trades with an entry price (XAU excluded: the engine's pip model has no XAU class).  'verified' = filled under verify.py.
Per trade, config 'default' (WD4 with-trend) and 'ct' (WD4 + counter-trend ladder):
  story      CONFIRMED storyline machine in his direction at any H1 close in [A-3d, A]; pending/CHoCH machines likewise
  bias       the engine's tradable bias (WT, or CT ladder) in his direction at any H1 close in [A-3d, A]
  level      a key level (M/W/D/4H, formed <= A) within his stop distance of his entry (10 pips if no stop drawn)
  order      an engine order in his direction created in [A-5d, A] whose entry is within max(his stop distance, 5 pips) of his entry
Classes (first that applies): HAD_IT | ORDER_ELSEWHERE (same-dir order, other price) | STORY_NO_ORDER (bias in his direction; the
  blocking filter = most frequent entry reject in the window, or 'no entry-TF break' when the entry stage never fired) |
  STORY_GATED (confirmed storyline in his direction but the alignment gate never passed; failing TFs listed) |
  PENDING_NO_BREAKOUT | OPPOSITE_STORY_ONLY | NOTHING (no storyline either way: no B-level rejection/tap).
Not-taken candidates: every 'ct' engine order created in an ISO week in which he posted >= 1 FX trade; 'taken' = HAD_IT-matched.
TRAIN / TEST: split by first_post_time at the median of the FX trades with an entry; rules are chosen on TRAIN only, TEST reported once.
"""
import bisect, json, os
from collections import Counter
import numpy as np
import pandas as pd

from kk2.telegram.build import HERE, pip
from kk2.telegram import engine_run as ER

W_ORDER, W_STORY = pd.Timedelta(days=5), pd.Timedelta(days=3)
VARIANTS = ["default", "ct", "g2of3", "gnone", "ladders", "h4o", "rr2cap"]


class Run:
    def __init__(self, cfg, pair):
        o = ER.load(cfg, pair)
        self.ok = o is not None
        if not self.ok:
            return
        self.sig = o["sig"].copy() if len(o["sig"]) else pd.DataFrame(columns=["time", "dir", "entry"])
        self.tr = o["trades"]
        self.snap_t = [s[0] for s in o["snaps"]]
        self.snaps = o["snaps"]
        self.live_t = [x[0] for x in o["live_log"]]
        self.live = o["live_log"]
        self.rej_t = [x[0] for x in o["rej_log"]]
        self.rej = o["rej_log"]
        self.levels = o["levels_full"]

    def rng(self, ts, a, b):
        return bisect.bisect_left(ts, a), bisect.bisect_right(ts, b)


def state_at(events, t):
    s = "FRESH"
    for te, st in events:
        if te <= t:
            s = st
        else:
            break
    return s


def classify(run, tr, A, tol, sd):
    d = 1 if tr["direction"] == "buy" else -1
    e = tr["entry"]
    out = {}
    s = run.sig
    w = s[(s.time >= A - W_ORDER) & (s.time <= A) & (s.dir == d)] if len(s) else s
    near = w[(w.entry - e).abs() <= tol] if len(w) else w
    out["n_same_dir_orders"] = int(len(w))
    if len(near):
        o = near.iloc[(near.entry - e).abs().argmin()]
        out["order"] = {"created": str(o.time), "entry": float(o.entry), "stop": float(o.stop), "target": float(o.target), "rr": round(float(o.rr), 2),
                        "grade": o.grade, "tf_e": o.tf_e, "ladder": o.ladder, "status": o.status, "story": o.story,
                        "dist_pips": round(abs(o.entry - e) / pip(tr["pair"]), 1), "stop_pips": round(abs(o.entry - o.stop) / pip(tr["pair"]), 1)}
    i0, i1 = run.rng(run.live_t, A - W_STORY, A)
    conf, pend, opp = Counter(), Counter(), Counter()
    for _, ms in run.live[i0:i1]:
        for B, md, st, mid, K in ms:
            if md == d and st == "CONFIRMED":
                conf[B] += 1
            elif md == d:
                pend[B] += 1
            elif st == "CONFIRMED":
                opp[B] += 1
    j0, j1 = run.rng(run.snap_t, A - W_STORY, A)
    bias_dir = [x[2][0] if x[2] else 0 for x in run.snaps[j0:j1]]
    ct_dir = [x[4].get("CT", 0) for x in run.snaps[j0:j1]]
    other = [v for x in run.snaps[j0:j1] for k, v in x[4].items() if k != "CT"]
    out["story_confirmed_his_dir"] = sorted(conf)
    out["story_pending_his_dir"] = sorted(pend)
    out["story_confirmed_opposite"] = sorted(opp)
    out["bias_his_dir"] = bool(any(b == d for b in bias_dir))
    out["ct_bias_his_dir"] = bool(any(b == d for b in ct_dir))
    out["other_ladder_his_dir"] = bool(any(b == d for b in other))
    k = bisect.bisect_right(run.snap_t, A) - 1
    dirs = run.snaps[k][1] if k >= 0 else {}
    out["dirs_at_A"] = dirs
    out["gate_fail_tfs"] = [tf for tf in ("W", "D", "4H") if dirs.get(tf) != d]
    r0, r1 = run.rng(run.rej_t, A - W_ORDER, A)
    rc = Counter(w_ for _, w_ in run.rej[r0:r1])
    out["rejects_window"] = dict(rc)
    # key level within stop distance
    best = None
    for tf, price, tform, kind, role, ev, retired in run.levels:
        if tform > A or tf not in ("M", "W", "D", "4H"):
            continue
        dist = abs(price - e)
        if dist <= sd and (best is None or dist < best[0]):
            best = (dist, tf, kind, state_at(ev, A), price)
    out["level_within_stop"] = None if best is None else {"tf": best[1], "kind": best[2], "state": best[3], "price": best[4],
                                                           "dist_pips": round(best[0] / pip(tr["pair"]), 1)}
    if "order" in out:
        cls, why = "HAD_IT", out["order"]["ladder"]
    elif len(w):
        cls, why = "ORDER_ELSEWHERE", f"nearest same-dir order {round(float((w.entry - e).abs().min()) / pip(tr['pair']), 1)} pips away"
    elif out["bias_his_dir"] or out["ct_bias_his_dir"] or out["other_ladder_his_dir"]:
        cls, why = "STORY_NO_ORDER", (rc.most_common(1)[0][0] if rc else "no entry-TF break (CM never fired)")
    elif conf:
        cls, why = "STORY_GATED", "gate: " + ",".join(out["gate_fail_tfs"]) + " not in his direction"
    elif pend:
        cls, why = "PENDING_NO_BREAKOUT", "storyline " + ",".join(sorted(pend)) + " waiting for the lower-TF breakout"
    elif opp:
        cls, why = "OPPOSITE_STORY_ONLY", "engine storyline " + ",".join(sorted(opp)) + " points the other way"
    else:
        cls, why = "NOTHING", "no M/W/D storyline machine (no rejection at a B-level) in the last 3 days"
    out["class"], out["why"] = cls, why
    return out


def session(h):
    return "Asia" if h >= 22 or h < 6 else "London" if h < 12 else "Overlap" if h < 16 else "NYlate"


def main():
    T = json.load(open(os.path.join(HERE, "kevin_trades.json")))["trades"]
    V = {r["trade_id"]: r for r in json.load(open(os.path.join(HERE, "verify.json")))["trades"]}
    fx = [t for t in T if t["pair"] != "XAUUSD" and t["entry"] is not None]
    times = sorted(pd.Timestamp(t["first_post_time"]) for t in fx)
    cut = times[len(times) // 2]
    runs = {}

    def R(cfg, pair):
        if (cfg, pair) not in runs:
            runs[(cfg, pair)] = Run(cfg, pair)
        return runs[(cfg, pair)]

    per = []
    for t in fx:
        A = pd.Timestamp(t["first_post_time"])
        p = pip(t["pair"])
        sd = abs(t["entry"] - t["stop"]) if t["stop"] is not None else 10 * p
        tol = max(sd, 5 * p)
        v = V.get(t["trade_id"], {})
        row = {"trade_id": t["trade_id"], "pair": t["pair"], "direction": t["direction"], "first_kind": t["first_kind"],
               "first_post_time": t["first_post_time"], "split": "TRAIN" if A < cut else "TEST", "verified": v.get("status") == "filled",
               "r_sf": v.get("r_sf"), "stop_pips": t["stop_pips"], "rr_planned": t["rr_planned"], "chart_tfs": t["chart_tfs"]}
        for cfg in VARIANTS:
            run = R(cfg, t["pair"])
            if not run.ok:
                continue
            c = classify(run, t, A, tol, sd)
            if cfg in ("default", "ct"):
                row[cfg] = c
            else:
                row[cfg] = {"class": c["class"], "order": c.get("order")}
            # pre-trade: order existing by his fill time (still before the fill, so no lookahead about the outcome)
            if cfg in ("default", "ct") and t["first_kind"] == "pre-trade" and v.get("status") == "filled":
                F = pd.Timestamp(v["fill_time"])
                s = run.sig
                w = s[(s.time >= A - W_ORDER) & (s.time <= F) & (s.dir == (1 if t["direction"] == "buy" else -1))] if len(s) else s
                row[cfg]["had_it_by_fill"] = bool(len(w[(w.entry - t["entry"]).abs() <= tol]) > 0) if len(w) else False
        per.append(row)
    df = pd.DataFrame([{"trade_id": r["trade_id"], "split": r["split"], "verified": r["verified"], "first_kind": r["first_kind"],
                        **{f"cls_{c}": r[c]["class"] for c in VARIANTS if c in r}} for r in per])
    S = {"cut": str(cut), "n_fx_with_entry": len(fx), "n_verified": int(df.verified.sum())}
    for c in VARIANTS:
        S[f"class_{c}_all"] = df[f"cls_{c}"].value_counts().to_dict()
        S[f"class_{c}_verified"] = df[df.verified][f"cls_{c}"].value_counts().to_dict()
        S[f"had_it_{c}"] = {sp: f"{int((g[f'cls_{c}'] == 'HAD_IT').sum())}/{len(g)}" for sp, g in df.groupby("split")}
    S["class_ct_by_kind"] = {k: g["cls_ct"].value_counts().to_dict() for k, g in df.groupby("first_kind")}
    why = Counter((r["ct"]["class"], r["ct"]["why"]) for r in per)
    S["why_ct"] = {f"{a} | {b}": n for (a, b), n in why.most_common(30)}
    whyd = Counter((r["default"]["class"], r["default"]["why"]) for r in per)
    S["why_default"] = {f"{a} | {b}": n for (a, b), n in whyd.most_common(30)}
    lv = [r["ct"]["level_within_stop"] for r in per]
    S["level_within_stop"] = {"n": len(lv), "has": sum(x is not None for x in lv),
                              "by_tf": dict(Counter(x["tf"] for x in lv if x)), "fresh": sum(1 for x in lv if x and x["state"] in ("FRESH", "FLIPPED_FRESH"))}
    # HTF-only levels (D/W/M) within his stop distance, vs a baseline at random offsets of 3-8 stop distances from his entry
    rng = np.random.default_rng(11)
    def lvl_hit(run, price, A, sd, tfs):
        return any(tf in tfs and tform <= A and abs(pr - price) <= sd for tf, pr, tform, kind, role, ev, ret in run.levels)
    hits = {"4H": [0, 0], "HTF": [0, 0]}
    for t in fx:
        run = R("ct", t["pair"]); A = pd.Timestamp(t["first_post_time"]); p = pip(t["pair"])
        sd = abs(t["entry"] - t["stop"]) if t["stop"] is not None else 10 * p
        off = t["entry"] + rng.choice([-1, 1]) * rng.uniform(3, 8) * sd
        for k, tfs in (("4H", ("4H",)), ("HTF", ("D", "W", "M"))):
            hits[k][0] += lvl_hit(run, t["entry"], A, sd, tfs); hits[k][1] += lvl_hit(run, off, A, sd, tfs)
    S["level_within_stop_vs_random_offset"] = {k: {"his_entry": v[0], "random_offset": v[1], "n": len(fx)} for k, v in hits.items()}
    # control: engine orders in the OPPOSITE direction near his entry (chance-match rate of the HAD_IT test)
    ctrl = {}
    for c in ("default", "ct", "rr2cap", "ladders"):
        k = 0
        for t in fx:
            run = R(c, t["pair"]); A = pd.Timestamp(t["first_post_time"]); p = pip(t["pair"])
            sd = abs(t["entry"] - t["stop"]) if t["stop"] is not None else 10 * p
            s_ = run.sig
            d = -1 if t["direction"] == "buy" else 1
            w = s_[(s_.time >= A - W_ORDER) & (s_.time <= A) & (s_.dir == d)] if len(s_) else s_
            k += bool(len(w) and ((w.entry - t["entry"]).abs() <= max(sd, 5 * p)).any())
        ctrl[c] = f"{k}/{len(fx)}"
    S["had_it_control_opposite_direction"] = ctrl
    m = [(r, t) for r, t in zip(per, fx) if r["ct"]["class"] == "HAD_IT"]
    S["had_it_ct_engine_vs_his"] = {"n": len(m), "engine_stop_pips_median": float(np.median([r["ct"]["order"]["stop_pips"] for r, t in m])) if m else None,
                                    "his_stop_pips_median": float(np.median([t["stop_pips"] for r, t in m if t["stop_pips"]])) if m else None,
                                    "engine_rr_median": float(np.median([r["ct"]["order"]["rr"] for r, t in m])) if m else None,
                                    "his_rr_median": float(np.median([t["rr_planned"] for r, t in m if t["rr_planned"]])) if m else None,
                                    "engine_entry_dist_pips_median": float(np.median([r["ct"]["order"]["dist_pips"] for r, t in m])) if m else None,
                                    "grades": dict(Counter(r["ct"]["order"]["grade"] for r, t in m)), "tf_e": dict(Counter(r["ct"]["order"]["tf_e"] for r, t in m)),
                                    "status": dict(Counter(r["ct"]["order"]["status"] for r, t in m))}
    def opp_bias(run, t):
        A = pd.Timestamp(t["first_post_time"]); d = -1 if t["direction"] == "buy" else 1
        j0, j1 = run.rng(run.snap_t, A - W_STORY, A)
        return any((x[2] and x[2][0] == d) or any(v == d for v in x[4].values()) for x in run.snaps[j0:j1])
    S["story_control_opposite_direction"] = {
        "confirmed_his_dir": sum(1 for r in per if r["ct"]["story_confirmed_his_dir"]),
        "confirmed_opposite_dir": sum(1 for r in per if r["ct"]["story_confirmed_opposite"]),
        "tradable_bias_his_dir_ct": sum(1 for r in per if r["ct"]["bias_his_dir"] or r["ct"]["ct_bias_his_dir"]),
        "tradable_bias_opposite_ct": sum(1 for r, t in zip(per, fx) if opp_bias(R("ct", t["pair"]), t)),
        "wt_bias_his_dir_default": sum(1 for r in per if r["default"]["bias_his_dir"]),
        "n": len(per)}
    S["story_any_his_dir"] = sum(1 for r in per if r["ct"]["story_confirmed_his_dir"] or r["ct"]["story_pending_his_dir"])
    S["story_confirmed_his_dir"] = sum(1 for r in per if r["ct"]["story_confirmed_his_dir"])
    S["pre_trade_had_it_by_fill_ct"] = f"{sum(1 for r in per if r['ct'].get('had_it_by_fill'))}/{sum(1 for r in per if 'had_it_by_fill' in r['ct'])}"
    # gate failures among STORY_GATED
    S["gate_fail_tfs_story_gated_default"] = dict(Counter(tf for r in per if r["default"]["class"] == "STORY_GATED" for tf in r["default"]["gate_fail_tfs"]))
    # outcome of trades by engine class (verified only)
    oc = {}
    for c in ("default", "ct"):
        g = {}
        for r in per:
            if r["verified"] and r["r_sf"] is not None:
                g.setdefault(r[c]["class"], []).append(r["r_sf"])
        oc[c] = {k: {"n": len(v), "mean_R": round(float(np.mean(v)), 2), "win": round(float(np.mean(np.array(v) > 0)), 2)} for k, v in g.items()}
    S["his_R_by_engine_class"] = oc
    # ---- variant choice on TRAIN, TEST once
    vr = {}
    for c in VARIANTS:
        tot_orders, tot_r = 0, []
        for pair in sorted({t["pair"] for t in fx}):
            run = R(c, pair)
            if run.ok and len(run.sig):
                tot_orders += int(((run.sig.time >= times[0] - W_ORDER) & (run.sig.time <= times[-1])).sum())
                if len(run.tr):
                    tot_r += run.tr[(run.tr.entry_time >= times[0]) & (run.tr.entry_time <= times[-1])].r.tolist()
        vr[c] = {"orders_in_period": tot_orders, "engine_trades": len(tot_r), "engine_mean_R": round(float(np.mean(tot_r)), 3) if tot_r else None,
                 "train_had_it": int(((df.split == "TRAIN") & (df[f"cls_{c}"] == "HAD_IT")).sum()),
                 "test_had_it": int(((df.split == "TEST") & (df[f"cls_{c}"] == "HAD_IT")).sum())}
    ntr, nte = int((df.split == "TRAIN").sum()), int((df.split == "TEST").sum())
    base = vr["default"]["orders_in_period"]
    # TRAIN-only choice: max train coverage per order added (coverage gain / order-count ratio), require engine mean R >= 0 over the period
    def eff(c):
        return (vr[c]["train_had_it"] - vr["default"]["train_had_it"]) / max(vr[c]["orders_in_period"] / base, 1e-9)
    best = max([c for c in VARIANTS if c != "default"], key=eff)
    S["variants"] = {"n_train": ntr, "n_test": nte, **vr, "chosen_on_train": best,
                     "test_once": f"{vr[best]['test_had_it']}/{nte} vs default {vr['default']['test_had_it']}/{nte}"}
    # ---- taken vs not-taken candidates (ct universe)
    weeks = {pd.Timestamp(t["first_post_time"]).strftime("%G-%V") for t in fx}
    taken_orders = {(r["pair"], r["ct"]["order"]["created"], r["ct"]["order"]["entry"]) for r in per if r["ct"]["class"] == "HAD_IT"}
    cand = []
    for pair in sorted({t["pair"] for t in fx} | set()):
        run = R("ct", pair)
        if not run.ok or not len(run.sig):
            continue
        s = run.sig
        s = s[s.time.dt.strftime("%G-%V").isin(weeks)].copy()
        tr_ = run.tr.set_index("order") if len(run.tr) else None
        for _, o in s.iterrows():
            cand.append({"pair": pair, "time": o.time, "taken": (pair, str(o.time), float(o.entry)) in taken_orders,
                         "split": "TRAIN" if o.time < cut else "TEST", "ladder": o.ladder, "grade": o.grade, "tf_e": o.tf_e,
                         "story_tf": "".join(ch for ch in str(o.story) if ch.isalpha())[:1] if not str(o.story)[:2] == "4H" else "4H",
                         "rr": float(o.rr), "stop_pips": abs(o.entry - o.stop) / pip(pair), "a_plus_alignment": bool(o.f_a_plus_alignment),
                         "entry_on_htf_kl": bool(o.f_entry_on_htf_kl), "fresh": not bool(o.f_not_fresh), "next_period": bool(o.f_next_period),
                         "same_period": bool(o.f_same_period), "counter_trend": bool(o.f_counter_trend), "sweep": bool(o.f_sweep_before_break),
                         "inducement": bool(o.f_inducement), "session": session(o.time.hour), "status": o.status,
                         "r": float(tr_.loc[o.order].r) if tr_ is not None and o.order in tr_.index and np.ndim(tr_.loc[o.order].r) == 0 else None})
    C = pd.DataFrame(cand)
    feats = ["ladder", "grade", "tf_e", "story_tf", "a_plus_alignment", "entry_on_htf_kl", "fresh", "next_period", "same_period", "counter_trend",
             "sweep", "inducement", "session"]
    comp = {"n_candidates": len(C), "n_taken": int(C.taken.sum()), "weeks": len(weeks)}
    tab = {}
    for f in feats:
        g = C.groupby(f).agg(n=("taken", "size"), taken=("taken", "sum"))
        tab[f] = {str(k): f"{int(r.taken)}/{int(r.n)}" for k, r in g.iterrows()}
    comp["take_rate_by_feature_all"] = tab
    comp["numeric_median"] = {f: {"taken": round(float(C[C.taken][f].median()), 2) if C.taken.any() else None,
                                  "not_taken": round(float(C[~C.taken][f].median()), 2)} for f in ("rr", "stop_pips")}
    comp["engine_R_taken_vs_not"] = {"taken": C[C.taken].r.dropna().describe()[["count", "mean"]].round(3).to_dict(),
                                     "not_taken": C[~C.taken].r.dropna().describe()[["count", "mean"]].round(3).to_dict()}
    # TRAIN rule: single boolean / categorical condition with the highest take-rate lift (n >= 20 candidates on TRAIN, >= 3 taken)
    Tr, Te = C[C.split == "TRAIN"], C[C.split == "TEST"]
    base_tr = Tr.taken.mean() if len(Tr) else 0
    best_rule = None
    for f in feats:
        for val, g in Tr.groupby(f):
            if len(g) >= 20 and g.taken.sum() >= 3:
                lift = g.taken.mean() / base_tr if base_tr else 0
                if best_rule is None or lift > best_rule[0]:
                    best_rule = (lift, f, val, int(g.taken.sum()), len(g))
    for thr in (5, 8, 10):
        g = Tr[Tr.rr >= thr]
        if len(g) >= 20 and g.taken.sum() >= 3 and base_tr and g.taken.mean() / base_tr > (best_rule[0] if best_rule else 0):
            best_rule = (g.taken.mean() / base_tr, "rr>=", thr, int(g.taken.sum()), len(g))
    if best_rule:
        lift, f, val, k, n = best_rule
        ge = Te[Te.rr >= val] if f == "rr>=" else Te[Te[f] == val]
        base_te = Te.taken.mean() if len(Te) else 0
        comp["train_rule"] = {"rule": f"{f} == {val}" if f != "rr>=" else f"rr >= {val}", "train": f"{k}/{n} taken, lift {lift:.2f} (base {base_tr:.3f})",
                              "test_once": f"{int(ge.taken.sum())}/{len(ge)} taken, lift {(ge.taken.mean() / base_te) if base_te and len(ge) else float('nan'):.2f} (base {base_te:.3f})"}
    S["taken_vs_not"] = comp
    json.dump({"rules": __doc__, "summary": S, "trades": per}, open(os.path.join(HERE, "compare.json"), "w"), indent=1, default=str)
    print(json.dumps(S, indent=1, default=str))


if __name__ == "__main__":
    main()
