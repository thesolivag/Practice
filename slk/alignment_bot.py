"""Subscriber, alert-only KK alignment worker. Run with python -m slk.alignment_bot."""
import heapq
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from . import candles, levels, live, store
from .backtest import PAIRS
from .alignment_status import reading_label, scan_summary

FRAMES = ("W", "D", "H4")
LEGACY_DEFAULT_PAIRS = set(PAIRS) | {"XAUUSD", "XAGUSD"}
AVAILABLE = sorted(LEGACY_DEFAULT_PAIRS | {"BTCUSD"})
DEFAULT_PAIRS = ("EURUSD", "GBPUSD", "USDJPY")
HELP = """KK alignment
/pairs — watchlist and latest scan (UTC)
/check EURUSD — latest breakout details
/available — supported symbols
/add EURUSD GBPUSD
/remove GBPUSD
/mode W D — default for pairs without overrides
/mode W D H4
/mode EURUSD D H4 — override one pair
/mode EURUSD RESET — follow default
/pause and /resume — automatic alerts
/scan — refresh now, including while paused"""
ALIASES = {"W1":"W", "WEEKLY":"W", "D1":"D", "DAILY":"D", "4H":"H4"}
SYMBOL_ALIASES = {"BTC": "BTCUSD"}


def initial():
    return dict(mode="W D H4", pairs={}, last={}, paused=False, offset=0)


def mode(state, pair):
    return state["pairs"][pair] or state["mode"]


def command(s, message):
    words = message.upper().replace(",", " ").replace("+", " ").split()
    if not words:
        return HELP
    cmd, args = words[0].split("@")[0], words[1:]
    if cmd in ("/ADD", "/REMOVE"):
        args = [SYMBOL_ALIASES.get(arg, arg) for arg in args]
    pairs = s["pairs"]
    if cmd == "/CHECK" and len(args) == 1:
        p = args[0]
        if p not in pairs:
            return "Check /pairs first."
        row = s["last"].get(p)
        if not row:
            return "Scan pending."
        return f"{p} {reading_label(row)} · checked {row['at']}\n{row['details']}"
    if cmd == "/AVAILABLE":
        return " ".join(AVAILABLE)
    if cmd in ("/PAIRS", "/STATUS", "/SETTINGS"):
        rows = [("Paused" if s["paused"] else "Active") + " | Default " + s["mode"]]
        for p in sorted(pairs):
            last = s["last"].get(p, {})
            rows.append(f"{p} {mode(s,p)}{' (custom)' if pairs[p] else ''} | "
                        + reading_label(last) + " " + last.get("at", ""))
        return "\n".join(rows) if pairs else rows[0] + "\nEmpty. Try /add EURUSD"
    if cmd in ("/ADD", "/REMOVE") and args:
        unknown = set(args) - set(AVAILABLE if cmd == "/ADD" else pairs)
        if unknown:
            return "No changes. Check /available or /pairs for " + sorted(unknown)[0][:40]
        for p in args:
            if cmd == "/ADD":
                pairs.setdefault(p, None)
            else:
                pairs.pop(p, None)
                s["last"].pop(p, None)
    elif cmd == "/MODE" and args:
        p = args.pop(0) if args[0] in pairs else None
        before = {k: mode(s, k) for k in pairs}
        if p and args == ["RESET"]:
            pairs[p] = None
        else:
            selected = {ALIASES.get(a, a) for a in args}
            if len(selected) < 2 or not selected.issubset(FRAMES):
                return "Select at least two of W D H4. Add the pair first for an override."
            value = " ".join(f for f in FRAMES if f in selected)
            if p:
                pairs[p] = value
            else:
                s["mode"] = value
        for k in pairs:
            if before[k] != mode(s, k):
                s["last"].pop(k, None)
    elif cmd in ("/PAUSE", "/RESUME") and not args:
        s["paused"] = cmd == "/PAUSE"
    elif cmd == "/SCAN" and not args:
        return "Refresh queued." if pairs else "Empty. Try /add EURUSD"
    else:
        return HELP
    return command(s, "/pairs")


