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


from slk.alignment_commands import (FRAMES, LEGACY_DEFAULT_PAIRS, AVAILABLE, DEFAULT_PAIRS, HELP, ALIASES, SYMBOL_ALIASES, COMMANDS, MODES, initial, mode, command, panel, handle)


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
    return {"handler": "kk-alignment-v1", "commands_revision": "catalog-input-v2", "catalog_symbols": len(AVAILABLE), "callback_ack_ready": bool(row and row.get("bot_token")), "manual_refresh_dispatch_ready": bool(os.environ.get("GH_DISPATCH_TOKEN"))}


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
