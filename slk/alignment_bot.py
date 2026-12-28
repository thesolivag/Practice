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
from .alignment_status import reading_label, scan_summary

from .alignment_commands import (FRAMES, LEGACY_DEFAULT_PAIRS, AVAILABLE, DEFAULT_PAIRS, HELP, ALIASES, SYMBOL_ALIASES, COMMANDS, MODES, initial, mode, command, panel, handle)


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
