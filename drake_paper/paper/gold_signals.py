#!/usr/bin/env python3
"""Drake gold signals and optional cTrader execution.

DRAKE_TRADE=1 selects cTrader execution and reporting only. Paper entries, outcomes,
charts and summaries stay disabled even if the broker connection is unavailable.
Without it, the two simulation tracks below remain available for research/replay.

Two tracks, both the frozen rules from the backtest (tools/replicate.py):
  FILTER  our lead: his 50%-leg entry, first trade only, and only in the direction of the
          07:00 H1 structure break (mss07). 1:1 and 1:2 targets tracked side by side.
  HIS     his full method (replica v2): up to 4 attempts, each sized to recover prior losses
          plus 1 unit, stop at the first win.

Pre-fill alerts: as soon as a 50% setup is armed (the next minute touching its level would fill it),
the bot sends SETUP READY with the limit entry, SL, TP and lot, an UPDATE when the leg extends and the
level moves 0.5 pt or more, and a CANCEL if it stops being valid without filling. Checked every minute,
~5 s after each M1 candle closes.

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
# First order of the day only in the direction of the last CLOSED 1H candle (Drake did this on 28/38
# trades; study drake_v2_flip: 2022-24 -134 vs -157 units, 2025-26 +112 vs +24, red days 42/19 vs 44/23).
# Re-entries after a loss take either side, as before. DRAKE_FIRST_BIAS=none restores both-sides.
HIS = dict(RP.REPLICA, bias_first=os.environ.get("DRAKE_FIRST_BIAS", "lastH1"))


def first_ok(D, d, side, t, p=None):
    p = HIS if p is None else p
    b = p.get("bias_first", "none")
    return b == "none" or RP.bias_ok(D, d, side, dict(p, bias=b), t)
FILT = dict(RP.REPLICA, max_att=1, bias="mss07")
BRANCH = os.environ.get("PAPER_BRANCH", "main")  # branch the state/ledger commits go to
STATE = os.path.join(HERE, "state.json")
LEDGER = os.path.join(HERE, "ledger.csv")
FEED_NAME = "not connected"
HIST_DAYS = 25
DAY_END = HIS["day_end"]  # 17:00 chart
BROKER_REPORTING_VERSION = 2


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


def broker_mode():
    """Execution intent, independent of whether the executor connected successfully."""
    return os.environ.get('DRAKE_TRADE') == '1'


def send(text, buttons=None):
    """buttons: rows of (label, command) -> tappable buttons that send that command back to the bot."""
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    print("-" * 60 + "\n" + text + ("".join(f"  [{l}]" for row in buttons or [] for l, _ in row)), flush=True)
    if not token or not chat:
        return True
    q = {"chat_id": chat, "text": text, "disable_web_page_preview": "true"}
    if buttons:
        q["reply_markup"] = json.dumps({"inline_keyboard": [[{"text": l, "callback_data": d[:64]} for l, d in row]
                                                            for row in buttons]})
    body = urllib.parse.urlencode(q).encode()
    for i in range(3):
        try:
            with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body, timeout=20) as r:
                if json.loads(r.read()).get("ok"):
                    return True
        except Exception as e:  # never print the URL: it holds the token
            print(f"telegram send failed: {type(e).__name__} {getattr(e, 'code', '')}", flush=True)
        time.sleep(3 * (i + 1))
    return False


def send_photo(png, caption):
    """Telegram sendPhoto (multipart). Returns True on success; never prints the URL (it holds the token)."""
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    print("-" * 60 + "\n[chart] " + caption, flush=True)
    if not token or not chat:
        return True
    b = "----drk" + str(int(time.time() * 1000))
    parts = []
    for k, v in (("chat_id", chat), ("caption", caption[:1024])):
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="photo"; filename="trade.png"\r\n'
                 f'Content-Type: image/png\r\n\r\n'.encode() + png + b"\r\n")
    body = b"".join(parts) + f"--{b}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendPhoto", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    for i in range(2):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if json.loads(r.read()).get("ok"):
                    return True
        except Exception as e:
            print(f"telegram photo failed: {type(e).__name__} {getattr(e, 'code', '')}", flush=True)
        time.sleep(3)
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
    r = tg_api("getUpdates", {"offset": st.get("tg_offset", 0), "timeout": 0,
                              "allowed_updates": '["message","callback_query"]'})
    if not r or not r.get("ok") or not r.get("result"):
        return False
    for u in r["result"]:
        st["tg_offset"] = u["update_id"] + 1
        cq = u.get("callback_query")
        if cq:  # a tapped button: its data is the command to run
            tg_api("answerCallbackQuery", {"callback_query_id": cq["id"]})
            m = dict(cq.get("message") or {}, text=cq.get("data") or "")
        else:
            m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id")) != owner:
            continue
        raw = (m.get("text") or "").strip()
        if EXEC is not None:
            try:
                rep = EXEC.command(raw.replace("$", ""), st.get("risk_usd"))
            except Exception as e:
                rep = f"Account command failed: {type(e).__name__}: {str(e)[:200]}"
            if rep is not None:
                send(*rep) if isinstance(rep, tuple) else send(rep)
                continue
        parts = raw.lower().replace("$", "").split()
        if not parts:
            continue
        cmd, arg = parts[0].split("@")[0], (parts[1] if len(parts) > 1 else None)
        if cmd in ("/risk", "risk"):
            if arg in ("off", "0"):
                st["risk_usd"] = None
                send("Default broker risk cleared; accounts without their own risk cannot open orders."
                     if broker_mode() else "Risk cleared: alerts show units only.")
            elif arg:
                try:
                    v = float(arg)
                    assert 0 < v <= 100000
                    st["risk_usd"] = v
                    send(f"Default cTrader risk set: ${v:g} per unit. Recovery sizing uses actual broker losses, subject to each account's maxlot."
                         if broker_mode() else
                         f"Risk set: ${v:g} per trade (1 unit). New alerts show the lot size.\n"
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
            send(("Drake cTrader bot. Trades, fills and results are reported from cTrader only.\n"
                  if broker_mode() else "Drake gold paper bot.\n")
                 + "/risk 50 - set $50 per unit\n/risk - show the setting\n"
                 + ("/risk off - clear default broker risk\n" if broker_mode() else "/risk off - units only\n")
                 + "/contract 100 - oz per lot (IC Markets gold 100)\n"
                 "Commands are read while a session runs (06:40-16:10 UTC, Mon-Fri)."
                 + ("\n\n" + __import__("ic_trader").HELP if EXEC is not None else ""))
    RISK["usd"], RISK["contract"] = st.get("risk_usd"), st.get("contract", 100.0)
    return True

# ------------------------------------------------------------------ IC Markets execution (optional)
EXEC = None  # ic_trader.Executor when DRAKE_TRADE=1 and the cTrader client is importable


def start_exec():
    global EXEC
    if os.environ.get("DRAKE_TRADE") != "1" or EXEC is not None:
        return
    try:
        import ic_trader
        EXEC = ic_trader.Executor(send, photo=send_photo)
        print(f"trading on: {len(EXEC.accounts())} account(s) configured", flush=True)
    except Exception as e:
        print(f"trading OFF (executor unavailable: {type(e).__name__}: {e})", flush=True)
        EXEC = None


def setups_now(D, d, now_t, first, model_trades=None):
    """For the account executor: nearest armed leg per side, inside the entry window (first entry by 12:00
    chart, re-entries by 17:00), skipping a level price has already passed."""
    trades = live_trades(D,d,HIS,now_t) if model_trades is None else model_trades
    if trades and (trades[-1]['status']=='open' or trades[-1]['r']>0 or len(trades)>=HIS['max_att']):
        return []
    # Eligibility follows the model attempt; recovery money still uses actual broker losses.
    first = not trades
    base = d * 1440
    # now_t is the minute now forming: an order placed now can fill in it, so it must be inside the window
    if now_t < base + HIS["ws"] or now_t >= base + (HIS.get("we_first", HIS["we"]) if first else HIS["we"]):
        return []
    px = D.c[-1]
    best = {}
    legs = [s for s in armed_legs(D, d, HIS) if (px - s["entry"]) * s["side"] > 0.05  # not already through
            and (not first or first_ok(D, d, s["side"], now_t))]  # first order: with the last closed 1H candle
    for s in legs:
        k = s["side"]
        if k not in best or abs(s["entry"] - px) < abs(best[k]["entry"] - px):
            best[k] = s
    # a fast move through several close levels fills the BIGGER leg in the model (same-minute tie rule):
    # prefer a bigger leg whose level is at most DEEP_PT beyond the nearest one
    for k, n in list(best.items()):
        for s in legs:
            if s["side"] == k and s["leg"] > best[k]["leg"] and 0 < (n["entry"] - s["entry"]) * k <= DEEP_PT:
                best[k] = s
    return list(best.values())


DEEP_PT = float(os.environ.get("DRAKE_DEEP_PT", "0"))


class ICFeed:
    """M1 from IC Markets cTrader (the backtest's own price source), via the executor's connection."""
    def __init__(self):
        now = int(time.time())
        self.df = EXEC.m1(now - HIST_DAYS * 86400, now)
        if self.df is None or len(self.df) < 1000:
            raise RuntimeError("IC feed: no data")

    def refresh(self):
        now = int(time.time())
        new = EXEC.m1(now - 20 * 60, now)
        df = pd.concat([self.df, new])
        self.df = df.drop_duplicates("time", keep="last").sort_values("time").reset_index(drop=True)
        return self.df


class LiveFeed:
    """Retry a temporarily unavailable IC connection without ever trading Deriv candles."""
    def __init__(self):
        self.feed = None
        self.ic = False
        self.next_retry = 0.0
        self.reported_failure = False

    def refresh(self):
        enabled = EXEC is not None and any(a.get("on") for a in EXEC.accounts().values())
        if enabled and not self.ic and time.monotonic() >= self.next_retry:
            self.next_retry = time.monotonic() + 60
            try:
                self.feed = ICFeed()
                self.ic = True
                if self.reported_failure:
                    send("IC Markets price feed restored. cTrader execution checks have resumed."
                         if broker_mode() else "IC Markets price feed restored. Broker execution checks have resumed; paper results remain separate.")
                self.reported_failure = False
            except Exception as exc:
                print(f"IC feed unavailable: {type(exc).__name__}; retrying within 60 seconds", flush=True)
                if not self.reported_failure:
                    send("IC Markets price feed unavailable. New broker entries are paused while reconnection is retried. "
                         + ("Paper trading is disabled." if broker_mode() else
                            "Any Deriv alerts are PAPER simulations, not cTrader fills."))
                    self.reported_failure = True
        if broker_mode() and not self.ic:
            if not self.reported_failure:
                send('cTrader execution unavailable: no connected, enabled account. '
                     'No new orders can be submitted. Paper trading is disabled.')
                self.reported_failure=True
            raise RuntimeError('IC execution feed unavailable; paper fallback disabled')
        if self.feed is None:
            self.feed = Feed()
        try:
            return self.feed.refresh()
        except Exception:
            if self.ic:
                self.ic = False
                self.feed = None
                self.next_retry = 0.0
            raise


def send_event(D, d, now_t, memo, event_id, text):
    """Paper charts are independent of broker order acceptance; all captions say PAPER."""
    if broker_mode():
        return False
    import re
    ds = RP.tstr(d * 1440)[:10]
    spec, pending_chart, close = None, False, False
    match = re.fullmatch(re.escape(ds) + r"-S(-?1)-[0-9]+", event_id)
    if match:
        row = memo.get(ds, {}).get(match[1])
        if row:
            spec = dict(row, side=int(match[1]))
            pending_chart = True
    else:
        match = re.fullmatch(re.escape(ds) + r"-H-([0-9]+)-(entry|exit)", event_id)
        if match:
            trades = live_trades(D, d, HIS, now_t)
            spec = next((t for t in trades if t["att"] == int(match[1])), None)
            close = match[2] == "exit"
        elif event_id == ds + "-F-entry" or event_id.startswith(ds + "-F-exit-"):
            params = dict(FILT, tp_r=2.0) if event_id.endswith("1:2") else FILT
            trades = live_trades(D, d, params, now_t)
            spec = trades[0] if trades else None
            close = "-exit-" in event_id
    if spec is not None:
        caption = text + "\nPAPER simulation; not a confirmed cTrader order or result."
        try:
            import chart
            exit_px = None
            if close:
                if spec.get("why") in ("tp", "sl"):
                    exit_px = spec[spec["why"]]
                elif spec.get("t_exit") is not None:
                    index = min(max(int(np.searchsorted(D.t, spec["t_exit"] - 1)), 0), len(D.c) - 1)
                    exit_px = float(D.c[index])
            png = chart.trade_png(D, spec["side"], spec["entry"], spec["sl"], spec["tp"],
                                  spec.get("t", now_t), spec.get("t_exit") if close else None,
                                  exit_px,
                                  title="XAUUSD 3m | PAPER | " + ("SETUP" if pending_chart else "EXIT" if close else "FILL"),
                                  subtitle=f"{FEED_NAME} candles | Chart clock UTC+1 | Simulation only", pending=pending_chart)
            if png is not None and send_photo(png, caption):
                return True
        except Exception as exc:
            print(f"paper chart failed: {type(exc).__name__}", flush=True)
        return send(caption)
    return send(text)


# ------------------------------------------------------------------ feed
def deriv_m1(start, end):
    """Closed M1 candles of frxXAUUSD for UTC epoch seconds [start, end). Same public
    endpoint as the live bot (slk/deriv.py); it returns at most 1000 candles per request."""
    import websocket
    ws = websocket.create_connection("wss://api.derivws.com/trading/v1/options/ws/public", timeout=30)
    rows, rid = [], 0
    start = int(start) // 60 * 60  # Deriv cuts the first candle at `start`: ask on a minute boundary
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
            rows += [c for c in r.get("candles", []) if s <= int(c["epoch"]) < e and int(c["epoch"]) % 60 == 0]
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
        df = pd.concat([self.df, new])
        df = df[df.time.dt.second == 0]  # never keep a partial (off-minute) candle
        self.df = df.drop_duplicates("time", keep="last").sort_values("time").reset_index(drop=True)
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
        if not out and not first_ok(D, d, s["side"], s["t"], p):
            continue
        r, why, tx = RP.resolve(D, s, d, p)
        if np.isnan(r):  # filled on the last closed bar: no bar after it yet -> open
            out.append(dict(s, r=0.0, why="open", t_exit=None, att=len(out) + 1, status="open"))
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


def model_day_stop(st,d,trades,authoritative=True):
    """A model win ends new entries for this chart day, independently of broker P&L."""
    days=st.setdefault('model_day_stops',{})
    key=RP.tstr(d*1440)[:10]
    winner=next((tr for tr in trades if tr['status']=='closed' and tr['r']>0),None)
    exhausted=bool(trades and len(trades)>=HIS['max_att'] and trades[-1]['status']=='closed')
    if authoritative and (winner or exhausted) and key not in days:
        last=winner or trades[-1]
        days[key]={'reason':'model first win' if winner else 'model attempts used','source':'IC Markets',
                   'attempt':last['att'],'closed_at':last.get('t_exit')}
    for old in sorted(days)[:-7]:days.pop(old)
    return days.get(key,{}).get('reason')


# ------------------------------------------------------------------ pre-fill setups
def armed_legs(D, d, p):
    """Replays day_signals_ma's leg bookkeeping up to the last closed bar and returns the legs that are
    armed right now: if the NEXT minute touches their 50% level, the backtest fills them there.
    Each: dict(side, entry, sl, tp, A, B, tA, tB, leg)."""
    base = d * 1440
    i0 = np.searchsorted(D.t, base + p["scan_from"])
    i1 = min(len(D.t), np.searchsorted(D.t, base + p["we"]))
    if i1 - i0 < 30:
        return []
    t, h, l = D.t, D.h, D.l
    W = p.get("wpre", 60)
    atr = D.D.atr.get(d, np.nan)
    minleg = max(p["minleg"], p["minleg_atr"] * atr if not np.isnan(atr) else 0)
    maxleg = p["maxleg"] if p["maxleg"] else 1e9
    f = p["f"]
    act = {1: [], -1: []}
    for i in range(i0, i1):
        hi, lo, ti = h[i], l[i], t[i]
        for side in (-1, 1):
            keep = []
            for leg in act[side]:
                A, tA, B, tB, iB = leg
                if side == -1:
                    if hi > A:
                        continue
                    mid = B + f * (A - B)
                    if iB < i and hi >= mid and minleg <= A - B <= maxleg and (tB - tA) <= p["maxdur"]:
                        leg[4] = 10 ** 12
                    if lo < B:
                        leg[2], leg[3], leg[4] = lo, ti, i
                else:
                    if lo < A:
                        continue
                    mid = B - f * (B - A)
                    if iB < i and lo <= mid and minleg <= B - A <= maxleg and (tB - tA) <= p["maxdur"]:
                        leg[4] = 10 ** 12
                    if hi > B:
                        leg[2], leg[3], leg[4] = hi, ti, i
                if ti - tA <= p["maxdur"] + 60:
                    keep.append(leg)
            act[side] = keep
        k0 = np.searchsorted(t, ti - W)
        if hi >= h[k0:i + 1].max():
            act[-1].append([hi, ti, lo, ti, i])
        if lo <= l[k0:i + 1].min():
            act[1].append([lo, ti, hi, ti, i])
    out = []
    for side in (-1, 1):
        for A, tA, B, tB, iB in act[side]:
            size = (A - B) * -side
            if iB >= 10 ** 12 or not (minleg <= size <= maxleg) or (tB - tA) > p["maxdur"]:
                continue
            mid = B + f * (A - B)
            s = dict(side=side, entry=mid, sl=A - side * p["buf"], A=A, B=B, tA=int(tA), tB=int(tB), leg=size)
            s["tp"] = mid + side * p["tp_r"] * abs(mid - s["sl"])
            if p.get("sbmin") and RP.extreme_age(D, s) < p["sbmin"]:
                continue
            out.append(s)
    return out


def pending(D, d, p, now_t, trs):
    """Setups the track would take on the next minute, nearest entry per side; [] if the day is done,
    a trade is open, or the entry window is closed. trs = live_trades(D, d, p, now_t)."""
    base = d * 1440
    if trs and (trs[-1]["status"] == "open" or trs[-1]["r"] > 0 or len(trs) >= p["max_att"]):
        return []
    if now_t + 1 >= base + (p.get("we_first", p["we"]) if not trs else p["we"]) or now_t + 1 < base + p["ws"]:
        return []
    px = D.c[-1]
    best = {}
    for s in armed_legs(D, d, p):
        if not RP.bias_ok(D, d, s["side"], p, now_t + 1):
            continue
        if not trs and not first_ok(D, d, s["side"], now_t + 1, p):
            continue
        k = s["side"]
        if k not in best or abs(s["entry"] - px) < abs(best[k]["entry"] - px):
            best[k] = s
    return list(best.values())


def setup_events(D, d, now_t, h, f1, memo):
    """SETUP / UPDATE / CANCEL messages. memo (persisted) holds what was last announced per side."""
    ev = []
    ds = RP.tstr(d * 1440)[:10]
    memo = memo.setdefault(ds, {})
    hp = {s["side"]: s for s in pending(D, d, HIS, now_t, h)}
    fp = {s["side"]: s for s in pending(D, d, FILT, now_t, f1)}
    att = len(h) + 1
    for side in (-1, 1):
        k = str(side)
        s = hp.get(side) or fp.get(side)
        last = memo.get(k)
        if s is None:
            if last and not last.get("gone"):
                filled = any(tr["side"] == side and tr["t"] >= last.get("t", 0) for tr in h + f1)
                last["gone"] = 1
                if not filled:
                    n = last["n"]
                    ev.append((f"{ds}-S{k}-{n}-cancel", (
                        f"CANCEL (PAPER) {side_s(side)} LIMIT {last['entry']:.2f} (setup {n})\n"
                        f"Not filled and no longer valid ({hm(now_t)}). Delete the order.")))
            continue
        trk = ("H" if side in hp else "") + ("F" if side in fp else "")
        if (last and not last.get("gone") and abs(last["A"] - s["A"]) < 0.01 and abs(last["entry"] - s["entry"]) < 0.5
                and last.get("trk") == trk):
            continue
        n = (last["n"] + 1) if last else 1
        upd = last and not last.get("gone")
        memo[k] = dict(entry=float(s["entry"]), A=float(s["A"]), n=n, trk=trk, t=int(now_t), sl=float(s["sl"]), tp=float(s["tp"]))
        tracks = []
        if side in hp:
            u = his_stakes(h)
            L = sum(x * -tr["r"] for x, tr in zip(u, h) if tr["r"] <= 0)
            risk = abs(s["entry"] - s["sl"])
            units = (L + 1.0) / max((risk - COST) / risk, 0.05)
            tracks.append(f"HIS attempt {att}/4, size {units:.2f} units" + lot_line(units, s["entry"], s["sl"]))
        if side in fp:
            tracks.append(f"FILTER trade (1 unit, alt TP 1:2 {s['entry'] + side * 2 * abs(s['entry'] - s['sl']):.2f})"
                          + lot_line(1.0, s["entry"], s["sl"]))
        near = "\nPrice is already at/through the entry: it fills at market now." if (D.c[-1] - s["entry"]) * side <= 0 else ""
        ev.append((f"{ds}-S{k}-{n}", (
            f"{'UPDATE (replaces setup ' + str(n - 1) + ')' if upd else 'SETUP READY'} | {side_s(side)} LIMIT XAUUSD (paper)\n"
            f"Entry {s['entry']:.2f}  SL {s['sl']:.2f} ({abs(s['entry'] - s['sl']):.1f} pt)  TP {s['tp']:.2f}\n"
            f"Leg {s['A']:.2f} -> {s['B']:.2f}; price now {D.c[-1]:.2f}; as of {hm(now_t)}\n"
            + "\n".join(tracks) + near
            + "\nPlace as a limit order; you'll get a CANCEL if it stops being valid.")))
    return ev


def events(D, d, now_t, memo=None):
    """All messages that are due for chart day d as of chart minute now_t: list of (id, text)."""
    if broker_mode():
        return []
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
            f"Simulation only. Prices: {FEED_NAME}. Broker fills and results are reported separately.")))
    mm = (memo or {}).get(ds, {})

    def differs(tr):
        a = mm.get(str(tr["side"]))
        if not a or a.get("t", 10 ** 12) > tr["t"] or abs(a["entry"] - tr["entry"]) <= 0.5:
            return ""
        return (f"\nNote: the alerted limit was {a['entry']:.2f} (SL {a['sl']:.2f}, TP {a['tp']:.2f}); a nearby leg"
                f" filled first in the backtest. If your order at {a['entry']:.2f} filled, keep ITS SL/TP.")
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
            + lot_line(1.0, t["entry"], t["sl"]) + differs(t))))
        for tag, x in (("1:1", t), ("1:2", f2)):
            if x["status"] == "closed":
                res = {"tp": "TARGET HIT", "sl": "STOPPED", "time": "closed at 17:00"}[x["why"]]
                ev.append((f"{ds}-F-exit-{tag}", (
                    f"FILTER {tag} (PAPER) | {res} {x['r']:+.2f}R (after costs)\n{side_s(x['side'])} from {x['entry']:.2f}, "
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
            + lot_line(s, tr["entry"], tr["sl"]) + differs(tr))))
        if tr["status"] == "closed":
            res = {"tp": "WIN", "sl": "LOSS", "time": "closed at 17:00"}[tr["why"]]
            ev.append((f"{ds}-H-{a}-exit", (
                f"HIS attempt {a} (PAPER) | {res} {tr['r']:+.2f}R x {s:.2f}u = {tr['r'] * s:+.2f} units\n"
                f"exit candle {hm(tr['t_exit'] - 1)}" + ("\nRe-entry allowed on the next setup." if tr["r"] <= 0 and a < 4 else ""))))
    if memo is not None:
        ev += setup_events(D, d, now_t, h, f1, memo)
    if now_t >= base + DAY_END + 2:
        ev.append((f"{ds}-summary", summary(ds, f1, d, D, now_t, h, st)))
    return ev


def _database():
    """Use PostgreSQL for durable paper state; keep replay's /tmp ledger isolated."""
    if not os.environ.get("DATABASE_URL") or os.path.abspath(LEDGER).startswith("/tmp/"):
        return None
    from slk import db, recovery
    global _DB_READY
    if not _DB_READY:
        for statement in recovery.DRAKE_SCHEMA:
            db.execute(statement)
        _DB_READY = True
    return db


_DB_READY = False
LEDGER_COLS = ("day", "filter_dir", "filt_side", "filt_r_1to1", "filt_r_1to2", "his_attempts", "his_units")


def load_ledger():
    db = _database()
    if db:
        rows = db.query("SELECT day,filter_dir,filt_side,filt_r_1to1,filt_r_1to2,his_attempts,his_units "
                        "FROM drake_paper_ledger ORDER BY day")
        if rows:
            return pd.DataFrame(rows, columns=LEDGER_COLS)
    if os.path.exists(LEDGER):
        frame = pd.read_csv(LEDGER)
        if db and not frame.empty:
            save_ledger(frame, db)
        return frame
    return pd.DataFrame(columns=LEDGER_COLS)


def save_ledger(frame, db=None):
    db = db if db is not None else _database()
    frame.to_csv(LEDGER, index=False)
    if not db:
        return
    sql = ("INSERT INTO drake_paper_ledger "
           "(day,filter_dir,filt_side,filt_r_1to1,filt_r_1to2,his_attempts,his_units) "
           "VALUES (%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE "
           "filter_dir=VALUES(filter_dir),filt_side=VALUES(filt_side),"
           "filt_r_1to1=VALUES(filt_r_1to1),filt_r_1to2=VALUES(filt_r_1to2),"
           "his_attempts=VALUES(his_attempts),his_units=VALUES(his_units)")
    for row in frame.to_dict("records"):
        vals = []
        for key in LEDGER_COLS:
            value = row.get(key)
            vals.append(None if pd.isna(value) else value)
        db.execute(sql, vals)


def save_state_db(state):
    db = _database()
    if not db:
        return
    payload = json.dumps(state, separators=(",", ":"))
    db.execute("INSERT INTO drake_paper_state (id,payload,updated_at) VALUES (1,%s,CURRENT_TIMESTAMP) "
               "ON DUPLICATE KEY UPDATE payload=VALUES(payload),updated_at=CURRENT_TIMESTAMP", (payload,))


def summary(ds, f1, d, D, now_t, h, st):
    f2 = live_trades(D, d, dict(FILT, tp_r=2.0), now_t) if f1 else []
    fr1 = f1[0]["r"] if f1 else None
    fr2 = f2[0]["r"] if f2 else None
    hu = float(sum(tr["r"] * s for tr, s in zip(h, st))) if h else 0.0
    row = dict(day=ds, filter_dir=int(D.D.loc[d]["mss07"]) if d in D.D.index else 0,
               filt_side=f1[0]["side"] if f1 else 0, filt_r_1to1=fr1, filt_r_1to2=fr2,
               his_attempts=len(h), his_units=round(hu, 3))
    L = load_ledger()
    L = pd.concat([L[L.day != ds], pd.DataFrame([row])]).sort_values("day")
    save_ledger(L)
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
    db = _database()
    if db:
        rows = db.query("SELECT payload FROM drake_paper_state WHERE id=1")
        if rows:
            return json.loads(rows[0]["payload"])
    state = json.load(open(STATE)) if os.path.exists(STATE) else {"sent": []}
    if db:
        save_state_db(state)  # one-time import of the Git-backed paper state
    return state


def save_state(st, push):
    st["sent"] = st["sent"][-400:]
    save_state_db(st)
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


def broker_without_feed(st,push):
    """Keep broker protection/reporting active during a candle outage, with entries disabled."""
    if EXEC is None:
        return
    before=json.dumps(st.get('exec_seen',{}),sort_keys=True)
    EXEC.bind(st.setdefault('exec_seen',{}))
    nt=now_chart_min();d=nt//1440
    stop=model_day_stop(st,d,[],authoritative=False)
    EXEC.step(None,d,nt,lambda *a,**kw:[],st.get('risk_usd'),OFF,
              entries_allowed=False,model_stop=stop)
    if json.dumps(st['exec_seen'],sort_keys=True)!=before:
        save_state(st,push)


# ------------------------------------------------------------------ modes
def live(until_utc, push):
    hh, mm = map(int, until_utc.split(":"))
    st = load_state()
    if broker_mode():
        print('Drake reporting mode: cTrader only; paper trade notifications disabled',flush=True)
        if st.get('reporting_mode') != 'ctrader' or st.get('broker_reporting_version') != BROKER_REPORTING_VERSION:
            st.update(reporting_mode='ctrader',broker_reporting_version=BROKER_REPORTING_VERSION)
            save_state(st,push)
    RISK["usd"], RISK["contract"] = st.get("risk_usd"), st.get("contract", 100.0)
    start_exec()
    if poll_commands(st):
        save_state(st, push)
    global FEED_NAME
    feed = LiveFeed()
    while True:
        now = datetime.now(timezone.utc)
        if (now.hour, now.minute) >= (hh, mm):
            break
        try:
            if poll_commands(st):
                save_state(st, push)
            start_exec()  # reconnect after a transient settings/credential failure
            try:
                df = feed.refresh()
            except Exception:
                if broker_mode():broker_without_feed(st,push)
                raise
            FEED_NAME = "IC Markets" if feed.ic else "Deriv"
            D = build(df[df.time >= df.time.max() - pd.Timedelta(days=HIST_DAYS)])
            nt = now_chart_min()
            d = nt // 1440
            if EXEC is not None:
                before = json.dumps(st.get("exec_seen", {}), sort_keys=True)
                before_stops = json.dumps(st.get('model_day_stops',{}),sort_keys=True)
                EXEC.bind(st.setdefault("exec_seen", {}))
                latest = pd.Timestamp(df.time.max())
                fresh = latest >= pd.Timestamp(now).tz_localize(None).floor("min") - pd.Timedelta(minutes=2)
                model_trades=[];model_ready=False
                if feed.ic and fresh:
                    try:model_trades=live_trades(D,d,HIS,nt);model_ready=True
                    except Exception as exc:print('Model session check unavailable: '+type(exc).__name__,flush=True)
                model_stop=model_day_stop(st,d,model_trades,authoritative=model_ready)
                active_model=next((tr for tr in model_trades if tr['status']=='open'),None)
                plans=lambda data,day,clock,first:setups_now(data,day,clock,first,model_trades=model_trades)
                EXEC.step(D if feed.ic else None, d, nt, plans, st.get("risk_usd"), OFF,
                          entries_allowed=feed.ic and fresh and model_ready,model_stop=model_stop,
                          model_open=active_model,model_attempt=len(model_trades)+1)
                if json.dumps(st["exec_seen"], sort_keys=True) != before or json.dumps(st.get('model_day_stops',{}),sort_keys=True)!=before_stops:
                    save_state(st, push)
            if not broker_mode():
                memo = st.setdefault("setups", {})
                for k in [k for k in memo if k < RP.tstr((d - 3) * 1440)[:10]]:
                    memo.pop(k)
                new = [(i, t) for i, t in events(D, d, nt, memo) if i not in st["sent"]]
                for i, t in new:
                    if send_event(D, d, nt, memo, i, t):
                        st["sent"].append(i)
                if new:
                    save_state(st, push)
        except Exception as e:
            print(f"loop error: {type(e).__name__}: {e}", flush=True)
        time.sleep(max(5, 65 - time.time() % 60))  # ~5 s after each minute closes
    save_state(st, push)
    if EXEC is not None:
        EXEC.close_all()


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
    start_exec()
    while time.time() < end:
        try:
            if poll_commands(st):
                save_state(st, push)
        except Exception as e:
            print(f"wait loop error: {type(e).__name__}: {e}", flush=True)
        time.sleep(max(1, min(20, end - time.time())))
    if EXEC is not None:
        EXEC.close_all()
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        open(out, "a").write(f"next={'morning' if secs <= cap else 'wait'}\n")


def replay(day, step):
    """Walk a past day minute by minute on the cTrader CSV and print messages in order;
    then check the live engine ends where the backtest does."""
    if os.environ.get("REPLAY_FEED") == "deriv":
        t0 = int(pd.Timestamp(day).timestamp())
        df = deriv_m1(t0 - HIST_DAYS * 86400, min(t0 + 86400, int(time.time())))
    else:
        df = pd.read_csv(os.path.join(ROOT, "data/candles/XAUUSD_M1.csv.gz"),
                         usecols=["time", "open", "high", "low", "close"], parse_dates=["time"])
    d = R.dnum(day)
    end = pd.Timestamp(day) + pd.Timedelta(minutes=DAY_END + 10 - OFF)
    df = df[(df.time >= pd.Timestamp(day) - pd.Timedelta(days=HIST_DAYS)) & (df.time < end)]
    global LEDGER
    LEDGER = os.path.join("/tmp", "replay_ledger.csv")
    sent, memo, log = set(), {}, []
    for m in range(7 * 60, DAY_END + 3, step):
        cut = pd.Timestamp(day) + pd.Timedelta(minutes=m - OFF)
        D = build(df[df.time < cut])
        for i, t in events(D, d, d * 1440 + m, memo):
            if i not in sent:
                sent.add(i)
                log.append((m, i, t))
                print(f"[sent at {hm(d * 1440 + m)}]\n{t}\n", flush=True)
    # lead time: for every fill, the last setup alert at that entry price sent before it
    import re
    for m, i, t in log:
        if "-entry" not in i:
            continue
        e = float(re.search(r"Entry (\d+\.\d+)", t).group(1))
        tf = int(re.search(r"Filled (\d+):(\d+)", t).group(1)) * 60 + int(re.search(r"Filled (\d+):(\d+)", t).group(2))
        sd = "BUY" if "| BUY" in t else "SELL"
        pre = [mm for mm, ii, tt in log if "-S" in ii and "cancel" not in ii and mm <= tf and f"{sd} LIMIT" in tt
               and abs(float(re.search(r"Entry (\d+\.\d+)", tt).group(1)) - e) <= 0.5]
        print(f"LEAD {i}: fill {tf // 60:02d}:{tf % 60:02d} entry {e:.2f} -> "
              + (f"setup alert {tf - min(pre)} min before (first sent {min(pre) // 60:02d}:{min(pre) % 60:02d})" if pre else "NO prior setup alert"))
    print(f"messages: {sum('-S' in i for _, i, _ in log)} setup/update/cancel, {len(log)} total")
    Dfull = build(df)
    bt = RP.day_trades(Dfull, d, HIS)
    print("backtest HIS:", [(side_s(x["side"]), round(x["entry"], 2), x["why"]) for x in bt])
    bf = RP.day_trades(Dfull, d, FILT)
    print("backtest FILTER:", [(side_s(x["side"]), round(x["entry"], 2), x["why"]) for x in bf])


def selftest():
    if broker_mode():
        start_exec()
        try:
            if EXEC is None:raise RuntimeError('cTrader executor unavailable')
            df=LiveFeed().refresh()
            send(f"Drake cTrader connection verified. Latest IC Markets bar {df.time.max():%Y-%m-%d %H:%M} UTC. "
                 "Connection test only; no order submitted. Paper trading is disabled.")
        except Exception as exc:
            send(f"Drake cTrader connection unavailable ({type(exc).__name__}). "
                 "No order submitted. Paper trading is disabled.")
        finally:
            if EXEC is not None:EXEC.close_all()
        return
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
