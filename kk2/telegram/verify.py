"""Step 2: re-verify every FX / XAU trade in kevin_trades.json with ONE uniform H1 rule.

python3 -m kk2.telegram.verify  -> kk2/telegram/verify.json (per trade + summaries), prints the summary tables.

Fill rule
  pre-trade (first post = pre_trade_setup): a limit at `entry`, live from the first H1 bar that STARTS at/after first_post_time,
     filled on the first bar whose range touches entry (low <= entry <= high, or gaps through it); if the target is touched first the
     idea is 'target_before_fill' (not counted, like the engine's cancel rule); no touch within 14 days = 'no_fill'.
  live / recap: the first H1 bar inside the chart window [chart_window_start (or first_post_time - 3 days if unparsed),
     first_post_time] whose range touches entry.  Sensitivity: the LAST touch before the post (closer to when he says he was in).
Exit rule: after the fill, stop vs target first on H1 bars, up to 30 days ('open' marks to the last close).  A bar touching both,
  or the fill bar touching the target (or touching the stop when price reached the entry from the stop side), is AMBIGUOUS: reported stop-first (primary, pessimistic) and target-first (optimistic).
R: win = (target-entry)/(entry-stop) (planned RR), loss = -1.  No costs.
Broker / data: his charts are FOREX.com / MT5 / TradingView feeds; ours is one H1 feed (XAU: cTrader).  A stop that our data breaches
  by <= 2 pips (XAU <= $1) or a target missed by <= 2 pips are flagged 'marginal' because a 1-3 pip feed difference can flip them.
MFE: max favourable excursion in R from fill to exit (for losers: before the stop bar, plus the stop bar's own favourable side is NOT
  counted because order inside the bar is unknown).
Trades with entry + target but no stop drawn are evaluated separately with ASSUMED stops of 10 pips (FX) / $5 (XAU) (labelled).
"""
import json, os
import numpy as np
import pandas as pd

from kk2.telegram.build import load_px, pip, HERE

MAX_WAIT_D, MAX_HOLD_D, LIVE_LOOKBACK_D = 14, 30, 3


def marg(pair):
    return 1.0 if pair == "XAUUSD" else 2 * pip(pair)


def find_fill(d, t, kind, ws, entry, target, long):
    tm = d.time.values
    if kind == "pre-trade":
        i0 = int(np.searchsorted(tm, np.datetime64(t.tz_convert(None)), side="left"))
        i1 = int(np.searchsorted(tm, np.datetime64((t + pd.Timedelta(days=MAX_WAIT_D)).tz_convert(None)), side="left"))
        for i in range(i0, min(i1, len(d))):
            h, l = d.high.values[i], d.low.values[i]
            if l <= entry <= h or (long and h < entry) or (not long and l > entry):
                return i, "fill"
            if (long and h >= target) or (not long and l <= target):
                return i, "target_before_fill"
        return None, "no_fill" if i1 < len(d) else "no_fill_data_end"
    a = pd.Timestamp(ws) if ws else t - pd.Timedelta(days=LIVE_LOOKBACK_D)
    a = max(a, t - pd.Timedelta(days=21))
    i0 = int(np.searchsorted(tm, np.datetime64(a.tz_convert(None)), side="left"))
    i1 = int(np.searchsorted(tm, np.datetime64(t.tz_convert(None)), side="right"))      # bars starting <= post time
    idx = [i for i in range(i0, i1) if d.low.values[i] <= entry <= d.high.values[i]]
    if not idx:
        return None, "no_touch_in_window"
    return idx, "fill"


