"""Step 2b: re-verify every FX / XAU trade in kevin_trades.json at M1 (exact minute data), same rules as verify.py.

python3 -m kk2.telegram.verify_m1 [BARS_DIR]  -> kk2/telegram/verify_m1.json, prints the summary tables.

Data
  BARS_DIR (default $KK2_BARS or <scratchpad>/bars): <PAIR>_M1.csv.gz = M1 windows [day(post) - 3d, day(post) + 11d) around each
  trade's first post; <PAIR>_M15.csv.gz = full history 2022-12 .. 2026-12-04 (XAUUSD included).  cTrader IC Markets, BID prices, UTC,
  bar open time.  M15 aggregates exactly to the H1 used by verify.py (checked here: 'data_checks').
  Per pair a HYBRID series is built: M1 in every 15-minute bucket that has M1 bars, the M15 bar elsewhere.  So fill search before the window (live/recap
  chart windows up to 21 days back) and holds that outlast the window (up to 30 days) run on M15; every exit records the resolution
  of the bar it happened on.  Same-bar ambiguity is counted separately for M1 and M15 bars.

Rules (identical to verify.py, only the bar size changes)
  pre-trade : limit at entry, live from the first bar STARTING at/after first_post_time (M1: the next minute, H1: the next hour),
              filled on the first bar touching entry (or gapping through it); target first = 'target_before_fill'; 14-day limit.
  live/recap: first bar touching entry inside [chart_window_start or post-3d (not earlier than post-21d), post]; sensitivity: the
              LAST touching bar before the post.
  exit      : stop vs target, first bar that touches either; both in one bar = ambiguous (stop-first primary, target-first
              alternative); fill-bar logic as verify.walk (continuous-path argument).  30-day hold, 'open' marked to close.
  R         : win = planned RR, loss = -1, no costs.  Trades with no stop: assumed 10 pips / $5 (labelled), as verify.py.
Ask-side approximation (bars are bid; his lines are drawn on bid charts)
  buy : the limit fills when ASK <= entry  -> bid <= entry - spread; stop / target are sells -> bid levels unchanged.
  sell: entry is a sell (bid) -> unchanged; stop fills when ASK >= stop -> bid >= stop - spread; target when ASK <= target ->
        bid <= target - spread.  Fill prices are the drawn levels, so R stays -1 / RR; only which levels trade changes.
  Spread (typical retail standard account, fixed): USD majors 1.0 pip, EUR/JPY/AUD/CAD/CHF/NZD crosses 2.0 pips,
  GBP crosses and EURNZD 3.0 pips, XAUUSD $0.30.  A 2x stress is also reported.  Commission not included.
Management simulation (pre-trade, EXPLORATORY, after the fact, not a rule he stated as fixed): 50% off at 1R / 2R / at his first
  labelled TP1 (drawn level labelled TP1 or target_alt between entry and target), rest to the final target with the stop at
  break-even after the partial.  Intra-bar order pessimistic: a bar touching the current stop and a profit level counts as stop;
  a bar that hits the partial and also trades back to entry exits the rest at BE in that bar.
"""
import json, os, re, sys
import numpy as np
import pandas as pd

from kk2.telegram.build import pip, HERE
from kk2.telegram.verify import MAX_WAIT_D, MAX_HOLD_D, LIVE_LOOKBACK_D, marg, wilson, boot_ci, summarize

BARS = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("KK2_BARS", "/tmp/claude-0/s/439278906345/scratchpad/bars")
MAJORS = {"EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD"}
WIDE = {"GBPAUD", "GBPCAD", "GBPCHF", "GBPNZD", "GBPJPY", "EURNZD"}
CUT = pd.Timestamp("2025-12-02 09:20:35+00:00")      # TRAIN / TEST cut from compare.py (median FX post time)


def spread(pair):
    if pair == "XAUUSD":
        return 0.30
    return (1.0 if pair in MAJORS else 3.0 if pair in WIDE else 2.0) * pip(pair)


def pair_class(pair):
    return "XAU" if pair == "XAUUSD" else "USD majors" if pair in MAJORS else "JPY crosses" if "JPY" in pair else "crosses"


# ---------------------------------------------------------------- data
_PX = {}


