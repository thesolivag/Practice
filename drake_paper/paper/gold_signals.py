#!/usr/bin/env python3
"""Gold paper signals on Telegram: alerts only, no orders, no broker login.

Two tracks, both the frozen rules from the backtest (tools/replicate.py):
  FILTER  our lead: his 50%-leg entry, first trade only, and only in the direction of the
          07:00 H1 structure break (mss07). 1:1 and 1:2 targets tracked side by side.
  HIS     his full method (replica v2): up to 4 attempts, each sized to recover prior losses
          plus 1 unit, stop at the first win.

Prices come from Deriv's public gold feed (frxXAUUSD, no account). They differ from your
broker's by a few tenths, so treat levels as approximate. Chart clock is UTC+1 (his clock).

Usage
  python paper/gold_signals.py --until 12:25          live loop (UTC stop time), sends to Telegram
  python paper/gold_signals.py --replay 2026-11-04    offline replay on data/candles/XAUUSD_M1.csv.gz
  python paper/gold_signals.py --selftest             fetch feed, print status, send one test message
Env: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID (without them messages are only printed).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import research as R  # noqa: E402
import replicate as RP  # noqa: E402

COST = 0.25
OFF = R.OFFSET_MIN  # chart = UTC + 60 min
HIS = dict(RP.REPLICA)
FILT = dict(RP.REPLICA, max_att=1, bias="mss07")
BRANCH = os.environ.get("PAPER_BRANCH", "main")  # branch the state/ledger commits go to
STATE = os.path.join(HERE, "state.json")
LEDGER = os.path.join(HERE, "ledger.csv")
HIST_DAYS = 25
DAY_END = HIS["day_end"]  # 17:00 chart


# ------------------------------------------------------------------ helpers
def hm(tchart):
    """chart minute stamp -> 'HH:MM chart / HH:MM UTC'."""
    m = int(tchart) % 1440
    u = (m - OFF) % 1440
    return f"{m // 60:02d}:{m % 60:02d} chart ({u // 60:02d}:{u % 60:02d} UTC)"


def side_s(s):
    return "BUY" if s == 1 else "SELL"


def now_chart_min():
    return int(time.time() // 60) + OFF


def send(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    print("-" * 60 + "\n" + text, flush=True)
    if not token or not chat:
        return True
    body = urllib.parse.urlencode({"chat_id": chat, "text": text, "disable_web_page_preview": "true"}).encode()
    for i in range(3):
        try:
            with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body, timeout=20) as r:
                if json.loads(r.read()).get("ok"):
                    return True
        except Exception as e:  # never print the URL: it holds the token
            print(f"telegram send failed: {type(e).__name__} {getattr(e, 'code', '')}", flush=True)
        time.sleep(3 * (i + 1))
    return False


# ------------------------------------------------------------------ risk setting (Telegram /risk command)
RISK = {"usd": None, "contract": 100.0}  # $ per 1 unit (1R); XAUUSD contract: 100 oz per lot (IC Markets)


def lot_line(units, entry, sl):
    """Lot size for `units` x the set $ risk, given the stop distance. Empty when no risk is set."""
    if not RISK["usd"]:
        return "\nLot: send /risk 50 to the bot to see lot sizes (50 = $ risked per trade)"
    dist = abs(entry - sl)
    want = units * RISK["usd"]
    raw = want / (dist * RISK["contract"])
    lot = max(0.01, int(raw * 100 + 1e-9) / 100)  # round DOWN: never risk more than set
    note = " - minimum lot, ABOVE your risk" if raw < 0.01 else ""
    return f"\nLot: {lot:.2f}  (risk ${lot * dist * RISK['contract']:.2f}; 1 unit = ${RISK['usd']:g}){note}"


def tg_api(method, params):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        return None
    try:
        body = urllib.parse.urlencode(params).encode()
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{method}", body, timeout=20) as r:
            return json.loads(r.read())
    except Exception as e:  # never print the URL: it holds the token
        print(f"telegram {method} failed: {type(e).__name__} {getattr(e, 'code', '')}", flush=True)
        return None


def poll_commands(st):
    """Read /risk, /contract, /help sent to the bot by the owner chat only. Returns True if state changed."""
    owner = str(os.environ.get("TELEGRAM_CHAT_ID", ""))
    r = tg_api("getUpdates", {"offset": st.get("tg_offset", 0), "timeout": 0, "allowed_updates": '["message"]'})
    if not r or not r.get("ok") or not r.get("result"):
        return False
    for u in r["result"]:
        st["tg_offset"] = u["update_id"] + 1
        m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id")) != owner:
            continue
        parts = (m.get("text") or "").strip().lower().replace("$", "").split()
        if not parts:
            continue
        cmd, arg = parts[0].split("@")[0], (parts[1] if len(parts) > 1 else None)
        if cmd in ("/risk", "risk"):
            if arg in ("off", "0"):
                st["risk_usd"] = None
                send("Risk cleared: alerts show units only.")
            elif arg:
                try:
                    v = float(arg)
                    assert 0 < v <= 100000
                    st["risk_usd"] = v
                    send(f"Risk set: ${v:g} per trade (1 unit). New alerts show the lot size.\n"
                         f"FILTER trades risk 1 unit. HIS attempts risk their unit size (attempt 2 ~2x, 3 ~4x, 4 ~9x).")
                except (ValueError, AssertionError):
                    send("Send it like this: /risk 50   (50 = dollars risked per trade)")
            else:
                send(f"Risk now: {'$%g per unit' % st['risk_usd'] if st.get('risk_usd') else 'not set'}; "
                     f"contract {st.get('contract', 100):g} oz per lot. Change: /risk 50")
        elif cmd == "/contract" and arg:
            try:
                st["contract"] = float(arg)
                send(f"Contract size set: {float(arg):g} oz per lot (IC Markets gold = 100).")
            except ValueError:
                send("Send it like this: /contract 100")
        elif cmd in ("/help", "/start"):
            send("Drake gold paper bot.\n/risk 50 - risk $50 per trade; alerts then show the lot\n/risk - show the setting\n"
                 "/risk off - units only\n/contract 100 - oz per lot (IC Markets gold 100)\n"
                 "Commands are read while a session runs (06:40-16:10 UTC, Mon-Fri).")
    RISK["usd"], RISK["contract"] = st.get("risk_usd"), st.get("contract", 100.0)
    return True

# ------------------------------------------------------------------ feed
def deriv_m1(start, end):
    """Closed M1 candles of frxXAUUSD for UTC epoch seconds [start, end). Same public
    endpoint as the live bot (slk/deriv.py); it returns at most 1000 candles per request."""
    import websocket
    ws = websocket.create_connection("wss://api.derivws.com/trading/v1/options/ws/public", timeout=30)
    rows, rid = [], 0
    try:
        s = start
        while s < end:
            e = min(end, s + 1000 * 60)
            rid += 1
            ws.send(json.dumps({"ticks_history": "frxXAUUSD", "style": "candles", "granularity": 60,
                                "start": int(s), "end": str(int(e) - 1), "count": 1000, "req_id": rid}))
            for _ in range(10):
                r = json.loads(ws.recv())
                if r.get("req_id") == rid:
                    break
            if r.get("error"):
                raise RuntimeError(f"deriv: {r['error'].get('message')}")
            rows += [c for c in r.get("candles", []) if s <= int(c["epoch"]) < e]
            s = e
    finally:
        ws.close()
    if not rows:
        return pd.DataFrame(columns=["time", "open", "high", "low", "close"])
    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["epoch"], unit="s")
    df = df[["time", "open", "high", "low", "close"]].astype({k: float for k in ("open", "high", "low", "close")})
    cutoff = pd.Timestamp(int(time.time()) // 60 * 60 - 60, unit="s")  # drop the forming bar
    return df[df.time <= cutoff].drop_duplicates("time").sort_values("time")


class Feed:
    def __init__(self):
        now = int(time.time())
        self.df = deriv_m1(now - HIST_DAYS * 86400, now)

    def refresh(self):
        now = int(time.time())
        new = deriv_m1(now - 20 * 60, now)
        self.df = (pd.concat([self.df, new]).drop_duplicates("time", keep="last").sort_values("time"))
        return self.df


# ------------------------------------------------------------------ engine (live-safe)
def live_trades(D, d, p, now_t):
    """day_trades() for a day in progress: a trade with no SL/TP yet is OPEN and blocks
    further attempts (the backtest would otherwise close it at the last bar)."""
    sigs = [s for s in RP.day_signals_ma(D, d, p) if RP.bias_ok(D, d, s["side"], p, s["t"])]
    out, t_free = [], -1
    for s in sigs:
        if s["t"] < t_free:
            continue
        if not out and s["t"] >= d * 1440 + p.get("we_first", p["we"]):
            break
        r, why, tx = RP.resolve(D, s, d, p)
        if np.isnan(r):
            break
        status = "closed" if why in ("sl", "tp") or now_t >= d * 1440 + p["day_end"] else "open"
        out.append(dict(s, r=r, why=why, t_exit=tx, att=len(out) + 1, status=status))
        if status == "open" or r > 0 or len(out) >= p["max_att"]:
            break
        t_free = tx
    return out


def his_stakes(trs):
    L, st = 0.0, []
    for tr in trs:
        risk = abs(tr["entry"] - tr["sl"])
        r_tp = (risk - COST) / risk
        s = (L + 1.0) / max(r_tp, 0.05)
        st.append(s)
        if tr["status"] == "closed" and tr["r"] <= 0:
            L += s * -tr["r"]
    return st


def events(D, d, now_t):
    """All messages that are due for chart day d as of chart minute now_t: list of (id, text)."""
    ev = []
    base = d * 1440
    ds = RP.tstr(base)[:10]
    if now_t >= base + 480 and d in D.D.index:
        row = D.D.loc[d]
        b = int(row["mss07"])
        read = {1: "BUY only today", -1: "SELL only today", 0: "no 07:00 break: NO filtered trade today"}[b]
        ev.append((f"{ds}-read", (
            f"GOLD paper | {ds} morning read\n"
            f"07:00 H1 structure break (filter): {read}\n"
            f"Asian range {row['asia_w']:.1f} pt, ATR14 {row['atr']:.1f} pt\n"
            f"Entries 08:00-12:00 chart (UTC+1); his re-entries until 17:00.\n"
            f"Paper only. Prices: Deriv feed, your broker may differ by a few tenths.")))
    # ---- filtered track (1 trade, 1:1 and 1:2 tracked together)
    f1 = live_trades(D, d, FILT, now_t)
    if f1:
        t = f1[0]
        f2 = live_trades(D, d, dict(FILT, tp_r=2.0), now_t)[0]
        risk = abs(t["entry"] - t["sl"])
        ev.append((f"{ds}-F-entry", (
            f"FILTER signal | {side_s(t['side'])} XAUUSD (paper)\n"
            f"Filled {hm(t['t'])}\nEntry {t['entry']:.2f}\nSL {t['sl']:.2f} ({risk:.1f} pt)\n"
            f"TP 1:1 {t['tp']:.2f}\nTP 1:2 {f2['tp']:.2f}\n"
            f"Leg {t['A']:.2f} -> {t['B']:.2f}, entry at 50%. 1 trade only, flat 1R."
            + lot_line(1.0, t["entry"], t["sl"]))))
        for tag, x in (("1:1", t), ("1:2", f2)):
            if x["status"] == "closed":
                res = {"tp": "TARGET HIT", "sl": "STOPPED", "time": "closed at 17:00"}[x["why"]]
                ev.append((f"{ds}-F-exit-{tag}", (
                    f"FILTER {tag} | {res} {x['r']:+.2f}R (after costs)\n{side_s(x['side'])} from {x['entry']:.2f}, "
                    f"exit candle {hm(x['t_exit'] - 1)}")))
    # ---- his method
    h = live_trades(D, d, HIS, now_t)
    st = his_stakes(h)
    for tr, s in zip(h, st):
        a = tr["att"]
        ev.append((f"{ds}-H-{a}-entry", (
            f"HIS method attempt {a}/4 | {side_s(tr['side'])} XAUUSD (paper)\n"
            f"Filled {hm(tr['t'])}\nEntry {tr['entry']:.2f}  SL {tr['sl']:.2f}  TP {tr['tp']:.2f}\n"
            f"Size {s:.2f} units" + ("" if a == 1 else " (sized to recover earlier losses + 1 unit)")
            + lot_line(s, tr["entry"], tr["sl"]))))
        if tr["status"] == "closed":
            res = {"tp": "WIN", "sl": "LOSS", "time": "closed at 17:00"}[tr["why"]]
            ev.append((f"{ds}-H-{a}-exit", (
                f"HIS attempt {a} | {res} {tr['r']:+.2f}R x {s:.2f}u = {tr['r'] * s:+.2f} units\n"
                f"exit candle {hm(tr['t_exit'] - 1)}" + ("\nRe-entry allowed on the next setup." if tr["r"] <= 0 and a < 4 else ""))))
    if now_t >= base + DAY_END + 2:
        ev.append((f"{ds}-summary", summary(ds, f1, d, D, now_t, h, st)))
    return ev


def summary(ds, f1, d, D, now_t, h, st):
    f2 = live_trades(D, d, dict(FILT, tp_r=2.0), now_t) if f1 else []
    fr1 = f1[0]["r"] if f1 else None
    fr2 = f2[0]["r"] if f2 else None
    hu = float(sum(tr["r"] * s for tr, s in zip(h, st))) if h else 0.0
    row = dict(day=ds, filter_dir=int(D.D.loc[d]["mss07"]) if d in D.D.index else 0,
               filt_side=f1[0]["side"] if f1 else 0, filt_r_1to1=fr1, filt_r_1to2=fr2,
               his_attempts=len(h), his_units=round(hu, 3))
    L = pd.read_csv(LEDGER) if os.path.exists(LEDGER) else pd.DataFrame(columns=list(row))
    L = pd.concat([L[L.day != ds], pd.DataFrame([row])]).sort_values("day")
    L.to_csv(LEDGER, index=False)
    f = L.dropna(subset=["filt_r_1to1"])
    tot = (f"Running total since start ({len(L)} days):\n"
           f"FILTER: {len(f)} trades, {100 * (f.filt_r_1to1 > 0).mean() if len(f) else 0:.0f}% win, "
           f"1:1 {f.filt_r_1to1.sum():+.2f}R, 1:2 {f.filt_r_1to2.sum():+.2f}R\n"
           f"HIS: {L.his_units.sum():+.2f} units, green days {(L.his_units > 0).sum()}/{(L.his_attempts > 0).sum()}")
    ftxt = "no trade" if not f1 else f"{side_s(f1[0]['side'])} 1:1 {fr1:+.2f}R, 1:2 {fr2:+.2f}R"
    return (f"GOLD paper | {ds} day summary\nFILTER: {ftxt}\n"
            f"HIS: {len(h)} attempt(s), {hu:+.2f} units\n\n{tot}")


# ------------------------------------------------------------------ state
def load_state():
    return json.load(open(STATE)) if os.path.exists(STATE) else {"sent": []}


def save_state(st, push):
    st["sent"] = st["sent"][-400:]
    json.dump(st, open(STATE, "w"), indent=0)
    if not push:
        return
    files = [f for f in ("paper/state.json", "paper/ledger.csv")
             if os.path.exists(os.path.join(ROOT, f))]
    cmds = [["git", "add"] + files,
            ["git", "commit", "-qm", "paper: gold signal state"],
            ["git", "pull", "-q", "--rebase", "origin", BRANCH], ["git", "push", "-q", "origin", f"HEAD:{BRANCH}"]]
    for c in cmds:
        r = subprocess.run(c, cwd=ROOT, capture_output=True, text=True)
        if r.returncode and c[1] != "commit":
            print(f"git {c[1]} failed: {r.stderr.strip()[:200]}", flush=True)
            return


def build(df):
    return R.Data("XAUUSD", df=df, cost=COST)


# ------------------------------------------------------------------ modes
def live(until_utc, push):
    hh, mm = map(int, until_utc.split(":"))
    st = load_state()
    RISK["usd"], RISK["contract"] = st.get("risk_usd"), st.get("contract", 100.0)
    if poll_commands(st):
        save_state(st, push)
    feed = Feed()
    print(f"history: {len(feed.df)} M1 bars {feed.df.time.min()} .. {feed.df.time.max()}", flush=True)
    while True:
        now = datetime.now(timezone.utc)
        if (now.hour, now.minute) >= (hh, mm):
            break
        try:
            if poll_commands(st):
                save_state(st, push)
            df = feed.refresh()
            D = build(df[df.time >= df.time.max() - pd.Timedelta(days=HIST_DAYS)])
            nt = now_chart_min()
            d = nt // 1440
            new = [(i, t) for i, t in events(D, d, nt) if i not in st["sent"]]
            for i, t in new:
                if send(t):
                    st["sent"].append(i)
            if new:
                save_state(st, push)
        except Exception as e:
            print(f"loop error: {type(e).__name__}: {e}", flush=True)
        time.sleep(max(5, 65 - time.time() % 60))  # ~5 s after each minute closes
    save_state(st, push)


def wait_mode(push):
    """Between sessions: answer Telegram commands every ~20 s until the next weekday 06:40 UTC (max 5h45),
    then tell the workflow whether the morning session is due (GITHUB_OUTPUT next=morning|wait)."""
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    t = now.replace(hour=6, minute=40, second=0, microsecond=0)
    if now >= t:
        t += dt.timedelta(days=1)
    while t.weekday() >= 5:
        t += dt.timedelta(days=1)
    secs, cap = (t - now).total_seconds(), 345 * 60
    end = time.time() + max(0, min(secs, cap))
    print(f"next morning session {t:%a %Y-%m-%d %H:%M} UTC; answering commands until then (max 5h45)", flush=True)
    st = load_state()
    while time.time() < end:
        try:
            if poll_commands(st):
                save_state(st, push)
        except Exception as e:
            print(f"wait loop error: {type(e).__name__}: {e}", flush=True)
        time.sleep(max(1, min(20, end - time.time())))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        open(out, "a").write(f"next={'morning' if secs <= cap else 'wait'}\n")


def replay(day, step):
    """Walk a past day minute by minute on the cTrader CSV and print messages in order;
    then check the live engine ends where the backtest does."""
    df = pd.read_csv(os.path.join(ROOT, "data/candles/XAUUSD_M1.csv.gz"),
                     usecols=["time", "open", "high", "low", "close"], parse_dates=["time"])
    d = R.dnum(day)
    end = pd.Timestamp(day) + pd.Timedelta(minutes=DAY_END + 10 - OFF)
    df = df[(df.time >= pd.Timestamp(day) - pd.Timedelta(days=HIST_DAYS)) & (df.time < end)]
    global LEDGER
    LEDGER = os.path.join("/tmp", "replay_ledger.csv")
    sent = set()
    for m in range(7 * 60, DAY_END + 3, step):
        cut = pd.Timestamp(day) + pd.Timedelta(minutes=m - OFF)
        D = build(df[df.time < cut])
        for i, t in events(D, d, d * 1440 + m):
            if i not in sent:
                sent.add(i)
                print(f"[sent at {hm(d * 1440 + m)}]\n{t}\n", flush=True)
    Dfull = build(df)
    bt = RP.day_trades(Dfull, d, HIS)
    print("backtest HIS:", [(side_s(x["side"]), round(x["entry"], 2), x["why"]) for x in bt])
    bf = RP.day_trades(Dfull, d, FILT)
    print("backtest FILTER:", [(side_s(x["side"]), round(x["entry"], 2), x["why"]) for x in bf])


def selftest():
    feed = Feed()
    df = feed.df
    print(f"feed ok: {len(df)} bars, last {df.time.max()} close {df.close.iloc[-1]:.2f}")
    D = build(df)
    nt = now_chart_min()
    for i, t in events(D, nt // 1440, nt):
        print(f"[{i}]\n{t}\n")
    send(f"GOLD paper bot online. Feed last bar {df.time.max():%Y-%m-%d %H:%M} UTC, price {df.close.iloc[-1]:.2f}.\n"
         f"Daily: morning read at 08:00 chart (07:00 UTC), FILTER and HIS signals 08:00-17:00 chart, "
         f"summary after 17:00 chart. Paper only, no orders.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", default="16:10")
    ap.add_argument("--replay")
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--push", action="store_true", help="commit state/ledger to main (CI)")
    ap.add_argument("--wait", action="store_true", help="between sessions: answer commands until the next morning")
    a = ap.parse_args()
    if a.wait:
        wait_mode(a.push)
    elif a.replay:
        replay(a.replay, a.step)
    elif a.selftest:
        selftest()
    else:
        live(a.until, a.push)