def walk(d, i, entry, stop, target, long, pair, gap=False):
    risk = abs(entry - stop)
    o, h, l, c = d.open.values, d.high.values, d.low.values, d.close.values
    tend = d.time.values[i] + np.timedelta64(MAX_HOLD_D, "D")
    mfe = mae = 0.0
    res = None
    for k in range(i, len(d)):
        if d.time.values[k] > tend:
            res = ("open", k - 1); break
        hs = l[k] <= stop if long else h[k] >= stop
        ht = h[k] >= target if long else l[k] <= target
        if k == i and (hs or ht):
            # fill bar.  Price opened on the limit's side (buy: open >= entry): the fill is the first crossing of entry, so a stop
            # touch in this bar is certainly AFTER the fill (continuous path) -> loss; a target touch may precede the fill -> ambiguous.
            # Pre-trade limit opened through the entry (gap): filled at the open, so either touch is after the fill.
            # Live/recap touch from the other side: order unknown -> ambiguous.
            came_from_side = (o[k] >= entry) if long else (o[k] <= entry)
            gap_fill = gap and not came_from_side
            if hs and ht:
                res = ("ambiguous_fillbar", k, hs, ht)
            elif hs and (came_from_side or gap_fill):
                res = ("stop", k)
            elif ht and gap_fill:
                res = ("target", k)
            else:
                res = ("ambiguous_fillbar", k, hs, ht)
            break
        elif hs and ht:
            res = ("ambiguous", k, hs, ht); break
        elif hs:
            res = ("stop", k); break
        elif ht:
            res = ("target", k); break
        fav = (h[k] - entry) if long else (entry - l[k])
        adv = (entry - l[k]) if long else (h[k] - entry)
        mfe, mae = max(mfe, fav / risk), max(mae, adv / risk)
    if res is None:
        res = ("open", len(d) - 1)
    rr = abs(target - entry) / risk
    kind, k = res[0], res[1]
    out = {"exit": kind, "exit_time": str(d.time.iloc[k]), "rr": rr, "mfe_R": round(mfe, 3), "mae_R": round(mae, 3),
           "bars_held": int(k - i)}
    if kind == "stop":
        out["r_sf"] = out["r_tf"] = -1.0
        out["breach_pips"] = round(((stop - l[k]) if long else (h[k] - stop)) / pip(pair), 1)
        out["marginal"] = ((stop - l[k]) if long else (h[k] - stop)) <= marg(pair)
        out["mfe_near_target"] = mfe >= rr - marg(pair) / risk
    elif kind == "target":
        out["r_sf"] = out["r_tf"] = rr
        out["marginal"] = ((h[k] - target) if long else (target - l[k])) <= marg(pair)
    elif kind.startswith("ambiguous"):
        hs, ht = res[2], res[3]
        out["r_sf"] = -1.0 if hs else rr
        out["r_tf"] = rr if ht else -1.0
        out["marginal"] = False
    else:
        px = c[k]
        out["r_sf"] = out["r_tf"] = ((px - entry) if long else (entry - px)) / risk
        out["marginal"] = False
    return out


def verify_trade(tr, stop_override=None, live_rule="first"):
    pair = tr["pair"]
    entry, stop, target = tr["entry"], stop_override if stop_override is not None else tr["stop"], tr["target"]
    if entry is None or target is None or stop is None:
        return {"status": "incomplete_levels"}
    d = load_px(pair)
    t = pd.Timestamp(tr["first_post_time"])
    if t > d.time.iloc[-1] - pd.Timedelta(days=1):
        return {"status": "no_price_data"}
    long = tr["direction"] == "buy"
    kind = "pre-trade" if tr["first_kind"] == "pre-trade" else "live"
    i, st = find_fill(d, t, kind, tr.get("chart_window_start"), entry, target, long)
    if i is None or st != "fill":
        return {"status": st}
    if isinstance(i, list):
        i = i[0] if live_rule == "first" else i[-1]
    out = {"status": "filled", "fill_time": str(d.time.iloc[i])}
    out.update(walk(d, i, entry, stop, target, long, pair, gap=(kind == "pre-trade")))
    return out


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (round(c - h, 3), round(c + h, 3))


def boot_ci(x, n=4000, seed=7):
    x = np.asarray(x, float)
    if len(x) < 2:
        return (None, None)
    rng = np.random.default_rng(seed)
    m = rng.choice(x, (n, len(x))).mean(1)
    return (round(float(np.percentile(m, 2.5)), 3), round(float(np.percentile(m, 97.5)), 3))


def summarize(rows, key="r_sf"):
    rs = [r for r in rows if r.get("status") == "filled"]
    closed = [r for r in rs if r["exit"] != "open"]
    x = [r[key] for r in rs]
    wins = sum(1 for r in closed if r[key] > 0)
    amb = sum(1 for r in rs if r["exit"].startswith("ambiguous"))
    res = [r for r in rs if r["exit"] in ("stop", "target")]
    xr = [r[key] for r in res]
    return {"n_filled": len(rs), "n_closed": len(closed), "n_ambiguous": amb,
            "win_rate": round(wins / len(closed), 3) if closed else None, "win_ci95": wilson(wins, len(closed)),
            "mean_R": round(float(np.mean(x)), 3) if x else None, "mean_R_ci95": boot_ci(x),
            "median_R": round(float(np.median(x)), 3) if x else None, "total_R": round(float(np.sum(x)), 2),
            "resolved_only": {"n": len(res), "win_rate": round(sum(1 for r in res if r[key] > 0) / len(res), 3) if res else None,
                              "mean_R": round(float(np.mean(xr)), 3) if xr else None, "mean_R_ci95": boot_ci(xr)},
            "n_marginal": sum(1 for r in rs if r.get("marginal")),
            "mean_rr_planned": round(float(np.mean([r["rr"] for r in rs])), 2) if rs else None}