def windows(pair, trades):
    w = []
    for t in trades:
        if t["pair"] == pair:
            d0 = pd.Timestamp(t["first_post_time"]).floor("D")
            w.append((d0 - pd.Timedelta(days=3), d0 + pd.Timedelta(days=11)))
    w.sort()
    out = []
    for a, b in w:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def read(f):
    d = pd.read_csv(f)
    d["time"] = pd.to_datetime(d["time"], utc=True)
    return d.sort_values("time").drop_duplicates("time").reset_index(drop=True)


def load_hybrid(pair, trades):
    """M1 wherever the M1 file has a bar inside a 15-minute bucket, the M15 bar otherwise (some trade windows have no M1)."""
    if pair in _PX:
        return _PX[pair]
    m1, m15 = read(os.path.join(BARS, f"{pair}_M1.csv.gz")), read(os.path.join(BARS, f"{pair}_M15.csv.gz"))
    ws = windows(pair, trades)
    in1 = np.zeros(len(m1), bool)
    for a, b in ws:
        in1 |= ((m1.time >= a) & (m1.time < b)).values
    b1 = set(m1.time.dt.floor("15min"))
    use15 = ~m15.time.isin(b1).values
    chk = {"m1_bars": len(m1), "m1_outside_expected_windows": int((~in1).sum()), "expected_windows": len(ws)}
    a = m1.set_index("time").resample("15min").agg({"high": "max", "low": "min"}).dropna()
    j = m15.set_index("time")[["high", "low"]].join(a, rsuffix="_1", how="inner")
    chk["m15_bars_compared"] = len(j)
    chk["m15_high_mismatch"] = int((abs(j.high - j.high_1) > 1e-9).sum())
    chk["m15_low_mismatch"] = int((abs(j.low - j.low_1) > 1e-9).sum())
    h = pd.concat([m1.assign(res=1), m15[use15].assign(res=15)]).sort_values("time").reset_index(drop=True)
    _PX[pair] = (h, chk)
    return _PX[pair]


def has_m1(d, t):
    """M1 present within +-12 hours of the post (the trade's M1 window exists)."""
    w = d[(d.time >= t - pd.Timedelta(hours=12)) & (d.time <= t + pd.Timedelta(hours=12))]
    return bool((w.res == 1).any())


# ---------------------------------------------------------------- fill + walk (vectorised mirror of verify.py)
def ts64(t):
    return np.datetime64(pd.Timestamp(t).tz_convert(None))


def find_fill(d, t, kind, ws, e_trig, t_trig, long):
    tm = d.time.dt.tz_convert(None).values
    h, l = d.high.values, d.low.values
    if kind == "pre-trade":
        i0 = int(np.searchsorted(tm, ts64(t), side="left"))
        i1 = int(np.searchsorted(tm, ts64(t + pd.Timedelta(days=MAX_WAIT_D)), side="left"))
        hh, ll = h[i0:i1], l[i0:i1]
        fill = (ll <= e_trig) & (e_trig <= hh) | ((hh < e_trig) if long else (ll > e_trig))
        tgt = (hh >= t_trig) if long else (ll <= t_trig)
        ev = np.flatnonzero(fill | tgt)
        if len(ev):
            k = ev[0]
            return i0 + k, ("fill" if fill[k] else "target_before_fill")
        return None, "no_fill" if i1 < len(d) else "no_fill_data_end"
    a = pd.Timestamp(ws) if ws else t - pd.Timedelta(days=LIVE_LOOKBACK_D)
    a = max(a, t - pd.Timedelta(days=21))
    i0 = int(np.searchsorted(tm, ts64(a), side="left"))
    i1 = int(np.searchsorted(tm, ts64(t), side="right"))
    idx = i0 + np.flatnonzero((l[i0:i1] <= e_trig) & (e_trig <= h[i0:i1]))
    if not len(idx):
        return None, "no_touch_in_window"
    return list(idx), "fill"