RECENT_BARS = 20


def alignment_levels(bars):
    """Keep standard A/V turns, plus turns obscured by a weekend opening gap."""
    standard = levels.find_levels(bars, {"level_pivot": 1, "use_oc": False})
    if "start" not in bars:
        return standard
    existing = {x.bar for x in standard}
    # Only replace candle colours across a real market closure, never intraday noise.
    gap = ((bars.start - bars.end.shift()) >= pd.Timedelta(hours=36)) & (
        bars.end.shift().dt.dayofweek == 4)
    gap = gap.to_numpy()
    c = bars.close.to_numpy()
    o = bars.open.to_numpy()
    for i in range(1, len(c)-1):
        if i in existing or not (gap[i] or gap[i+1]):
            continue
        for sign, kind, side in ((1, "A", "sell"), (-1, "V", "buy")):
            if sign*(c[i]-c[i-1]) <= 0 or sign*(c[i]-c[i+1]) <= 0:
                continue
            if (gap[i] or sign*(c[i]-o[i]) > 0) and (gap[i+1] or sign*(o[i+1]-c[i+1]) > 0):
                standard.append(levels.Level(c[i], side, kind, i+2, src=kind, bar=i))
    return standard


def readings(bars):
    # Keep unbroken A levels in a min heap and V levels in a max heap.
    pending = iter(sorted(alignment_levels(bars),
                          key=lambda x: x.born))
    item = next(pending, None)
    heaps = {"A": [], "V": []}
    result = None
    for i, close in enumerate(bars.close):
        while item and item.born <= i:
            heapq.heappush(heaps[item.kind], (item.price if item.kind == "A" else -item.price, item.bar))
            item = next(pending, None)
        for kind, sign in (("A", 1), ("V", -1)):
            heap = heaps[kind]
            crossed = []
            while heap and sign * close > heap[0][0]:
                crossed.append(heapq.heappop(heap))
            if crossed:
                # All broken levels are consumed. Recency affects only the displayed price.
                value, _ = max(crossed, key=lambda x: (i - x[1] <= RECENT_BARS, x[0], x[1]))
                result = ("UP" if sign == 1 else "DOWN", sign * value, bars.end.iloc[i])
        yield result


def breakout(bars):
    result = None
    for result in readings(bars):
        pass
    return result


def evaluate(pair, frames, h1, now):
    directions, lines = [], []
    with candles.market(pair):
        for tf in frames.split():
            bars = candles.resample(live.drop_forming(h1, tf, now), tf)
            hit = breakout(bars) if len(bars) >= 4 else None
            directions.append(hit[0] if hit else "?")
            lines.append(f"{tf} {hit[0]} {hit[1]} {hit[2]:%Y-%m-%d %H:%M} UTC" if hit else tf+" unknown")
    status = ("UNKNOWN" if "?" in directions else "MIXED" if len(set(directions)) > 1
              else directions[0])
    return status, "\n".join(lines)


def scan(config):
    now = pd.Timestamp.now(tz="UTC")
    errors = live.prepare_candles(list(config), now)
    for pair, frames in config.items():
        try:
            h1 = store.recent(pair, live.HISTORY_DAYS, now)
            h1 = h1[h1.index + pd.Timedelta(hours=1) <= now]
            if h1.empty:
                raise ValueError("no completed candles")
            latest = h1.index.max() + pd.Timedelta(hours=1)
            expected = now.floor("h") - pd.Timedelta(hours=1)
            from . import instruments
            continuous = instruments.deriv_continuous(pair) or store.is_24_7(pair)
            if not continuous:
                # A closed weekend hour is not a missing broker candle.
                for _ in range(7*24):
                    if not store.fx_closed(expected):break
                    expected -= pd.Timedelta(hours=1)
            fresh = pair not in errors and expected in h1.index
            at = now if fresh else latest
            status, details = evaluate(pair, frames, h1, at)
            yield pair, (status, details, {
                "fresh": fresh,
                "data_as_of": latest.strftime("%d %b %Y %H:%M UTC"),
                "market_closed": False if continuous else store.fx_closed(now),
            })
        except Exception as exc:
            print(pair, type(exc).__name__, flush=True)
            yield pair, ("UNAVAILABLE", "No usable closed candle history. Check market hours and feed.")


