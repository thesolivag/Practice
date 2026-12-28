"""Shared, lightweight Telegram alignment commands; no network calls or market scans."""
import json
from pathlib import Path
from .instruments import norm, deriv_symbols
from .alignment_status import reading_label

FRAMES = ("W", "D", "H4")
LEGACY_DEFAULT_PAIRS = {'AUDCAD', 'AUDCHF', 'AUDJPY', 'AUDNZD', 'AUDUSD', 'CADCHF', 'CADJPY', 'CHFJPY', 'EURAUD', 'EURCAD', 'EURCHF', 'EURGBP', 'EURJPY', 'EURNZD', 'EURUSD', 'GBPAUD', 'GBPCAD', 'GBPCHF', 'GBPJPY', 'GBPNZD', 'GBPUSD', 'NZDCAD', 'NZDCHF', 'NZDJPY', 'NZDUSD', 'USDCAD', 'USDCHF', 'USDJPY', 'XAGUSD', 'XAUUSD'}
def market_catalog():
    path = Path(__file__).resolve().parents[1] / 'data' / 'broker_symbols.json'
    broker = json.loads(path.read_text())['symbols'] if path.exists() else []
    return {**{p:p for p in LEGACY_DEFAULT_PAIRS | {'BTCUSD'}},
            **{r['key']:r.get('name',r['key']) for r in broker},
            **{r['key']:'Deriv · '+r['name'] for r in deriv_symbols()}}


CATALOG = market_catalog()
AVAILABLE = sorted(CATALOG)
PAGE_SIZE = 12
PRESETS = ['EURUSD','GBPUSD','USDJPY'] + sorted(LEGACY_DEFAULT_PAIRS - {'EURUSD','GBPUSD','USDJPY'}) + ['BTCUSD','ETHUSD','SOLUSD']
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
SYMBOL_ALIASES = {p:p+'USD' for p in ('BTC','ETH','SOL','XRP','ADA','DOGE','LTC') if p+'USD' in CATALOG}
HELP += '\n/start — subscribe\n/stop — unsubscribe\n/cancel — leave symbol search\nUse /add SOLUSD or tap Add pairs → Type a symbol, then type SOL or GBP to search.'


def symbol(value):
    value = norm(value)
    return SYMBOL_ALIASES.get(value,value)


def matches(query):
    query = norm(query)
    if not query:return [p for p in dict.fromkeys(PRESETS + AVAILABLE) if p in CATALOG]
    return sorted((p for p,name in CATALOG.items() if query in norm(p) or query in norm(name)),
                  key=lambda p:(not p.startswith(query),p))