def walk(d, i, entry, stop, target, long, pair, gap, sp=0.0):
    """Levels are the drawn ones; triggers are shifted by the spread (sp=0 -> pure bid, as verify.py)."""
    e_t = entry - sp if long else entry
    s_t = stop if long else stop - sp
    g_t = target if long else target - sp
    risk = abs(entry - stop)
    tm = d.time.dt.tz_convert(None).values
    tend = tm[i] + np.timedelta64(MAX_HOLD_D, "D")
    j = int(np.searchsorted(tm, tend, side="right"))
    o, h, l, c, res = d.open.values, d.high.values, d.low.values, d.close.values, d.res.values
    hs = (l[i:j] <= s_t) if long else (h[i:j] >= s_t)
    ht = (h[i:j] >= g_t) if long else (l[i:j] <= g_t)
    r = None
    if hs[0] or ht[0]:
        came = (o[i] >= e_t) if long else (o[i] <= e_t)
        gap_fill = gap and not came
        if hs[0] and ht[0]:
            r = ("ambiguous_fillbar", i, True, True)
        elif hs[0] and (came or gap_fill):
            r = ("stop", i)
        elif ht[0] and gap_fill:
            r = ("target", i)
        else:
            r = ("ambiguous_fillbar", i, bool(hs[0]), bool(ht[0]))
    else:
        ev = np.flatnonzero(hs | ht)
        if len(ev):
            k = i + ev[0]
            if hs[ev[0]] and ht[ev[0]]:
                r = ("ambiguous", k, True, True)
            else:
                r = ("stop" if hs[ev[0]] else "target", k)
        else:
            r = ("open", j - 1 if j < len(d) else len(d) - 1)
    kind, k = r[0], r[1]
    pre = slice(i, k) if kind != "open" else slice(i, k + 1)
    if kind.endswith("fillbar"):
        pre = slice(i, i)
    fav = (h[pre] - entry) if long else (entry - l[pre])
    adv = (entry - l[pre]) if long else (h[pre] - entry)
    mfe = max(0.0, float(fav.max()) / risk) if len(fav) else 0.0
    mae = max(0.0, float(adv.max()) / risk) if len(adv) else 0.0
    rr = abs(target - entry) / risk
    out = {"exit": kind, "exit_time": str(d.time.iloc[k]), "exit_res_min": int(res[k]), "fill_res_min": int(res[i]), "rr": rr,
           "mfe_R": round(mfe, 3), "mae_R": round(mae, 3), "bars_held": int(k - i),
           "minutes_held": int((tm[k] - tm[i]) / np.timedelta64(1, "m"))}
    if kind == "stop":
        out["r_sf"] = out["r_tf"] = -1.0
        br = (s_t - l[k]) if long else (h[k] - s_t)
        out["breach_pips"] = round(br / pip(pair), 1)
        out["marginal"] = bool(br <= marg(pair))
        out["mfe_near_target"] = bool(mfe >= rr - marg(pair) / risk)
    elif kind == "target":
        out["r_sf"] = out["r_tf"] = rr
        out["marginal"] = bool(((h[k] - g_t) if long else (g_t - l[k])) <= marg(pair))
    elif kind.startswith("ambiguous"):
        out["r_sf"] = -1.0 if r[2] else rr
        out["r_tf"] = rr if r[3] else -1.0
        out["marginal"] = False
    else:
        px = c[k]
        out["r_sf"] = out["r_tf"] = ((px - entry) if long else (entry - px)) / risk
        out["marginal"] = False
    return out


def prep(tr, trades, stop_override=None):
    pair = tr["pair"]
    entry, stop, target = tr["entry"], stop_override if stop_override is not None else tr["stop"], tr["target"]
    if entry is None or target is None or stop is None:
        return None, {"status": "incomplete_levels"}
    d, _ = load_hybrid(pair, trades)
    t = pd.Timestamp(tr["first_post_time"])
    if t > d.time.iloc[-1] - pd.Timedelta(days=1):
        return None, {"status": "no_price_data"}
    return (d, t, entry, stop, target, tr["direction"] == "buy"), None


def verify_trade(tr, trades, stop_override=None, live_rule="first", sp=0.0):
    p, err = prep(tr, trades, stop_override)
    if err:
        return err
    d, t, entry, stop, target, long = p
    kind = "pre-trade" if tr["first_kind"] == "pre-trade" else "live"
    e_t = entry - sp if long else entry
    g_t = target if long else target - sp
    i, st = find_fill(d, t, kind, tr.get("chart_window_start"), e_t, g_t, long)
    if i is None or st != "fill":
        return {"status": st}
    if isinstance(i, list):
        i = i[0] if live_rule == "first" else i[-1]
    out = {"status": "filled", "fill_time": str(d.time.iloc[i]), "_i": int(i)}
    out.update(walk(d, i, entry, stop, target, long, tr["pair"], gap=(kind == "pre-trade"), sp=sp))
    return out


