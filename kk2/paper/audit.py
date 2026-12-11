"""Audit of the live bot's KK paper entries against cTrader candles (bid). Input: decrypted export JSON (not in the
repo: the export is encrypted because the repo is public) + <PAIR>_M1_paper / _M15_paper csv.gz.
For every entry: (1) was the fill recorded before the order existed (back-dated)? (2) re-check the recorded fill and
outcome on M1/M15; (3) from the moment the order existed, what a trader could actually have got, with costs;
(4) for MISSED orders, what happened if the order had stayed (2h vs story life);
(5) context: story already ended when the order was created? stop vs spread; 3R target vs story target.
Usage: python kk2/paper/audit.py export.json bars_dir out.json"""
import gzip, json, sys
import pandas as pd

SPREAD = {"USD": 1.0}  # pips, see cost()
def pip(p):
    if p in ("XAUUSD",): return 0.1
    if p in ("XAGUSD",): return 0.01
    if p in ("BTCUSD", "ETHUSD", "JP225", "US30", "USTEC", "UK100", "DVR25", "DVR75"): return 1.0
    return 0.01 if p.endswith("JPY") else 0.0001
def cost(p):  # round-trip cost in price units (spread + 0.5 pip stop slippage are in the R calc)
    majors = {"EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD"}
    if p == "XAUUSD": return 0.30
    if p == "XAGUSD": return 0.03
    if p in ("JP225",): return 10.0
    if p in ("US30",): return 3.0
    if p in ("USTEC", "UK100"): return 1.5
    if p in ("BTCUSD",): return 30.0
    if p in ("ETHUSD",): return 2.0
    if p.startswith("DVR"): return 0.0
    if p in majors: return 1.0 * pip(p)
    if p.startswith("GBP") and p != "GBPUSD" or p == "EURNZD": return 3.0 * pip(p)
    return 2.0 * pip(p)

def load(bars, pair, per):
    f = f"{bars}/{pair}_{per}_paper.csv.gz"
    try:
        df = pd.read_csv(f)
    except FileNotFoundError:
        return None
    t = df.columns[0]
    df[t] = pd.to_datetime(df[t], utc=True)
    return df.set_index(t).sort_index()[["open", "high", "low", "close"]]

def walk(B, side, entry, stop, tgt, start, end=None, need_fill=True):
    """First touch of entry after start (limit), then stop/target; stop first if both in one bar (fill bar may
    only stop). Returns dict or None if never filled."""
    sell = side == "SELL"
    seg = B[B.index >= start]
    if end is not None: seg = seg[seg.index < end]
    hit = seg[(seg.high >= entry) if sell else (seg.low <= entry)]
    if not len(hit): return None
    ft = hit.index[0]
    after = B[B.index >= ft]
    for t, r in after.iterrows():
        s_hit = r.high >= stop if sell else r.low <= stop
        t_hit = r.low <= tgt if sell else r.high >= tgt
        if s_hit: return {"fill": ft, "exit": t, "out": "SL"}
        if t_hit and t != ft: return {"fill": ft, "exit": t, "out": "TP"}
        if t_hit and t == ft:  # fill bar: target only if the bar opened beyond entry (gap) - treat as ambiguous loss-free win
            return {"fill": ft, "exit": t, "out": "TP?"}
    return {"fill": ft, "exit": None, "out": "OPEN"}

def r_net(e, res, pair):
    if res is None or res["out"] == "OPEN": return None
    risk = abs(e["entry"] - e["stop"])
    c = cost(pair) + 0.5 * pip(pair) * (res["out"] == "SL")
    gross = -1.0 if res["out"] == "SL" else abs(e["tp2"] - e["entry"]) / risk
    return round(gross - c / risk, 2)

def main(exp, bars, outp):
    d = json.load(open(exp)); B = {b["id"]: b for b in d["bias"]}
    rows = []
    for e in d["entries"]:
        p, b = e["pair"], B.get(e["bias_id"], {})
        M1, M15 = load(bars, p, "M1"), load(bars, p, "M15")
        created = pd.Timestamp(e["created_at"], tz="UTC")
        r = {k: e[k] for k in ("id", "pair", "side", "model", "tf", "entry", "stop", "tp2", "status", "created_at",
                               "filled_at", "result_r")}
        r.update(story=b.get("story"), bias_status=b.get("status"), rule=b.get("rule"), chain=b.get("chain"),
                 story_target=b.get("target"), confirm_time=b.get("confirm_time"))
        risk = abs(e["entry"] - e["stop"])
        r["stop_pips"] = round(risk / pip(p), 1)
        r["cost_R"] = round(cost(p) / risk, 2) if risk else None
        st = b.get("target")
        if st is not None:
            r["story_target_R"] = round(((e["entry"] - st) if e["side"] == "SELL" else (st - e["entry"])) / risk, 2)
        r["backdated"] = bool(e["filled_at"] and pd.Timestamp(e["filled_at"], tz="UTC") + pd.Timedelta(hours=1) < created)
        bars_ = M1 if M1 is not None and len(M1) and M1.index[0] <= created - pd.Timedelta(hours=1) else M15
        r["res"] = "M1" if bars_ is M1 else ("M15" if bars_ is not None else None)
        if bars_ is not None:
            # story target already reached between confirm and creation?
            if st is not None and b.get("confirm_time"):
                seg = bars_[(bars_.index >= pd.Timestamp(b["confirm_time"], tz="UTC")) & (bars_.index < created)]
                if len(seg):
                    hit = seg[(seg.low <= st) if b["side"] == "SELL" else (seg.high >= st)]
                    r["story_target_hit_before_order"] = hit.index[0].isoformat() if len(hit) else None
            # where was price when the order was created
            prior = bars_[bars_.index < created]
            if len(prior):
                px = float(prior.close.iloc[-1])
                r["price_at_create"] = px
                r["dist_to_entry_R"] = round(((e["entry"] - px) if e["side"] == "SELL" else (px - e["entry"])) / risk, 2)
                r["already_through_entry"] = (px > e["entry"]) if e["side"] == "SELL" else (px < e["entry"])
            # recheck recorded fill
            if e["filled_at"]:
                fa = pd.Timestamp(e["filled_at"], tz="UTC")
                g = bars_[(bars_.index >= fa) & (bars_.index < fa + pd.Timedelta(hours=1))]
                r["recorded_fill_ok"] = bool(len(g) and ((g.high.max() >= e["entry"]) if e["side"] == "SELL" else (g.low.min() <= e["entry"])))
                rec = walk(bars_, e["side"], e["entry"], e["stop"], e["tp2"], fa)
                r["recheck_recorded"] = rec and {k: (str(v) if v is not None else None) for k, v in rec.items()}
            # tradable from creation: within 2h, and while the story lives (up to 10 days)
            for name, end in (("live_2h", created + pd.Timedelta(hours=2)), ("live_10d", created + pd.Timedelta(days=10))):
                res = walk(bars_, e["side"], e["entry"], e["stop"], e["tp2"], created, end)
                r[name] = res and {k: (str(v) if v is not None else None) for k, v in res.items()}
                r[name + "_netR"] = r_net(e, res, p)
        rows.append(r)
    json.dump(rows, open(outp, "w"), indent=1, default=str)

if __name__ == "__main__":
    main(*sys.argv[1:4])