def page_number(value, count):
    try:return max(0,min(int(value),(max(1,count)-1)//PAGE_SIZE))
    except ValueError:return 0


def initial():
    return dict(mode="W D H4", pairs={}, last={}, paused=False, offset=0)


def mode(state, pair):
    return state["pairs"][pair] or state["mode"]


def command(s, message):
    words = message.upper().replace(",", " ").replace("+", " ").split()
    if not words:
        return HELP
    cmd, args = words[0].split("@")[0], words[1:]
    if cmd in ("/ADD", "/REMOVE", "/CHECK"):
        args = [symbol(arg) for arg in args]
    if cmd == '/MODE' and args and symbol(args[0]) in s['pairs']:
        args[0] = symbol(args[0])
    pairs = s["pairs"]
    if cmd == "/CHECK" and len(args) == 1:
        p = args[0]
        if p not in pairs:
            return p+' is not in your watchlist. Use /add '+p+'.' if p in CATALOG else 'Symbol not found. Use /available to search broker markets.'
        row = s["last"].get(p)
        if not row:
            return "Scan pending."
        return f"{p} {reading_label(row)} · checked {row['at']}\n{row['details']}"
    if cmd == "/AVAILABLE":
        names=matches(' '.join(args))
        return (' '.join(names[:60]) or 'No matching broker markets.')+('\nMore markets: use /available with a symbol prefix, such as /available GBP.' if len(names)>60 else '')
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
            return (('Symbol not found in the broker catalog: ' if cmd=='/ADD' else 'Not in your watchlist: ')
                    +', '.join(sorted(unknown))[:180]+'. No changes made. Use /available to search or /pairs to view your watchlist.')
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
    if cmd in ('/ADD','/REMOVE'):
        return ('Added ' if cmd=='/ADD' else 'Removed ')+', '.join(dict.fromkeys(args))+'.'
    return 'Timeframes saved.' if cmd=='/MODE' else 'Automatic alerts '+('paused.' if s['paused'] else 'resumed.')


COMMANDS = {
    "start": "Subscribe to alignment reports", "stop": "Unsubscribe and delete preferences",
    "menu": "Open alignment controls", "pairs": "Show watched pairs and readings",
    "settings": "Manage timeframes and alerts", "scan": "Refresh all pairs",
    "pause": "Pause automatic alerts", "resume": "Resume automatic alerts",
    "help": "Show command examples",
    "add": "Add symbols, for example SOLUSD or ETHUSD",
    "remove": "Remove symbols from your watchlist",
    "available": "Search the broker market catalog",
    "check": "Show one symbol's breakout details",
    "mode": "Choose default or per-symbol timeframes",
    "status": "Show your watchlist status",
    "cancel": "Leave symbol search",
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
        s.pop('awaiting_symbol',None)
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
        number,_,query=arg.partition(' ')
        query=norm(query)[:32] if adding else ''
        names = ([p for p in matches(query) if query or p not in pairs] if adding else
                 [p for p in matches('') if p in pairs]+sorted(set(pairs)-set(CATALOG)))
        page=page_number(number,len(names));shown=names[page*PAGE_SIZE:(page+1)*PAGE_SIZE]
        if adding:
            s['awaiting_symbol']=True
            text=('Choose a market, or type a symbol/name to search. /add BTCUSD, /add SOLUSD and /add ETHUSD also work.'
                  if names else 'No matching markets left to add. Try another symbol or /pairs.')
            if query:text+='\nSearch: '+query
        else:
            text=('Paused' if s['paused'] else 'Active')+' | Default '+s['mode']
            for p in shown:
                last=s['last'].get(p,{})
                text+='\n'+p+' '+mode(s,p)+(' (custom)' if pairs[p] else '')+' | '+reading_label(last)+' '+last.get('at','')
            if not names:text+='\nEmpty. Try /add SOLUSD'
        text+='\nPage '+str(page+1)+'/'+str(max(1,(len(names)+PAGE_SIZE-1)//PAGE_SIZE))+' · '+str(len(names))+' markets'
        for i in range(0, len(shown), 3):
            row(*[(('✓ ' if adding and p in pairs else '')+p,
                   ("add " if adding and p not in pairs else "pair ") + p) for p in shown[i:i+3]])
        nav=[]
        for label,target in [('‹ Previous',page-1),('Next ›',page+1)]:
            if 0<=target and target*PAGE_SIZE<len(names):nav.append((label,op+' '+str(target)+(' '+query if query else '')))
        if nav:row(*nav)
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
        s['awaiting_symbol']=True
        text = "Type a symbol in the message box: SOLUSD, SOL, ETHUSD or BTC. Type GBP to search matching pairs. /cancel returns to the menu."
        row(('Browse markets','catalog'))
    elif op == "help":
        text = HELP
    else:
        op = "home"
        s.pop('awaiting_symbol',None)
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
        "/pairs":"pairs", "/status":"pairs", "/help":"help", "/cancel":"home"}.get(cmd)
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
    if not cb:
        args=raw.split(maxsplit=1)[1] if len(raw.split(maxsplit=1))>1 else ''
        if cmd in ('/add','/available') and (not args or cmd=='/available'):
            action='catalog 0 '+norm(args)[:32]
        elif cmd in ('/remove','/check') and not args:action='pairs'
        elif cmd=='/mode' and not args:action='modes *'
        elif not raw.startswith('/'):
            if symbol(raw) in CATALOG:
                raw='/add '+symbol(raw)
            else:action='catalog 0 '+norm(raw)[:32]
    if action:
        reply, markup, refresh = panel(s,action)
    else:
        reply = command(s,raw)
        refresh = reply == "Refresh queued."
        if raw.upper().startswith('/ADD') and not reply.startswith('Symbol not found'):
            s.pop('awaiting_symbol',None)
        markup = {"inline_keyboard":[[{"text":"Main menu","callback_data":"home"}]]}
    if refresh or (not s["paused"] and before != (s["mode"],s["pairs"],s["paused"])):
        s["refresh"] = True
    if s["paused"] and not before[2]:
        s["refresh"] = False
    return uid, welcome + reply, markup