# ---------------------------------------------------------------- management simulation (exploratory)
def tp1_level(tr):
    e, g = tr["entry"], tr["target"]
    c = list(tr.get("target_alt") or [])
    for dl in tr.get("drawn_levels") or []:
        ty = str(dl.get("type") or "")
        if re.search(r"tp\s*1", ty, re.I):
            pr = dl.get("price")
            if isinstance(pr, str):
                pr = pr.replace("~", "")
            try:
                c.append(float(pr))
            except (TypeError, ValueError):
                m = re.search(r"~?\s*(\d+\.?\d*)", ty.split("(", 1)[-1]) if "(" in ty else None
                if m:
                    c.append(float(m.group(1)))
    c = [x for x in c if min(e, g) < x < max(e, g)]
    return min(c, key=lambda x: abs(x - e)) if c else None


def manage(d, i, entry, stop, target, long, partial_px, frac=0.5):
    """Partial `frac` at partial_px, stop to entry after it, rest to target.  Returns (R, note)."""
    risk = abs(entry - stop)
    rr = abs(target - entry) / risk
    pr = abs(partial_px - entry) / risk
    tm = d.time.dt.tz_convert(None).values
    j = int(np.searchsorted(tm, tm[i] + np.timedelta64(MAX_HOLD_D, "D"), side="right"))
    h, l, c = d.high.values, d.low.values, d.close.values
    taken, cur, amb = False, stop, 0
    for k in range(i + 1, j):
        hs = l[k] <= cur if long else h[k] >= cur
        hp = (not taken) and (h[k] >= partial_px if long else l[k] <= partial_px)
        ht = h[k] >= target if long else l[k] <= target
        if hs and (hp or ht):
            amb = 1
        if hs:
            return ((frac * pr + (1 - frac) * 0.0) if taken else -1.0), ("be" if taken else "stop"), amb
        if hp:
            taken, cur = True, entry
            if ht:
                return frac * pr + (1 - frac) * rr, "target", amb
            if (l[k] <= entry) if long else (h[k] >= entry):
                return frac * pr, "be_same_bar", 1
            continue
        if ht:
            return (frac * pr + (1 - frac) * rr) if taken else rr, "target", amb
    k = min(j, len(d)) - 1
    mk = ((c[k] - entry) if long else (entry - c[k])) / risk
    return (frac * pr + (1 - frac) * mk) if taken else mk, "open", amb


# ---------------------------------------------------------------- comparison with verify.json (H1)
def change_reason(h, m, tr):
    if h.get("status") != "filled" or m.get("status") != "filled":
        return f"status {h.get('status')} -> {m.get('status')}"
    hx, mx = h["exit"], m["exit"]
    hw = "win" if h["r_sf"] > 0 else "loss"
    mw = "win" if m["r_sf"] > 0 else "loss"
    hf, mf = pd.Timestamp(h["fill_time"]), pd.Timestamp(m["fill_time"])
    same_fill_hour = hf <= mf < hf + pd.Timedelta(hours=1)
    if hx.startswith("ambiguous") and not mx.startswith("ambiguous"):
        return f"H1 same-bar ambiguity resolved at M1 ({hw} stop-first -> {mw})" + ("" if same_fill_hour else "; fill moved")
    if not same_fill_hour:
        if tr["first_kind"] == "pre-trade" and mf < hf:
            return "earlier fill: M1 starts the next minute after the post, H1 the next hour"
        return f"fill bar moved ({hf} -> {mf})"
    if hx == "open" or mx == "open":
        return "longer price history now (H1 ended 2026-11-06 FX / 2026-10-14 XAU)" if hx == "open" else "open at M15/M1 end"
    return f"{hx} -> {mx}"


def stats(x):
    x = np.asarray(x, float)
    if not len(x):
        return {}
    q = np.percentile(x, [10, 25, 50, 75, 90])
    return {"n": len(x), "p10": round(q[0], 1), "p25": round(q[1], 1), "median": round(q[2], 1), "p75": round(q[3], 1), "p90": round(q[4], 1)}


