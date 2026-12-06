"""Step 3: describe Kevin's actual method from the posted trades (kevin_trades.json + verify.json).

python3 -m kk2.telegram.method  -> kk2/telegram/method.json, prints tables.

* TF: chart TFs per trade; signal TF = highest TF named in chart TFs or htf_story; entry TF = lowest chart TF.
* Stops in pips by pair class (XAU in $); planned RR.
* Direction vs HTF trend: (a) engine MRB direction per TF (DEFAULT run, state at first_post_time, FX only);
  (b) model-free: sign of D close change over the last 20 D closes and of the W close change over 10 weeks (FX + XAU).
* Level types: keyword classes over drawn_levels types + htf_story + his_words + notes.
* Timing: UTC hour / weekday of first post and of the verified fill; session buckets.
* 'TP1 then reversal': MFE (in R) reached before the stop on verified losers.
"""
import bisect, json, os, re
from collections import Counter
import numpy as np
import pandas as pd

from kk2.telegram.build import HERE, load_px, pip
from kk2.telegram import engine_run as ER

USD_MAJ = {"EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF"}
TF_RANK = ["1m", "2m", "3m", "5m", "10m", "15m", "30m", "45m", "1H", "2H", "3H", "4H", "1D", "1W", "1M"]
LEVEL_KW = {
    "sweep/liquidity": r"sweep|liquidity|grab|stop hunt|\bsl hunt",
    "BOS/breakout": r"\bbos\b|break ?out|\bbo\b|break of structure|broke|\bbms\b|choch",
    "key level (KL)": r"key level|\bkl\b|level",
    "prior swing high/low": r"prior (high|low)|swing (high|low)|\bsh\b|\bsl\b(?! hunt)|previous (high|low)|\bhigh\b|\blow\b",
    "range top/bottom": r"range",
    "retest/pullback": r"retest|pull ?back|re-?entry",
    "inducement (IDM)": r"\bidm\b|inducement",
    "engulfing": r"engulf",
    "daily/HTF level or POI": r"daily|\bd1\b|weekly|monthly|\bpoi\b|h4 key|4h level|h4 level|htf",
    "FVG/imbalance": r"fvg|imbalance|fair value",
    "session high/low": r"session|asia|london|new york|\bny\b",
    "trendline": r"trend ?line",
    "open-close (OC)": r"open.?close|\boc\b",
}


def pair_class(p):
    return "XAU" if p == "XAUUSD" else "JPY" if "JPY" in p else "USD-major" if p in USD_MAJ else "cross"


def tf_rank(t):
    return TF_RANK.index(t) if t in TF_RANK else None


def tfs_in_text(s):
    s = (s or "").lower()
    out = []
    for w, tf in (("monthly", "1M"), ("weekly", "1W"), ("daily", "1D"), (r"\bd1\b", "1D"), (r"\b(h4|4h)\b", "4H"), (r"\b(h1|1h)\b", "1H"),
                  (r"\b(2h|h2)\b", "2H"), (r"\b(m15|15m)\b", "15m"), (r"\b(m30|30m)\b", "30m")):
        if re.search(w, s):
            out.append(tf)
    return out


class Dirs:
    """engine MRB directions as of time t (no lookahead: last snapshot at or before t)."""
    def __init__(self):
        self.c = {}

    def at(self, pair, t, cfg="default"):
        if pair == "XAUUSD":
            return None
        if (cfg, pair) not in self.c:
            o = ER.load(cfg, pair)
            self.c[(cfg, pair)] = None if o is None else ([s[0] for s in o["dirs_log"]], [s[1] for s in o["dirs_log"]])
        x = self.c[(cfg, pair)]
        if x is None:
            return None
        k = bisect.bisect_right(x[0], t) - 1
        return x[1][k] if k >= 0 else None


def simple_trend(pair, t):
    d = load_px(pair)
    w = d[d.time <= t]
    if len(w) < 24 * 70:
        return None, None
    c = w.set_index("time").close
    dc = c.resample("1D").last().dropna()
    wc = c.resample("1W").last().dropna()
    d20 = np.sign(dc.iloc[-1] - dc.iloc[-21]) if len(dc) > 21 else None
    w10 = np.sign(wc.iloc[-1] - wc.iloc[-11]) if len(wc) > 11 else None
    return d20, w10