def record(s, pair, result):
    status, details = result[:2]
    metadata = result[2] if len(result)>2 else {}
    previous = s["last"].get(pair, {}).get("confirmed")
    confirmed = previous if status in ("UNKNOWN", "UNAVAILABLE") or metadata.get("fresh") is False else status
    s["last"][pair] = dict(status=status, confirmed=confirmed, details=details,
                           at=time.strftime("%m-%d %H:%M UTC", time.gmtime()), **metadata)
    if confirmed == previous or confirmed is None:
        return
    if confirmed == "MIXED" and previous is None:
        return
    title = "Alignment lost" if confirmed == "MIXED" else "Alignment " + confirmed
    return f"{pair} | {title} | {mode(s,pair)}\n{details}"


def save(path, s):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(s))
    tmp.chmod(0o600)
    tmp.replace(path)


COMMANDS = {
    "start": "Subscribe to alignment reports", "stop": "Unsubscribe and delete preferences",
    "menu": "Open alignment controls", "pairs": "Show watched pairs and readings",
    "settings": "Manage timeframes and alerts", "scan": "Refresh all pairs",
    "pause": "Pause automatic alerts", "resume": "Resume automatic alerts",
    "help": "Show command examples",
}
MODES = {"W D H4": "Weekly + Daily + 4H", "W D": "Weekly + Daily",
         "D H4": "Daily + 4H", "W H4": "Weekly + 4H"}


def panel(s, action="home"):
    """Return screen text, Telegram markup and any requested background refresh."""
    pairs = s["pairs"]
    rows = []
    scan_now = False
    note = ""
    op, _, arg = action.partition(" ")
    pair, _, choice = arg.partition(" ")

    def row(*buttons):
        rows.append([{"text": label, "callback_data": data} for label, data in buttons])

    if op == "add" and arg in AVAILABLE:
        command(s, "/add " + arg)
        op = "pair"
    elif op == "remove" and arg in pairs:
        command(s, "/remove " + arg)
        op, note = "pairs", arg + " removed.\n"
    elif op == "set" and (pair == "*" or pair in pairs):
        if choice in MODES or (pair != "*" and choice == "RESET"):
            command(s, "/mode " + ("" if pair == "*" else pair + " ") + choice)
            op, arg = ("home" if pair == "*" else "pair"), pair
            note = "Timeframes saved.\n"
    elif action in ("pause", "resume", "scan"):
        reply = command(s, "/" + action)
        if action == "scan":
            scan_now = bool(pairs)
            note = reply + "\n"
        op = "home"

    if op in ("catalog", "pairs"):
        adding = op == "catalog"
        names = [p for p in AVAILABLE if p not in pairs] if adding else sorted(pairs)
        text = ("Choose a preset pair, or type /add BTCUSD (BTC also works)." if adding and names
                else "All available pairs added" if adding else command(s, "/pairs"))
        for i in range(0, len(names), 3):
            row(*[(p, ("add " if adding else "pair ") + p) for p in names[i:i+3]])
        if adding:
            row(("⌨ Type a symbol", "custom"))
        else:
            row(("＋ Add pairs", "catalog"))
    elif op == "pair" and arg in pairs:
        text = (arg + " · " + MODES[mode(s,arg)] +
                (" · custom" if pairs[arg] else " · default") + "\n" + command(s, "/check " + arg))
        row(("Timeframes", "modes " + arg), ("Remove", "confirm " + arg))
        row(("My pairs", "pairs"), ("Add another", "catalog"))
    elif op == "confirm" and arg in pairs:
        text = "Remove " + arg + " from your watchlist?"
        row(("Remove " + arg, "remove " + arg), ("Cancel", "pair " + arg))
    elif op == "modes" and (arg == "*" or arg in pairs):
        text = ("Default timeframes · custom pairs stay unchanged" if arg == "*" else arg + " · choose timeframes")
        selected = s["mode"] if arg == "*" else pairs[arg]
        for value, label in MODES.items():
            row((("✓ " if selected == value else "") + label, "set " + arg + " " + value))
        if arg != "*":
            row((("✓ " if not selected else "") + "Use default", "set " + arg + " RESET"))
            row(("Back to " + arg, "pair " + arg))
    elif op == "leave":
        text = "Stop alerts and delete your preferences?"
        row(("Unsubscribe", "stop"), ("Cancel", "home"))
    elif op == "custom":
        text = "Type a preset symbol code in the message box, or use /add BTC (BTCUSD)."
    elif op == "help":
        text = HELP
    else:
        op = "home"
        paused = s["paused"]
        text = ("KK Alignment · " + ("Paused" if paused else "Active") +
                "\nWatching " + str(len(pairs)) + " pairs\nDefault · " + MODES[s["mode"]])
        row(("My pairs", "pairs"), ("＋ Add pairs", "catalog"))
        row(("Default timeframes", "modes *"))
        row(("Scan now", "scan"), ("Resume alerts", "resume") if paused else ("Pause alerts", "pause"))
        row(("Command guide", "help"), ("Unsubscribe", "leave"))
    if op != "home":
        row(("‹ Main menu", "home"))
    return note + text, {"inline_keyboard": rows}, scan_now