def brief(s):
    return {k: s[k] for k in ("n_filled", "n_closed", "n_ambiguous", "win_rate", "win_ci95", "mean_R", "mean_R_ci95", "median_R", "total_R")}


def main():
    D = json.load(open(os.path.join(HERE, "kevin_trades.json")))
    trades = D["trades"]
    H = {r["trade_id"]: r for r in json.load(open(os.path.join(HERE, "verify.json")))["trades"]}
    per, keep = [], {}
    for tr in trades:
        v = verify_trade(tr, trades)
        row = {"trade_id": tr["trade_id"], "pair": tr["pair"], "direction": tr["direction"], "first_kind": tr["first_kind"],
               "first_post_time": tr["first_post_time"], "split": "TRAIN" if pd.Timestamp(tr["first_post_time"]) < CUT else "TEST",
               "not_taken": tr["not_taken"], "approx": tr["approx"], "confidence": tr["confidence"],
               "suspect": bool(set(tr["flags"]) & {"suspect_tiny_stop", "bad_stop", "dir_from_geometry"}) or bool(tr["conflicts"]),
               "stop_pips": round(abs(tr["entry"] - tr["stop"]) / pip(tr["pair"]), 1) if tr["entry"] and tr["stop"] else None,
               **{k: v[k] for k in v if k != "_i"}}
        if v.get("status") == "filled":
            keep[tr["trade_id"]] = (tr, v["_i"])
            d, _ = load_hybrid(tr["pair"], trades)
            row["m1_at_post"] = has_m1(d, pd.Timestamp(tr["first_post_time"]))
            row["ambiguity"] = ("both_same_bar" if v["exit"] in ("ambiguous",) or (v["exit"] == "ambiguous_fillbar" and v["r_tf"] > 0)
                                else "fillbar_stop_only" if v["exit"] == "ambiguous_fillbar" else None)
            # feed-tolerance check: stop 2 pips (XAU $1) wider, target 2 pips nearer
            w = marg(tr["pair"])
            ws_ = verify_trade(tr, trades, stop_override=tr["stop"] - w if tr["direction"] == "buy" else tr["stop"] + w)
            row["stop_plus_2p"] = {k: ws_.get(k) for k in ("status", "exit", "r_sf", "rr")}
            tt = dict(tr, target=tr["target"] - w if tr["direction"] == "buy" else tr["target"] + w)
            wt = verify_trade(tt, trades)
            row["target_minus_2p"] = {k: wt.get(k) for k in ("status", "exit", "r_sf", "rr")}
        if tr["first_kind"] != "pre-trade":
            vl = verify_trade(tr, trades, live_rule="last")
            if vl.get("status") == "filled":
                row["last_touch"] = {k: vl[k] for k in ("fill_time", "exit", "exit_res_min", "r_sf", "r_tf", "rr")}
        for nm, mult in (("ask_1x", 1.0), ("ask_2x", 2.0)):
            va = verify_trade(tr, trades, sp=mult * spread(tr["pair"]))
            row[nm] = {k: va.get(k) for k in ("status", "fill_time", "exit", "r_sf", "r_tf", "rr")}
            if tr["first_kind"] != "pre-trade" and mult == 1.0:
                vl = verify_trade(tr, trades, live_rule="last", sp=spread(tr["pair"]))
                if vl.get("status") == "filled":
                    row["ask_1x_last_touch"] = {k: vl[k] for k in ("fill_time", "exit", "r_sf", "r_tf", "rr")}
        if tr["stop"] is None and tr["entry"] is not None and tr["target"] is not None:
            assumed = (5.0 if tr["pair"] == "XAUUSD" else 10 * pip(tr["pair"]))
            so = tr["entry"] - assumed if tr["direction"] == "buy" else tr["entry"] + assumed
            va = verify_trade(tr, trades, stop_override=so)
            row["assumed_stop"] = {k: va.get(k) for k in ("status", "fill_time", "exit", "r_sf", "r_tf", "rr", "mfe_R")}
        h = H.get(tr["trade_id"], {})
        row["h1"] = {k: h.get(k) for k in ("status", "fill_time", "exit", "r_sf", "r_tf", "rr", "marginal", "breach_pips")}
        hs, ms = h.get("status"), v.get("status")
        if hs == "filled" and ms == "filled":
            row["h1_vs_m1"] = ("same" if (h["r_sf"] > 0) == (v["r_sf"] > 0) and h["exit"].startswith("ambiguous") == v["exit"].startswith("ambiguous")
                                and (h["exit"] == "open") == (v["exit"] == "open") else change_reason(h, v, tr))
            row["dR_sf"] = round(v["r_sf"] - h["r_sf"], 3)
        elif hs != ms:
            row["h1_vs_m1"] = f"status {hs} -> {ms}"
        per.append(row)

    S = {"spreads": {p: round(spread(p) / pip(p), 1) if p != "XAUUSD" else 0.30 for p in sorted({t["pair"] for t in trades})},
         "data_checks": {p: _PX[p][1] for p in sorted(_PX)}}
    groups = {"pre-trade": lambda r: r["first_kind"] == "pre-trade", "live": lambda r: r["first_kind"] == "live",
              "recap": lambda r: r["first_kind"] == "recap", "all": lambda r: True}
    for g, f in groups.items():
        rows = [r for r in per if f(r)]
        fl = [r for r in rows if r.get("status") == "filled"]
        s = {"n_trades": len(rows), "status": pd.Series([r.get("status") for r in rows]).value_counts().to_dict(),
             "exit_counts": pd.Series([r["exit"] for r in fl]).value_counts().to_dict(),
             "ambiguous_on_M1_bar": sum(1 for r in fl if r["exit"].startswith("ambiguous") and r["exit_res_min"] == 1),
             "ambiguous_on_M15_bar": sum(1 for r in fl if r["exit"].startswith("ambiguous") and r["exit_res_min"] == 15),
             "exit_on_M15_bar": sum(1 for r in fl if r["exit_res_min"] == 15),
             "fill_on_M15_bar": sum(1 for r in fl if r["fill_res_min"] == 15),
             "stop_first": summarize(rows, "r_sf"), "target_first": summarize(rows, "r_tf"),
             "clean": summarize([r for r in rows if not r["suspect"] and not r["not_taken"]], "r_sf"),
             "fx_only": summarize([r for r in rows if r["pair"] != "XAUUSD"], "r_sf"),
             "ask_1x": summarize([dict(r["ask_1x"]) for r in rows], "r_sf"),
             "ask_2x": summarize([dict(r["ask_2x"]) for r in rows], "r_sf"),
             "stop_plus_2pips": summarize([dict(r["stop_plus_2p"]) for r in fl], "r_sf"),
             "target_minus_2pips": summarize([dict(r["target_minus_2p"]) for r in fl], "r_sf"),
             "flips_stop_plus_2pips": {"loss_to_win": sum(1 for r in fl if r["r_sf"] < 0 and (r["stop_plus_2p"].get("r_sf") or -1) > 0),
                                       "win_to_loss": sum(1 for r in fl if r["r_sf"] > 0 and (r["stop_plus_2p"].get("r_sf") or -1) < 0)},
             "flips_target_minus_2pips": {"loss_to_win": sum(1 for r in fl if r["r_sf"] < 0 and (r["target_minus_2p"].get("r_sf") or -1) > 0),
                                          "win_to_loss": sum(1 for r in fl if r["r_sf"] > 0 and (r["target_minus_2p"].get("r_sf") or -1) < 0)},
             "ambiguity_kinds": pd.Series([r["ambiguity"] for r in fl if r.get("ambiguity")]).value_counts().to_dict(),
             "filled_without_m1_at_post": sum(1 for r in fl if not r.get("m1_at_post")),
             "m1_covered_only": summarize([r for r in rows if r.get("m1_at_post")], "r_sf"),
             "by_split": {sp: summarize([r for r in rows if r["split"] == sp], "r_sf") for sp in ("TRAIN", "TEST")},
             "same_trades_as_h1": summarize([r for r in rows if r["h1"]["status"] == "filled"], "r_sf"),
             "h1_on_same_trades": summarize([dict(r["h1"]) for r in rows if r["h1"]["status"] == "filled" and r.get("status") == "filled"], "r_sf"),
             "m1_on_same_trades": summarize([r for r in rows if r["h1"]["status"] == "filled" and r.get("status") == "filled"], "r_sf")}
        for nm in ("last_touch", "ask_1x_last_touch"):
            lt = [dict(status="filled", **r[nm]) for r in rows if nm in r]
            if lt:
                s[nm] = summarize(lt, "r_sf")
        asm = [dict(r["assumed_stop"]) for r in rows if "assumed_stop" in r]
        if asm:
            s["assumed_stop_10pip"] = summarize(asm, "r_sf")
        ch = [r for r in rows if "h1_vs_m1" in r]
        s["h1_vs_m1"] = pd.Series([r["h1_vs_m1"] for r in ch]).value_counts().to_dict()
        both = [r for r in rows if r.get("status") == "filled" and r["h1"]["status"] == "filled"]
        s["h1_vs_m1_outcome_matrix"] = pd.crosstab(pd.Series([("amb_" if r["h1"]["exit"].startswith("amb") else "") + ("win" if r["h1"]["r_sf"] > 0 else "loss") if r["h1"]["exit"] != "open" else "open" for r in both], name="H1"),
                                                   pd.Series([("amb_" if r["exit"].startswith("amb") else "") + ("win" if r["r_sf"] > 0 else "loss") if r["exit"] != "open" else "open" for r in both], name="M1")).to_dict(orient="index") if both else {}
        # MFE / MAE, stops, time in trade
        los = [r for r in fl if r["exit"] == "stop"]
        win = [r for r in fl if r["exit"] == "target"]
        m = np.array([r["mfe_R"] for r in los])
        s["losers_mfe"] = {"n_stopped": len(los), **{f"mfe_ge_{k}R": round(float(np.mean(m >= k)), 3) if len(m) else None for k in (1, 2, 3, 5)},
                           **{f"n_mfe_ge_{k}R": int((m >= k).sum()) for k in (1, 2, 3, 5)}}
        s["winners_mae_R"] = stats([r["mae_R"] for r in win])
        s["stop_pips_by_class"] = {c: stats([r["stop_pips"] for r in fl if pair_class(r["pair"]) == c]) for c in ("USD majors", "crosses", "JPY crosses", "XAU")}
        s["minutes_held"] = {"winners": stats([r["minutes_held"] for r in win]), "losers": stats([r["minutes_held"] for r in los])}
        s["losers_stopped_within"] = {f"{k}min": int(sum(1 for r in los if r["minutes_held"] <= k)) for k in (5, 15, 60, 240)}
        S[g] = s

    # fixed-exit counterfactual and management, pre-trade only (exploratory)
    mg = []
    for tid, (tr, i) in keep.items():
        if tr["first_kind"] != "pre-trade":
            continue
        d, _ = load_hybrid(tr["pair"], trades)
        row = next(r for r in per if r["trade_id"] == tid)
        e, s0, g = tr["entry"], tr["stop"], tr["target"]
        long = tr["direction"] == "buy"
        risk = abs(e - s0)
        rec = {"trade_id": tid, "as_planned_sf": row["r_sf"], "exit": row["exit"], "rr": round(row["rr"], 2), "mfe_R": row["mfe_R"]}
        if row["exit"].endswith("fillbar"):
            for k in ("p1R_be", "p2R_be", "tp1_be"):
                rec[k] = row["r_sf"]
        else:
            for nm, x in (("p1R_be", 1.0), ("p2R_be", 2.0)):
                px = e + x * risk if long else e - x * risk
                rec[nm] = round(manage(d, i, e, s0, g, long, px)[0], 3) if x < row["rr"] else row["r_sf"]
            tp = tp1_level(tr)
            rec["tp1_level"] = tp
            rec["tp1_be"] = round(manage(d, i, e, s0, g, long, tp)[0], 3) if tp is not None else row["r_sf"]
        for x in (1, 2, 3, 5):
            rec[f"fixed_{x}R"] = x if (row["exit"] == "target" and row["rr"] >= x) or (row["mfe_R"] >= x) else (row["r_sf"] if row["exit"] != "stop" else -1.0)
        mg.append(rec)
    M = pd.DataFrame(mg)
    S["pre_trade_management_exploratory"] = {
        "n": len(M), "n_with_tp1_label": int(M.get("tp1_level", pd.Series(dtype=float)).notna().sum()) if len(M) else 0,
        **{c: {"mean_R": round(float(M[c].mean()), 3), "ci95": boot_ci(M[c].values), "total_R": round(float(M[c].sum()), 2),
               "wins": int((M[c] > 0).sum())} for c in ("as_planned_sf", "p1R_be", "p2R_be", "tp1_be", "fixed_1R", "fixed_2R", "fixed_3R", "fixed_5R")},
        "per_trade": mg}
    # pre-trade robustness: leave-out-best, clean + ask, planned RR, break-even win rate
    pt = [r for r in per if r["first_kind"] == "pre-trade" and r.get("status") == "filled"]
    x = sorted([r["r_sf"] for r in pt], reverse=True)
    rr = float(np.mean([r["rr"] for r in pt]))
    S["pre_trade_robustness"] = {
        "mean_rr_planned": round(rr, 2), "breakeven_win_rate_at_mean_rr": round(1 / (1 + rr), 3),
        "drop_best_1": {"n": len(x) - 1, "mean_R": round(float(np.mean(x[1:])), 3), "ci95": boot_ci(x[1:])},
        "drop_best_2": {"n": len(x) - 2, "mean_R": round(float(np.mean(x[2:])), 3), "ci95": boot_ci(x[2:])},
        "clean_ask_1x": summarize([dict(r["ask_1x"]) for r in pt if not r["suspect"] and not r["not_taken"]], "r_sf"),
        "loss_minutes": sorted(r["minutes_held"] for r in pt if r["exit"] == "stop")}
    f = [r for r in per if r.get("status") == "filled"]
    S["marginal_stop_bar"] = {"note": "breach measured on the first stop-touching bar; at M1 that minute rarely overshoots, so this is NOT comparable with verify.json's H1 count -- use flips_stop_plus_2pips instead",
                     "stops_breached_le_2pips": sum(1 for r in f if r["exit"] == "stop" and r["marginal"]),
                     "targets_by_le_2pips": sum(1 for r in f if r["exit"] == "target" and r["marginal"]),
                     "losers_mfe_within_2pips_of_target": sum(1 for r in f if r["exit"] == "stop" and r.get("mfe_near_target"))}
    json.dump({"rules": __doc__, "summary": S, "trades": per}, open(os.path.join(HERE, "verify_m1.json"), "w"), indent=1, default=str)
    for g in groups:
        s = S[g]
        print(g, s["n_trades"], s["status"], "\n  SF", brief(s["stop_first"]), "\n  TF", brief(s["target_first"]),
              "\n  ask1", brief(s["ask_1x"]), "\n  ask2", brief(s["ask_2x"]), "\n  last", brief(s["last_touch"]) if "last_touch" in s else None,
              "\n  ask1 last", brief(s["ask_1x_last_touch"]) if "ask_1x_last_touch" in s else None,
              "\n  split", {k: brief(v) for k, v in s["by_split"].items()},
              "\n  H1 same", brief(s["h1_on_same_trades"]), "\n  M1 same", brief(s["m1_on_same_trades"]),
              "\n  amb M1/M15", s["ambiguous_on_M1_bar"], s["ambiguous_on_M15_bar"], "exits on M15", s["exit_on_M15_bar"], "fills M15", s["fill_on_M15_bar"],
              "\n  changes", s["h1_vs_m1"], "\n  matrix", s["h1_vs_m1_outcome_matrix"], "\n  mfe", s["losers_mfe"],
              "\n  stops", s["stop_pips_by_class"], "\n  held", s["minutes_held"], s["losers_stopped_within"],
              "\n  +2p", brief(s["stop_plus_2pips"]), s["flips_stop_plus_2pips"], "tgt-2p", s["flips_target_minus_2pips"], "amb kinds", s["ambiguity_kinds"],
              "no M1", s["filled_without_m1_at_post"], "\n  m1 only", brief(s["m1_covered_only"]),
              "\n  assumed", brief(s["assumed_stop_10pip"]) if "assumed_stop_10pip" in s else None)
    print(S["marginal_stop_bar"])
    print({k: v for k, v in S["pre_trade_management_exploratory"].items() if k != "per_trade"})
    print({k: (brief(v) if k == "clean_ask_1x" else v) for k, v in S["pre_trade_robustness"].items()})
    print({p: c for p, c in S["data_checks"].items() if c["m1_outside_expected_windows"] or c["m15_high_mismatch"] or c["m15_low_mismatch"]})


if __name__ == "__main__":
    main()
