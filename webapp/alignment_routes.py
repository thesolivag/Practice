"""Private Telegram menus for alignment only. No broker calls or KK30 state."""
import hashlib
import hmac
import json
import os
import urllib.request
from contextlib import closing, contextmanager
from fastapi import APIRouter, Header, HTTPException
from slk import db
from slk.alignment_status import reading_label

router = APIRouter()
TABLE = "kk_alignment_subscribers_v1"
# The standalone alignment bot stores preferences and webhook verification in the
# same PostgreSQL database as the Mini App. Keep these definitions here so both
# Render startup and the recovery job initialize the exact tables the webhook uses.
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS kk_alignment_subscribers_v1 (
        uid BIGINT PRIMARY KEY,
        prefs TEXT NOT NULL,
        last_update BIGINT NOT NULL DEFAULT -1,
        updated TIMESTAMP NULL
    )""",
    "ALTER TABLE kk_alignment_subscribers_v1 ADD COLUMN IF NOT EXISTS updated TIMESTAMP NULL",
    """CREATE TABLE IF NOT EXISTS kk_alignment_hook_v1 (
        id INTEGER PRIMARY KEY,
        digest CHAR(64) NOT NULL,
        bot_token TEXT NULL
    )""",
    "ALTER TABLE kk_alignment_hook_v1 ADD COLUMN IF NOT EXISTS bot_token TEXT NULL",
)


def init_db():
    for statement in SCHEMA:
        db.execute(statement)


DEFAULT_PAIRS = ("EURUSD", "GBPUSD", "USDJPY")
LEGACY_DEFAULT_PAIRS = {'AUDCAD', 'AUDCHF', 'AUDJPY', 'AUDNZD', 'AUDUSD', 'CADCHF', 'CADJPY', 'CHFJPY', 'EURAUD', 'EURCAD', 'EURCHF', 'EURGBP', 'EURJPY', 'EURNZD', 'EURUSD', 'GBPAUD', 'GBPCAD', 'GBPCHF', 'GBPJPY', 'GBPNZD', 'GBPUSD', 'NZDCAD', 'NZDCHF', 'NZDJPY', 'NZDUSD', 'USDCAD', 'USDCHF', 'USDJPY', 'XAGUSD', 'XAUUSD'}
AVAILABLE = sorted(LEGACY_DEFAULT_PAIRS | {"BTCUSD"})
FRAMES = ("W", "D", "H4")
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


@contextmanager
def locked(uid):
    with closing(db.connect()) as conn, conn.cursor() as cur:
        conn.begin()
        try:
            cur.execute(f"SELECT prefs,last_update FROM {TABLE} WHERE uid=%s FOR UPDATE", (uid,))
            row = cur.fetchone()
            users = {str(uid): json.loads(row["prefs"])} if row else {}
            meta = {"update": row["last_update"] if row else -1}
            yield users, meta
            if str(uid) in users:
                prefs = json.dumps(users[str(uid)])
                cur.execute(f"""INSERT INTO {TABLE} (uid,prefs,last_update) VALUES (%s,%s,%s)
                    ON DUPLICATE KEY UPDATE prefs=VALUES(prefs),last_update=VALUES(last_update)""",
                            (uid,prefs,meta["update"]))
            elif row:
                cur.execute(f"DELETE FROM {TABLE} WHERE uid=%s", (uid,))
            conn.commit()
        except Exception:
            conn.rollback()
            raise



def authenticate(value):
    if len(value) != 64:
        raise HTTPException(403)
    digest = hashlib.sha256(value.encode()).hexdigest()
    with closing(db.connect()) as conn, conn.cursor() as cur:
        cur.execute("SELECT digest FROM kk_alignment_hook_v1 WHERE id=1")
        row = cur.fetchone()
    if not row or not hmac.compare_digest(row["digest"], digest):
        raise HTTPException(403)


@router.get("/telegram/alignment/ready")
def readiness():
    with closing(db.connect()) as conn, conn.cursor() as cur:
        cur.execute("SELECT bot_token FROM kk_alignment_hook_v1 WHERE id=1")
        row = cur.fetchone()
    return {"handler": "kk-alignment-v1", "callback_ack_ready": bool(row and row.get("bot_token")), "manual_refresh_dispatch_ready": bool(os.environ.get("GH_DISPATCH_TOKEN"))}


def answer_callback(callback_id):
    """Acknowledge button taps so Telegram clears its spinner before the menu edit."""
    token = os.environ.get("ALIGNMENT_BOT_TOKEN", "").strip()
    if not token:
        with closing(db.connect()) as conn, conn.cursor() as cur:
            cur.execute("SELECT bot_token FROM kk_alignment_hook_v1 WHERE id=1")
            row = cur.fetchone()
        token = (row or {}).get("bot_token") or ""
    if not token:
        return False
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/answerCallbackQuery",
        data=json.dumps({"callback_query_id": callback_id}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return bool(json.load(response).get("ok"))
    except Exception:
        return False


@router.post("/telegram/alignment")
def webhook(update: dict, x_telegram_bot_api_secret_token: str = Header(default="")):
    authenticate(x_telegram_bot_api_secret_token)
    if update.get("alignment_probe") is True:
        return {"handler":"kk-alignment-v1","authenticated":True}
    cb = update.get("callback_query")
    m = (cb or update).get("message", {})
    chat = m.get("chat", {})
    uid = chat.get("id")
    if chat.get("type") != "private" or not uid or uid != (cb or m).get("from",{}).get("id"):
        return {}
    with locked(uid) as (users, meta):
        if update["update_id"] == meta["update"]:
            return {}
        result = handle(users, update)
        meta["update"] = update["update_id"]
        refresh_requested=bool(users.get(str(uid),{}).get("refresh"))
    if refresh_requested:
        from webapp.alignment_refresh import queue_refresh
        queue_refresh()
    if not result:
        return {}
    _, text, markup = result
    reply = dict(method="sendMessage", chat_id=uid, text=text)
    if markup:
        reply["reply_markup"] = markup

    if cb:
        answer_callback(cb["id"])
        if text == m.get("text") and markup == m.get("reply_markup"):
            return dict(method="answerCallbackQuery",callback_query_id=cb["id"])
        reply.update(method="editMessageText",message_id=m["message_id"])
    return reply