def handle(users, update):
    """Only /start in a private chat creates a subscription."""
    cb = update.get("callback_query")
    m = (cb or update).get("message", {})
    chat = m.get("chat", {})
    uid = (cb or m).get("from", {}).get("id")
    if not uid or chat.get("type") != "private" or chat.get("id") != uid:
        return
    key = str(uid)
    raw = m.get("text", "").strip()
    if not cb and not raw:
        return
    cmd = "" if cb else raw.split()[0].lower().split("@")[0]
    action = cb.get("data", "home") if cb else {
        "/start":"home", "/menu":"home", "/settings":"home",
        "/pairs":"pairs", "/help":"help"}.get(cmd)
    if cmd == "/stop" or action == "stop":
        users.pop(key, None)
        return uid, "Unsubscribed. Send /start to subscribe again.", None
    welcome = ""
    if key not in users:
        if cmd != "/start":
            return uid, "Send /start to subscribe to alignment reports.", None
        s = initial()
        s["pairs"] = dict.fromkeys(DEFAULT_PAIRS)
        s["refresh"] = True
        users[key] = s
        welcome = ("Started with EURUSD, GBPUSD and USDJPY. Add other pairs from My pairs. First report queued. "
                   "Use My pairs to customize or /stop to unsubscribe.\n\n")
    s = users[key]
    if (not s.get("watchlist_defaults_v2")
            and s.get("mode") == "W D H4"
            and set(s.get("pairs", {})) == LEGACY_DEFAULT_PAIRS
            and all(value is None for value in s["pairs"].values())):
        # The previous onboarding mistakenly selected the full catalog by default.
        s["pairs"] = dict.fromkeys(DEFAULT_PAIRS)
        s["last"] = {p: value for p, value in s.get("last", {}).items() if p in DEFAULT_PAIRS}
        s["refresh"] = not s.get("paused", False)
    s["watchlist_defaults_v2"] = True
    before = (s["mode"],s["pairs"].copy(),s["paused"])
    if action:
        reply, markup, refresh = panel(s,action)
    else:
        reply = command(s,raw)
        refresh = reply == "Refresh queued."
        markup = {"inline_keyboard":[[{"text":"Main menu","callback_data":"home"}]]}
    if refresh or (not s["paused"] and before != (s["mode"],s["pairs"],s["paused"])):
        s["refresh"] = True
    if s["paused"] and not before[2]:
        s["refresh"] = False
    return uid, welcome + reply, markup