def main():
    D = json.load(open(os.path.join(HERE, "kevin_trades.json")))
    trades = D["trades"]
    per = []
    for tr in trades:
        v = verify_trade(tr)
        v_last = verify_trade(tr, live_rule="last") if tr["first_kind"] != "pre-trade" else None
        row = {"trade_id": tr["trade_id"], "pair": tr["pair"], "direction": tr["direction"], "first_kind": tr["first_kind"],
               "first_post_time": tr["first_post_time"], "not_taken": tr["not_taken"], "approx": tr["approx"], "confidence": tr["confidence"],
               "suspect": bool(set(tr["flags"]) & {"suspect_tiny_stop", "bad_stop", "dir_from_geometry"}) or bool(tr["conflicts"]), **v}
        if v_last and v_last.get("status") == "filled":
            row["last_touch"] = {k: v_last[k] for k in ("fill_time", "exit", "r_sf", "r_tf")}
        if tr["stop"] is None and tr["entry"] is not None and tr["target"] is not None:
            assumed = (5.0 if tr["pair"] == "XAUUSD" else 10 * pip(tr["pair"]))
            so = tr["entry"] - assumed if tr["direction"] == "buy" else tr["entry"] + assumed
            va = verify_trade(tr, stop_override=so)
            row["assumed_stop"] = {k: va.get(k) for k in ("status", "fill_time", "exit", "r_sf", "r_tf", "rr", "mfe_R")}
        per.append(row)
    S = {}
    groups = {"all": lambda r: True, "pre-trade": lambda r: r["first_kind"] == "pre-trade", "live": lambda r: r["first_kind"] == "live",
              "recap": lambda r: r["first_kind"] == "recap"}
    for g, f in groups.items():
        rows = [r for r in per if f(r)]
        S[g] = {"n_trades": len(rows), "status": pd.Series([r.get("status") for r in rows]).value_counts().to_dict(),
                "stop_first": summarize(rows, "r_sf"), "target_first": summarize(rows, "r_tf"),
                "clean": summarize([r for r in rows if not r["suspect"] and not r["not_taken"]], "r_sf"),
                "taken_only": summarize([r for r in rows if not r["not_taken"]], "r_sf"),
                "fx_only": summarize([r for r in rows if r["pair"] != "XAUUSD"], "r_sf"),
                "exit_counts": pd.Series([r.get("exit") for r in rows if r.get("status") == "filled"]).value_counts().to_dict()}
        lt = [dict(status="filled", **r["last_touch"], rr=r.get("rr", 0)) for r in rows if "last_touch" in r]
        if lt:
            S[g]["live_last_touch_rule"] = summarize(lt, "r_sf")
        asm = [dict(r["assumed_stop"]) for r in rows if "assumed_stop" in r]
        if asm:
            S[g]["assumed_stop_10pip"] = {"n": len(asm), **summarize(asm, "r_sf")}
    f = [r for r in per if r.get("status") == "filled"]
    S["marginal"] = {"stops_breached_le_2pips": sum(1 for r in f if r["exit"] == "stop" and r["marginal"]),
                     "targets_by_le_2pips": sum(1 for r in f if r["exit"] == "target" and r["marginal"]),
                     "losers_mfe_within_2pips_of_target": sum(1 for r in f if r["exit"] == "stop" and r.get("mfe_near_target"))}
    out = {"rules": __doc__, "summary": S, "trades": per}
    json.dump(out, open(os.path.join(HERE, "verify.json"), "w"), indent=1, default=str)
    for g in groups:
        s = S[g]
        print(g, s["n_trades"], s["status"], "\n  SF", s["stop_first"], "\n  TF", {k: s["target_first"][k] for k in ("win_rate", "mean_R", "mean_R_ci95")},
              "\n  clean", {k: s["clean"][k] for k in ("n_filled", "win_rate", "mean_R", "mean_R_ci95")}, "\n  exits", s["exit_counts"],
              "\n  last", s.get("live_last_touch_rule", {}).get("mean_R"), "\n  assumed", s.get("assumed_stop_10pip"))
    print(S["marginal"])


if __name__ == "__main__":
    main()