def session(h):
    return "Asia (22-06)" if h >= 22 or h < 6 else "London (06-12)" if h < 12 else "LDN/NY overlap (12-16)" if h < 16 else "NY late (16-22)"


def pct(c, n):
    return {k: f"{v} ({100 * v / n:.0f}%)" for k, v in c.most_common()} if n else {}


def main():
    T = json.load(open(os.path.join(HERE, "kevin_trades.json")))["trades"]
    V = {r["trade_id"]: r for r in json.load(open(os.path.join(HERE, "verify.json")))["trades"]}
    D = Dirs()
    out = {}
    # ---- TF
    ent, sig, raw = Counter(), Counter(), Counter()
    for t in T:
        tfs = [x for x in t["chart_tfs"] if tf_rank(x) is not None]
        for x in tfs:
            raw[x] += 1
        story = " ".join(t["htf_story_all"] or [])
        allt = [x for x in tfs + tfs_in_text(story) if tf_rank(x) is not None]
        if tfs:
            ent[min(tfs, key=tf_rank)] += 1
        if allt:
            sig[max(allt, key=tf_rank)] += 1
    out["tf"] = {"chart_tf_mentions": dict(raw.most_common()), "entry_tf_lowest_chart": pct(ent, sum(ent.values())),
                 "signal_tf_highest_named": pct(sig, sum(sig.values()))}
    # ---- stops / RR
    st = {}
    for t in T:
        if t["stop_pips"] is None:
            continue
        v = t["stop_pips"] / 10 if t["pair"] == "XAUUSD" else t["stop_pips"]       # XAU in $ (pip = 0.1)
        st.setdefault(pair_class(t["pair"]), []).append(v)
    out["stop"] = {k: {"n": len(v), "median": float(np.median(v)), "p25": float(np.percentile(v, 25)), "p75": float(np.percentile(v, 75)),
                       "max": float(np.max(v)), "unit": "$" if k == "XAU" else "pips"} for k, v in st.items()}
    allfx = [t["stop_pips"] for t in T if t["stop_pips"] is not None and t["pair"] != "XAUUSD"]
    out["stop"]["FX_all"] = {"n": len(allfx), "median": float(np.median(allfx)), "share_le_10": round(np.mean(np.array(allfx) <= 10), 3),
                             "share_le_15": round(np.mean(np.array(allfx) <= 15), 3), "share_gt_20": round(np.mean(np.array(allfx) > 20), 3)}
    rr = [t["rr_planned"] for t in T if t["rr_planned"] is not None]
    out["rr_planned"] = {"n": len(rr), "median": float(np.median(rr)), "p25": float(np.percentile(rr, 25)), "p75": float(np.percentile(rr, 75)),
                         "share_lt_3.5": round(float(np.mean(np.array(rr) < 3.5)), 3), "share_ge_5": round(float(np.mean(np.array(rr) >= 5)), 3),
                         "share_ge_10": round(float(np.mean(np.array(rr) >= 10)), 3)}
    # ---- direction vs trend
    rows = []
    for t in T:
        tt = pd.Timestamp(t["first_post_time"])
        d = 1 if t["direction"] == "buy" else -1
        dirs = D.at(t["pair"], tt)
        d20, w10 = simple_trend(t["pair"], tt)
        rows.append({"trade_id": t["trade_id"], "pair": t["pair"], "dir": d, "first_kind": t["first_kind"],
                     **({f"eng_{k}": int(v == d) - int(v == -d) for k, v in dirs.items()} if dirs else {}),
                     "d20": None if d20 is None else int(d20 == d) - int(d20 == -d), "w10": None if w10 is None else int(w10 == d) - int(w10 == -d)})
    df = pd.DataFrame(rows)
    tr = {}
    for c in ("eng_M", "eng_W", "eng_D", "eng_4H", "d20", "w10"):
        s = df[c].dropna()
        tr[c] = {"n": int(len(s)), "with": int((s == 1).sum()), "against": int((s == -1).sum()), "flat": int((s == 0).sum()),
                 "with_share": round(float((s == 1).mean()), 3) if len(s) else None}
    e = df.dropna(subset=["eng_W", "eng_D", "eng_4H"])
    tr["engine_WD4_all_with"] = {"n": int(len(e)), "k": int(((e.eng_W == 1) & (e.eng_D == 1) & (e.eng_4H == 1)).sum())}
    tr["engine_W_and_D_with"] = {"n": int(len(e)), "k": int(((e.eng_W == 1) & (e.eng_D == 1)).sum())}
    tr["engine_D_against_4H_with"] = {"n": int(len(e)), "k": int(((e.eng_D == -1) & (e.eng_4H == 1)).sum())}
    out["direction_vs_trend"] = tr
    out["direction_counts"] = Counter(t["direction"] for t in T)
    # ---- level / concept vocabulary
    kw = Counter()
    for t in T:
        txt = " ".join([json.dumps(t["drawn_levels"] or []), " ".join(t["htf_story_all"] or []), " ".join(t["his_words"] or []), t["notes"] or ""]).lower()
        for k, rx in LEVEL_KW.items():
            if re.search(rx, txt):
                kw[k] += 1
    out["concepts_trades_mentioning"] = pct(kw, len(T))
    # ---- timing
    ph, pd_, fh, fd = Counter(), Counter(), Counter(), Counter()
    for t in T:
        tt = pd.Timestamp(t["first_post_time"])
        ph[session(tt.hour)] += 1; pd_[tt.day_name()[:3]] += 1
        v = V.get(t["trade_id"], {})
        if v.get("status") == "filled":
            ft = pd.Timestamp(v["fill_time"])
            fh[session(ft.hour)] += 1; fd[ft.day_name()[:3]] += 1
    out["timing"] = {"first_post_session_utc": pct(ph, sum(ph.values())), "first_post_weekday": pct(pd_, sum(pd_.values())),
                     "fill_session_utc (verified fills, first-touch rule)": pct(fh, sum(fh.values())), "fill_weekday": pct(fd, sum(fd.values()))}
    # ---- TP1 then reversal
    los = [v for v in V.values() if v.get("status") == "filled" and v["exit"] == "stop"]
    allf = [v for v in V.values() if v.get("status") == "filled" and v["exit"] in ("stop", "target")]
    m = np.array([v["mfe_R"] for v in los])
    out["tp1_then_reversal"] = {"n_stopped": len(los), **{f"mfe_ge_{k}R": f"{int((m >= k).sum())} ({100 * np.mean(m >= k):.0f}%)" for k in (1, 2, 3, 5)},
                                "pre_trade_only": {f"mfe_ge_{k}R": int(sum(1 for v in los if v["first_kind"] == "pre-trade" and v["mfe_R"] >= k)) for k in (1, 2, 3)},
                                "pre_trade_stopped": sum(1 for v in los if v["first_kind"] == "pre-trade")}
    # exit-at-xR counterfactual (resolved stop/target trades only): if a trade reaches xR (MFE before stop, or a winner with rr >= x) bank x
    cf = {}
    for x in (1, 2, 3, 5):
        r = [x if (v["exit"] == "target" and v["rr"] >= x) or (v["exit"] == "stop" and v["mfe_R"] >= x) else (v["r_sf"] if v["exit"] == "target" else -1.0)
             for v in allf]
        cf[f"fixed_{x}R"] = {"n": len(r), "mean_R": round(float(np.mean(r)), 3)}
    pre = [v for v in allf if v["first_kind"] == "pre-trade"]
    for x in (1, 2, 3, 5):
        r = [x if (v["exit"] == "target" and v["rr"] >= x) or (v["exit"] == "stop" and v["mfe_R"] >= x) else (v["r_sf"] if v["exit"] == "target" else -1.0)
             for v in pre]
        cf[f"pre_fixed_{x}R"] = {"n": len(r), "mean_R": round(float(np.mean(r)), 3)}
    cf["as_planned_all"] = round(float(np.mean([v["r_sf"] for v in allf])), 3)
    cf["as_planned_pre"] = round(float(np.mean([v["r_sf"] for v in pre])), 3)
    out["exit_counterfactual_resolved_only"] = cf
    out["per_trade_trend"] = rows
    json.dump(out, open(os.path.join(HERE, "method.json"), "w"), indent=1, default=str)
    for k, v in out.items():
        if k != "per_trade_trend":
            print(k, json.dumps(v, default=str))


if __name__ == "__main__":
    main()
