"""Telegram webhook and independent scheduled scan for the alignment bot."""
import hmac
import json
import os
import urllib.request
from contextlib import closing, contextmanager, asynccontextmanager

from fastapi import APIRouter, FastAPI, Header, HTTPException
from . import alignment_bot as bot, db

router = APIRouter()
TABLE = "kk_alignment_subscribers_v1"


def telegram(method, **data):
    token = os.environ["ALIGNMENT_BOT_TOKEN"].strip()
    req = urllib.request.Request("https://api.telegram.org/bot" + token + "/" + method,
                                 json.dumps(data).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as response:
        payload = json.load(response)
        if not payload.get("ok"):
            raise RuntimeError("Telegram rejected request")
        return payload["result"]


def initialize():
    with closing(db.connect()) as conn, conn.cursor() as cur:
        cur.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE} (
            uid BIGINT PRIMARY KEY, prefs MEDIUMTEXT NOT NULL,
            last_update BIGINT NOT NULL, updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ON UPDATE CURRENT_TIMESTAMP)""")
        cur.execute(f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS updated TIMESTAMP NULL")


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


@router.post("/telegram/alignment")
def webhook(update: dict, x_telegram_bot_api_secret_token: str = Header(default="")):
    secret = os.getenv("ALIGNMENT_WEBHOOK_SECRET","")
    if not secret or not hmac.compare_digest(secret.encode(), x_telegram_bot_api_secret_token.encode()):
        raise HTTPException(403)
    cb = update.get("callback_query")
    m = (cb or update).get("message", {})
    chat = m.get("chat", {})
    uid = chat.get("id")
    if chat.get("type") != "private" or not uid or uid != (cb or m).get("from",{}).get("id"):
        return {}
    with locked(uid) as (users, meta):
        if update["update_id"] == meta["update"]:
            return {}
        result = bot.handle(users, update)
        meta["update"] = update["update_id"]
    if not result:
        return {}
    _, text, markup = result
    reply = dict(method="sendMessage", chat_id=uid, text=text)
    if markup:
        reply["reply_markup"] = markup
    if cb:
        try:
            telegram("answerCallbackQuery", callback_query_id=cb["id"])
        except Exception:
            pass
        if text == m.get("text") and markup == m.get("reply_markup"):
            return {}
        reply.update(method="editMessageText",message_id=m["message_id"])
    return reply


def register():
    from urllib.parse import urlsplit
    origin = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
    url = urlsplit(origin)
    if url.scheme != "https" or not url.hostname or not url.hostname.endswith(".onrender.com") or url.path:
        raise RuntimeError("Expected the assigned Render HTTPS origin")
    target = origin + "/telegram/alignment"
    existing = telegram("getWebhookInfo")["url"]
    if existing and existing != target:
        raise RuntimeError("This token already has another webhook")
    initialize()
    telegram("setWebhook", url=target, secret_token=os.environ["ALIGNMENT_WEBHOOK_SECRET"],
             max_connections=1, allowed_updates=["message","callback_query"])
    if telegram("getWebhookInfo")["url"] != target:
        raise RuntimeError("Webhook registration failed")


@asynccontextmanager
async def lifespan(app):
    if os.getenv("ALIGNMENT_REGISTER") == "1":
        try:
            register()
        except Exception:
            raise RuntimeError("Alignment service could not register. Check bot, database and host settings.") from None
    yield


app = FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.include_router(router)


@app.get("/healthz")
def health():
    return {"ok": True, "service": "kk-alignment"}


def send(uid,text):
    for start in range(0,len(text),3900):
        telegram("sendMessage", chat_id=uid, text=text[start:start+3900])


def migrate_default_watchlists():
    """Migrate untouched legacy all-pair subscriptions without fetching market data."""
    initialize()
    with closing(db.connect()) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT uid,prefs,last_update FROM {TABLE}")
        rows = cur.fetchall()
    migrated = 0
    for row in rows:
        s = json.loads(row["prefs"])
        if (s.get("watchlist_defaults_v2")
                or s.get("mode") != "W D H4"
                or set(s.get("pairs", {})) != bot.LEGACY_DEFAULT_PAIRS
                or not all(value is None for value in s["pairs"].values())):
            continue
        key = str(row["uid"])
        with locked(int(row["uid"])) as (current, meta):
            stored = current.get(key)
            if (not stored or meta["update"] != row["last_update"]
                    or stored.get("watchlist_defaults_v2")
                    or stored.get("mode") != "W D H4"
                    or set(stored.get("pairs", {})) != bot.LEGACY_DEFAULT_PAIRS
                    or not all(value is None for value in stored["pairs"].values())):
                continue
            stored["pairs"] = dict.fromkeys(bot.DEFAULT_PAIRS)
            stored["last"] = {p: value for p, value in stored.get("last", {}).items()
                              if p in bot.DEFAULT_PAIRS}
            stored["refresh"] = not stored.get("paused", False)
            stored["watchlist_defaults_v2"] = True
            migrated += 1
    return migrated


def tick(uid=None):
    initialize()
    migrate_default_watchlists()
    with closing(db.connect()) as conn, conn.cursor() as cur:
        if uid is None:
            cur.execute(f"SELECT uid,prefs,last_update FROM {TABLE}")
        else:
            cur.execute(f"SELECT uid,prefs,last_update FROM {TABLE} WHERE uid=%s",(int(uid),))
        rows = cur.fetchall()
    targets = {}
    revisions = {}
    for row in rows:
        s = json.loads(row["prefs"])
        key = str(row["uid"])
        requested = bool(s.get("refresh", False))
        if s.get("pairs") and (requested or not s.get("paused", False)):
            targets[key] = (s, {p: bot.mode(s, p) for p in s["pairs"]}, requested)
            revisions[key] = row["last_update"]
    if not targets:
        return
    results = bot.batch(targets)
    for key,(_,config,requested) in targets.items():
        with locked(int(key)) as (users, meta):
            if key not in users:
                continue
            s = users[key]
            # Opening a menu changes Telegram's cursor, but does not invalidate
            # a scan. Deliver() checks current pair membership/modes per result.
            if s.get("paused") and not targets[key][0].get("paused") and meta["update"]!=revisions[key]:
                continue
            current={p:bot.mode(s,p) for p in s["pairs"]}
            s["refresh"] = current!=config and not s.get("paused",False)
            bot.deliver(users,{key:(s,config,requested)},results,send)


if __name__ == "__main__":
    tick()
