#!/usr/bin/env python3
"""Index dip-buying paper signals (findings/RESEARCH_RESULTS_1.md, dip_entry_timing.log). Alerts only.

Rule (Connors RSI(2), frozen): on a completed daily bar (UTC day), BUY when RSI(2) < 10 and close > 200-day
average; EXIT on the first daily close above the 5-day average. No stop. Six indices, equal risk.
Runs once each weekday morning (~06:45 UTC) from the gold bot's first session, so entries/exits are at the
morning price after the signal day (tested: +0.27%/+0.43% per trade in 2021-23 / 2024-26 after costs and
overnight financing, 65-69% of trades winning; 2015-20 about flat).
Prices: Deriv public feed (OTC indices), close to but not identical with your broker.
Usage: python paper/index_dips.py            run once (prints; sends if Telegram env set)
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import gold_signals as G  # noqa: E402
import research2 as R2  # noqa: E402

SYMS = {"US500": "OTC_SPC", "USTEC": "OTC_NDX", "US30": "OTC_DJI", "DE40": "OTC_GDAXI", "UK100": "OTC_FTSE",
        "JP225": "OTC_N225"}
STATE = os.path.join(HERE, "dips_state.json")
LEDGER = os.path.join(HERE, "dips_ledger.csv")
URL = "wss://api.derivws.com/trading/v1/options/ws/public"


def fetch(ws, rid, payload):
    ws.send(json.dumps({**payload, "req_id": rid}))
    for _ in range(10):
        r = json.loads(ws.recv())
        if r.get("req_id") == rid:
            if r.get("error"):
                raise RuntimeError(f"deriv {payload.get('ticks_history')}: {r['error'].get('message')}")
            return r
    raise RuntimeError("deriv response mismatch")


def daily_and_price(ws, sym, rid):
    now = int(time.time())
    r = fetch(ws, rid, {"ticks_history": sym, "style": "candles", "granularity": 86400,
                        "start": now - 420 * 86400, "end": "latest", "count": 1000})
    c = pd.DataFrame(r["candles"])
    c["time"] = pd.to_datetime(c.epoch, unit="s")
    c = c.set_index("time")[["open", "high", "low", "close"]].astype(float)
    today = pd.Timestamp.utcnow().tz_localize(None).normalize()
    c = c[(c.index < today) & (c.index.dayofweek < 5)]  # completed weekday bars only
    t = fetch(ws, rid + 1, {"ticks_history": sym, "style": "ticks", "end": "latest", "count": 1})
    return c, float(t["history"]["prices"][-1])


def run(dry=False):
    import websocket
    st = json.load(open(STATE)) if os.path.exists(STATE) else {"open": {}, "sent": []}
    ws = websocket.create_connection(URL, timeout=30)
    msgs, ledger = [], []
    try:
        for k, (name, sym) in enumerate(SYMS.items()):
            try:
                d, px = daily_and_price(ws, sym, 10 * k + 1)
            except Exception as e:
                print(f"{name}: feed error {type(e).__name__}: {e}", flush=True)
                continue
            if len(d) < 210:
                print(f"{name}: only {len(d)} daily bars", flush=True)
                continue
            pos = R2.mean_rev(d)
            want = int(pos.iloc[-1])
            day = d.index[-1].strftime("%Y-%m-%d")
            rsi2 = R2.rsi(d.close, 2).iloc[-1]
            s200, s5 = d.close.rolling(200).mean().iloc[-1], d.close.rolling(5).mean().iloc[-1]
            w = R2.vol_weight(d).iloc[-1]
            notional = w * np.sqrt(len(SYMS)) / len(SYMS) * 100  # % of account, portfolio at ~10% vol
            print(f"{name}: last day {day} close {d.close.iloc[-1]:.2f} RSI2 {rsi2:.1f} SMA200 {s200:.2f} SMA5 {s5:.2f} "
                  f"signal {'IN' if want else 'out'} price now {px:.2f}", flush=True)
            o = st["open"].get(name)
            if want and not o:
                eid = f"dip-{day}-{name}-entry"
                st["open"][name] = dict(day=day, px=px, notional=round(notional, 1))
                msgs.append((eid, (
                    f"INDEX DIP BUY | {name} (paper)\nBuy now around {px:.2f}\n"
                    f"Why: RSI(2) {rsi2:.1f} < 10 and above the 200-day average {s200:.2f}\n"
                    f"Exit: the first daily close above the 5-day average (now {s5:.2f}); no stop.\n"
                    f"Size: about {notional:.0f}% of the account as exposure (all 6 indices together ~10%/yr volatility).")))
            elif not want and o:
                ret = (px / o["px"] - 1) * 100
                eid = f"dip-{day}-{name}-exit"
                ledger.append(dict(index=name, entry_day=o["day"], entry=o["px"], exit_day=day, exit=px,
                                   ret_pct=round(ret, 3), notional_pct=o["notional"]))
                del st["open"][name]
                msgs.append((eid, (
                    f"INDEX DIP EXIT | {name} (paper)\nSell now around {px:.2f}\n"
                    f"Entry {o['px']:.2f} on {o['day']}: {ret:+.2f}% on the position "
                    f"(about {ret * o['notional'] / 100:+.2f}% of the account)")))
    finally:
        ws.close()
    if ledger and not dry:
        L = pd.read_csv(LEDGER) if os.path.exists(LEDGER) else pd.DataFrame()
        pd.concat([L, pd.DataFrame(ledger)]).to_csv(LEDGER, index=False)
    if pd.Timestamp.utcnow().dayofweek == 4:  # Friday status
        L = pd.read_csv(LEDGER) if os.path.exists(LEDGER) else pd.DataFrame(columns=["ret_pct", "notional_pct"])
        acct = (L.ret_pct * L.notional_pct / 100).sum() if len(L) else 0.0
        opn = ", ".join(f"{k} since {v['day']} @ {v['px']:.2f}" for k, v in st["open"].items()) or "none"
        msgs.append((f"dip-week-{pd.Timestamp.utcnow():%Y-%m-%d}", (
            f"INDEX DIP weekly status (paper)\nOpen: {opn}\nClosed trades: {len(L)}, "
            f"wins {int((L.ret_pct > 0).sum()) if len(L) else 0}, account total {acct:+.2f}%")))
    if dry:
        for eid, text in msgs:
            print(f"[dry run, not sent: {eid}]\n{text}", flush=True)
        return bool(msgs)
    for eid, text in msgs:
        if eid not in st["sent"] and G.send(text):
            st["sent"].append(eid)
    st["sent"] = st["sent"][-300:]
    json.dump(st, open(STATE, "w"), indent=0)
    return bool(msgs)


if __name__ == "__main__":
    run()