def batch(targets):
    # Each pair and mode is computed once regardless of subscriber count.
    groups = {}
    for _,config,_ in targets.values():
        for p,f in config.items():
            groups.setdefault(f,{})[p] = f
    return {(p,f):result for f,config in groups.items() for p,result in scan(config)}


def deliver(users, targets, results, send):
    for key,(s,config,requested) in targets.items():
        if users.get(key) is not s or (s["paused"] and not requested):
            continue
        alerts = []
        old = s["last"].copy()
        for p,f in config.items():
            if p not in s["pairs"] or mode(s,p)!=f:
                continue
            msg = record(s,p,results[p,f])
            if s["paused"]:
                s["last"][p]["confirmed"] = old.get(p,{}).get("confirmed")
            elif msg:
                alerts.append(msg)
        try:
            if requested:
                send(int(key),scan_summary(s))
            elif alerts:
                send(int(key),"\n\n".join(alerts))
        except Exception as exc:
            if getattr(exc,"code",None)==403:
                users.pop(key,None)
            else:
                s["last"] = old
                s["refresh"] = True


def main():
    token = os.environ["ALIGNMENT_BOT_TOKEN"].strip()
    path = Path(os.getenv("ALIGNMENT_STATE", "subscribers.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(path.read_text()) if path.exists() else {"users":{}, "offset":0}
    users = state["users"]

    def api(method, **payload):
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}",
                                     json.dumps(payload).encode(), {"Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.load(response)["result"]

    def send(uid,text):
        for i in range(0,len(text),3900):
            api("sendMessage",chat_id=uid,text=text[i:i+3900])

    pool = ThreadPoolExecutor(1)
    job = None
    due = next_batch = 0
    registered = False
    while True:
        try:
            if not registered:
                api("setMyCommands",scope={"type":"all_private_chats"},
                    commands=[{"command":k,"description":v} for k,v in COMMANDS.items()])
                registered = True
            for u in api("getUpdates",offset=state["offset"],timeout=5,allowed_updates=["message","callback_query"]):
                cb = u.get("callback_query")
                if cb:
                    try:
                        api("answerCallbackQuery",callback_query_id=cb["id"])
                    except Exception:
                        pass
                response = handle(users,u)
                state["offset"] = u["update_id"]+1
                save(path,state)
                if response:
                    uid,text,markup = response
                    payload = dict(chat_id=uid,text=text)
                    if markup:
                        payload["reply_markup"] = markup
                    if cb:
                        m = cb["message"]
                        if text != m.get("text") or markup != m.get("reply_markup"):
                            api("editMessageText",message_id=m["message_id"],**payload)
                    else:
                        api("sendMessage",**payload)
            if job and job.done():
                finished,job = job,None
                try:
                    deliver(users,targets,finished.result(),send)
                except Exception:
                    for s,_,requested in targets.values():
                        if requested:
                            s["refresh"] = True
                    raise
                finally:
                    save(path,state)
            now = time.monotonic()
            if job is None and now>=next_batch:
                targets = {}
                for key,s in users.items():
                    requested = s.pop("refresh",False)
                    if s["pairs"] and (requested or (now>=due and not s["paused"])):
                        targets[key] = (s,{p:mode(s,p) for p in s["pairs"]},requested)
                if now>=due:
                    due = now+900
                if targets:
                    job = pool.submit(batch,targets)
                    next_batch = now+30
        except Exception as exc:
            print("Alignment worker",type(exc).__name__,flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
