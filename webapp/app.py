"""SLK Telegram Mini App (FastAPI). Every /api call must carry Telegram WebApp initData."""
import hashlib
import hmac
import json
import logging
import os
import re
import time
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qsl

from fastapi import BackgroundTasks, Body, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

import db  # also puts the repo root on sys.path
from slk import settings as S  # stdlib only (no pandas)
from slk import standing  # stdlib only
from slk import instruments
from slk import tenancy
import pymysql
import psycopg
import browser_auth as B
import alert_routes
import drake_watchdog
import journal_replay
from slk import terms as T  # stdlib only

log = logging.getLogger("slk.webapp")
STATIC = Path(__file__).resolve().parent / "static"
MAX_AGE = 24 * 3600


def _build_id():
    deployed_commit = os.environ.get("RENDER_GIT_COMMIT", "").strip()
    if deployed_commit:
        return deployed_commit[:12]
    digest = hashlib.sha256()
    for path in (Path(__file__), STATIC / "index.html", STATIC / "app.js",
                 STATIC / "standalone_charts.js", STATIC / "app_update.js"):
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


BUILD_ID = _build_id()


def _page_html(standalone=False):
    page = (STATIC / "index.html").read_text()
    if standalone:
        page = page.replace('<title>SLK Bias</title>', '<title>Solivag Charts · IC Markets</title>')
        page = page.replace('<script src="https://telegram.org/js/telegram-web-app.js"></script>', '')
        page = page.replace('<body>', '<body data-standalone="charts">')
        page = page.replace('</head>', pwa.HEAD + '<link rel="stylesheet" href="/static/standalone_charts.css?v=drawing-ux2"></head>')
        page = page.replace('</body>', '<script src="/static/standalone_charts.js?v=safe-focus16"></script><script src="/static/pwa/install.js?v=1"></script></body>')
    page = page.replace('</head>', f'<meta name="slk-build" content="{BUILD_ID}"></head>')
    return re.sub(r'((?:src|href)="/static/[^"?]+)(?:\?v=[^"]*)?"',
                  lambda match: f'{match.group(1)}?v={BUILD_ID}"', page)

BIAS_STATUSES = {"TAPPED", "CONFIRMED", "TARGET_HIT", "INVALIDATED", "ENDED_FLIP", "CANCELLED"}
ACTIVE_BIAS = ("TAPPED", "CONFIRMED")
PUBLIC_SETTINGS = tuple(s["name"] for s in S.SCHEMA)
DEFAULTS = dict(S.DEFAULTS)
OWNER_CHAT_ID = "1410229777"  # default owner chat (as the workflows); TELEGRAM_CHAT_ID wins


# ---------------------------------------------------------------- auth
def validate_init_data(init_data: str, bot_token: str, allowed_user_id: str, max_age: int = MAX_AGE, now=None) -> dict:
    """Return the Telegram user dict, or raise ValueError. Algorithm from core.telegram.org/bots/webapps."""
    if not init_data or not bot_token or not allowed_user_id:
        raise ValueError("missing initData or server config")
    pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=False)
    data = dict(pairs)
    received = data.pop("hash", None)
    if not received:
        raise ValueError("no hash")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        raise ValueError("bad hash")
    try:
        auth_date = int(data.get("auth_date", "0"))
    except ValueError:
        raise ValueError("bad auth_date") from None
    now = time.time() if now is None else now
    if auth_date <= 0 or now - auth_date > max_age or auth_date > now + 60:
        raise ValueError("expired")
    try:
        user = json.loads(data.get("user", "{}"))
    except json.JSONDecodeError:
        raise ValueError("bad user") from None
    if allowed_user_id != "*" and str(user.get("id")) != str(allowed_user_id).strip():
        raise ValueError("user not allowed")
    if not isinstance(user.get("id"), int) or isinstance(user["id"], bool) or user["id"] <= 0:
        raise ValueError("invalid user id")
    return user


async def require_user(request: Request) -> dict:
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    if not init_data:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("tma "):
            init_data = auth[4:]
    if init_data:
        try:
            user = validate_init_data(init_data, os.environ.get("TELEGRAM_BOT_TOKEN", ""), "*")
        except ValueError as e:
            raise HTTPException(status_code=403, detail=f"forbidden: {e}") from None
        request.state.auth_method = "telegram"
    else:
        user = await run_in_threadpool(B.resolve_user, request)
        if request.state.auth_method == "extension" and not (request.url.path.startswith("/api/alerts")
                or (request.method == "GET" and request.url.path == "/api/settings/schema")):
            raise HTTPException(403, "Extension sessions can manage alert watches only.")
    if os.environ.get("DATABASE_URL"):
        # Registration is global; all subsequent DB operations run inside the authenticated scope.
        with tenancy.scope(None):
            await run_in_threadpool(_db, db.execute, "INSERT IGNORE INTO app_users (user_id) VALUES (%s)", (user["id"],))
    with tenancy.scope(user["id"]):
        yield user



# ---------------------------------------------------------------- app
def _init_schema():
    if os.environ.get("SKIP_SCHEMA") == "1" or not os.environ.get("DATABASE_URL"):
        return
    try:
        db.ensure_schema()
        log.info("schema ok (%s)", db.schema_path())
    except Exception as e:  # noqa: BLE001 - keep serving
        log.error("schema init failed: %s", type(e).__name__)


@asynccontextmanager
async def lifespan(_app):
    _init_schema()
    yield


app = FastAPI(title="SLK Mini App", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origin_regex=r"chrome-extension://[a-p]{32}",
                   allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type"], allow_credentials=False)
@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


import alignment_routes
app.include_router(alignment_routes.router)

import pwa
pwa.register_routes(app)
B.register_routes(app, validate_init_data)
app.include_router(alert_routes.router(require_user))
journal_replay.register_routes(app, require_user, db)
import demo_review
demo_review.register_routes(app, require_user, db)
import bishop_review
bishop_review.register_routes(app, require_user)
import research_reports
research_reports.register_routes(app, require_user, db)


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/version")
def version():
    manifest = Path(__file__).resolve().parents[1] / "extension" / "manifest.json"
    extension_version = json.loads(manifest.read_text())["version"] if manifest.is_file() else None
    return {"commit": os.environ.get("RENDER_GIT_COMMIT", "unknown"),
            "bishop_paper": True, "bishop_entry_timeframes": ["H4","H3","H2","H1"], "extension_version": extension_version, "settings_validation": "flip-age-bounds-v1", "multiuser": True, "news": True, "deriv": True, "browser_login": True, "personal_alerts": True, "journal_replay": True, "research_review": True, "demo_review": True, "research_reports": True, "entry_references": True, "alert_timer": "direct-one-minute", "alert_modes": ["price", "confirmation"], "replay_modes": ["alert", "price"]}


@app.get("/")
def index():
    from fastapi.responses import HTMLResponse
    return HTMLResponse(_page_html(), headers={"Cache-Control": "no-store"})


@app.get("/api/app-version")
def app_version():
    return JSONResponse({"version": BUILD_ID}, headers={"Cache-Control": "no-store"})


@app.get("/charts")
@app.get("/charts/")
def standalone_charts():
    from fastapi.responses import HTMLResponse
    return HTMLResponse(_page_html(standalone=True), headers={"Cache-Control": "no-store"})


import chart_site
chart_site.register_routes(app, require_user, db)


app.mount("/static", StaticFiles(directory=STATIC), name="static")

@app.exception_handler(psycopg.Error)
@app.exception_handler(pymysql.MySQLError)
async def database_failure(request: Request, exc):
    log.warning("database operation failed: %s", type(exc).__name__)
    return JSONResponse({"detail":"Storage is temporarily unavailable. Your operation was not confirmed; please retry."},status_code=503)



def _db(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        log.error("db error: %s", type(e).__name__)
        raise HTTPException(status_code=503, detail="database unavailable") from None


def _clamp(limit: int, hi: int = 500) -> int:
    return max(1, min(int(limit), hi))


@app.get("/api/me")
def me(user: dict = Depends(require_user)):
    return {"id": user.get("id"), "first_name": user.get("first_name"), "username": user.get("username")}


@app.get("/api/news")
def news_calendar(user=Depends(require_user)):
    from slk import news
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    vals=S.load(_db(db.get_settings))
    try:
        data=news.calendar(db)
    except news.CalendarUnavailable:
        # Keep News usable during a cold start or calendar-provider outage. This
        # is a feed failure, not a database failure; calendar() already uses a
        # cached copy whenever one exists.
        log.warning("economic calendar feed unavailable and no cached calendar exists")
        data={"events":[],"covered":False,"fetched_at":None,"stale":True,
              "source":os.environ.get("NEWS_CALENDAR_SOURCE") or "Forex Factory",
              "source_url":os.environ.get("NEWS_CALENDAR_SOURCE_URL") or "https://www.forexfactory.com/calendar"}
    except Exception as e:  # noqa: BLE001
        log.error("economic calendar database operation failed: %s", type(e).__name__)
        raise HTTPException(status_code=503, detail="database unavailable") from None
    tz=ZoneInfo(vals["display_tz"])
    today=datetime.now(timezone.utc).astimezone(tz).date()
    data["events"]=[e for e in news.selected(data["events"],vals)
                    if datetime.fromisoformat(e["time"]).astimezone(tz).date()==today]
    data["timezone"]=vals["display_tz"]
    data["alerts_enabled"]=vals["news_enabled"]
    return data


@app.get("/api/bias")
def bias(pair: str = "", story: str = "", status: str = "active", limit: int = 200, user=Depends(require_user)):
    vals = S.load(_db(db.get_settings))
    pairs = vals["pairs"] or S.PAIRS
    where, args = ["pair IN (" + ",".join(["%s"] * len(pairs)) + ")"], list(pairs)
    if pair:
        where.append("pair = %s")
        args.append(pair.upper())
    if story:
        where.append("story = %s")
        args.append(story.upper())
    else:  # only the story timeframes the owner watches (Settings > Markets > Stories); rows of a story turned off
        # stay in the table but are not shown (owner 2026-10-15: "I removed M ... still seeing M bias")
        watched = [x for x in S.load(_db(db.get_settings))["stories"] if x in ("D", "W", "M")] or ["D", "W", "M"]
        where.append(f"story IN ({', '.join(['%s'] * len(watched))})")
        args += watched
    if status == "active":
        where.append("status IN (%s, %s)")
        args += list(ACTIVE_BIAS)
    elif status.upper() in BIAS_STATUSES:
        where.append("status = %s")
        args.append(status.upper())
    sql = (
        "SELECT * FROM bias"  # * so it works before and after the no_trade columns are added
        + (" WHERE " + " AND ".join(where) if where else "")
        + " ORDER BY COALESCE(confirm_time, tap_time) DESC LIMIT %s"
    )
    return _db(db.query, sql, args + [_clamp(limit)])


def eligible_biases(rows, vals):
    """Newest confirmed story per market/timeframe; never resurrect an older ended story."""
    watched = set(vals["pairs"] or S.PAIRS)
    seen, out = set(), []
    for row in rows:
        key = (row["pair"], row["story"])
        if key in seen:
            continue
        seen.add(key)
        if (row["pair"] in watched and row["story"] in vals["stories"]
                and row["pair"] not in vals["avoid_pairs"]
                and row["status"] == "CONFIRMED" and not row.get("no_trade")):
            out.append(row)
    return out


def send_private_digest(chat_id, text):
    from slk import recovery
    if recovery.active():raise HTTPException(409,"Database recovery is in progress; notifications are paused.")
    import urllib.request
    import urllib.error
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + os.environ["TELEGRAM_BOT_TOKEN"] + "/sendMessage",
        data=json.dumps({"chat_id": chat_id, "text": text}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            if not json.load(response).get("ok"):
                raise ValueError("Telegram refused message")
    except Exception:
        raise HTTPException(502, "Telegram delivery failed. Please try again.") from None


@app.post("/api/bias/send-eligible")
def send_eligible(user=Depends(require_user)):
    from datetime import datetime, timezone
    vals = S.load(_db(db.get_settings))
    completed = _db(db.query, "SELECT finished_at FROM runs WHERE job = 'live' AND ok = 1 "
                    "AND finished_at IS NOT NULL ORDER BY finished_at DESC LIMIT 1")
    if not completed:
        raise HTTPException(409, "No completed live scan yet.")
    stamp = completed[0]["finished_at"]
    if isinstance(stamp, str):
        stamp = datetime.fromisoformat(stamp)
    stamp = stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp
    if (datetime.now(timezone.utc) - stamp).total_seconds() > 7200:
        raise HTTPException(409, "Latest completed scan is over two hours old. Wait for a fresh scan.")
    rows = _db(db.query, "SELECT * FROM bias WHERE confirm_time IS NOT NULL "
               "ORDER BY confirm_time DESC, id DESC")
    rows = eligible_biases(rows, vals)
    lines = ["Eligible confirmed biases", f"Scan: {stamp:%Y-%m-%d %H:%M} UTC",
             "Based on your saved pairs and story timeframes. Bias only; wait for an entry signal."]
    for row in rows:
        lines.append(f"{row['side']} {instruments.label(row['pair'])} · {row['story']} · Target {row.get('target') or '—'}")
    if not rows:
        lines.append("No eligible confirmed biases in this scan.")
    # Keep each Telegram message below its limit, including for large watchlists.
    chunks, text = [], ""
    for line in lines:
        if len(text) + len(line) + 1 > 3500:
            chunks.append(text)
            text = ""
        text += line + "\n"
    chunks.append(text)
    cooldown = int(time.time())
    _db(db.execute, "INSERT IGNORE INTO settings (k,v) VALUES (%s,%s)", ("digest_last_sent", "0"))
    claimed = _db(db.execute, "UPDATE settings SET v=%s WHERE k=%s AND CAST(v AS UNSIGNED) < %s",
                  (str(cooldown), "digest_last_sent", cooldown - 30))
    if not claimed:
        raise HTTPException(429, "Please wait 30 seconds before requesting another digest.")
    for text in chunks:
        send_private_digest(user["id"], text)
    return {"ok": True, "count": len(rows), "scan_at": stamp.isoformat()}


@app.get("/api/bias/state")
def bias_state(user=Depends(require_user)):
    """Standing bias per pair and watched story TF (slk.standing): the direction stays after a target is reached and
    ends only on a confirmed opposite story or an invalidation. Strongest first: M, W, D."""
    vals = S.load(_db(db.get_settings))
    watched = [x for x in vals["stories"] if x in ("D", "W", "M")] or ["D", "W", "M"]
    rows = _db(db.query, "SELECT * FROM bias WHERE confirm_time IS NOT NULL AND story IN ("
               + ", ".join(["%s"] * len(watched)) + ")", watched)
    by_pair, trends = {}, {}
    for r in rows:
        if r["pair"] in (vals["pairs"] or S.PAIRS):
            by_pair.setdefault(r["pair"], []).append(r)
    try:  # structure trend per pair/TF from the last live run (table added 2026-10-15)
        for t in _db(db.query, "SELECT pair, story, trend FROM tf_state", ()):
            trends[(t["pair"], t["story"])] = t["trend"]
    except HTTPException:
        pass
    out = []
    for pair in sorted(by_pair):
        for st in [x for x in ("M", "W", "D") if x in watched]:
            b = standing.standing(by_pair[pair], st, trends.get((pair, st)), vals["close_at_target"])
            if b["state"] == "none":
                continue
            last = b["last"] or {}
            out.append({"pair": pair, "story": st, "side": b["side"], "bias": standing.WORD.get(b["side"], "NONE"),
                        "since": b["since"], "stories": b["stories"], "state": b["state"],
                        "chain": last.get("chain"), "last_status": last.get("status"),
                        "last_target": last.get("target"), "last_level": last.get("level"),
                        "last_confirm": last.get("confirm_time"),
                        "pullback": (b.get("pullback") or {}).get("side")})
    return out


PAPER_CLOSED = ("TP1_HIT", "TP2_HIT", "SL_HIT", "EXPIRED")  # paper outcome known (slk.entry.paper_track)
PAPER_LABEL = "Paper results (signals)"


def _stats(rows):
    closed = [r for r in rows if r.get("status") in PAPER_CLOSED and r.get("result_r") is not None]
    wins = sum(r["status"] in ("TP1_HIT", "TP2_HIT") for r in closed)
    losses = sum(r["status"] == "SL_HIT" for r in closed)
    tp2 = [r for r in closed if r.get("result_r_tp2") is not None]
    return {"closed": len(closed), "wins": wins, "losses": losses,
            "expired": sum(r["status"] == "EXPIRED" for r in closed),
            "tp2_hits": sum(r["status"] == "TP2_HIT" for r in closed),
            "win_pct": round(100.0 * wins / len(closed), 1) if closed else None,
            "total_r": round(sum(float(r["result_r"]) for r in closed), 2),
            "total_r_tp2": round(sum(float(r["result_r_tp2"]) for r in tp2), 2), "closed_tp2": len(tp2)}


def backdated(row):
    """Filled more than an hour before the order was created (rows stored before live marked them BACKDATED):
    the fill happened before anyone could place the order, so it is not a paper result."""
    filled, created = row.get("filled_at"), row.get("created_at")
    if not filled or not created:
        return False
    from datetime import datetime, timedelta
    parse = lambda v: v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "")[:19])  # noqa: E731
    try:
        return parse(filled).replace(tzinfo=None) + timedelta(hours=1) < parse(created).replace(tzinfo=None)
    except (ValueError, TypeError):
        return False


def entries_summary_of(rows):
    """Paper-result summary of entry rows: closed = TP1_HIT / TP2_HIT / SL_HIT / EXPIRED (TP1-variant R final),
    win = TP1 reached, loss = stop before TP1; total_r = TP1 variant, total_r_tp2 = TP2 variant (resolved rows);
    by_model continuation / qmr. Bot signals tracked on closed H1 candles, not broker trades (table orders)."""
    rows = [r for r in rows if not backdated(r)]
    out = {"label": PAPER_LABEL, **_stats(rows), "open": sum(r.get("status") == "TRIGGERED" for r in rows),
           "by_model": {}}
    for m in ("continuation", "qmr"):
        out["by_model"][m] = _stats([r for r in rows if (r.get("model") or "continuation") == m])
    return out


@app.get("/api/entries/summary")
def entries_summary(user=Depends(require_user)):
    # SELECT * (not the result columns by name): works before the live job's db.migrate() added them
    rows = _db(db.query, "SELECT * FROM entries WHERE status IN (%s, %s, %s, %s, %s)", ["TRIGGERED", *PAPER_CLOSED])
    from slk.trading_session import current,started_at
    since=started_at(db)
    rows=current(rows,since)
    result=entries_summary_of(rows)
    result['session_started_at']=since or None
    bishop_rows=_bishop_rows(user['id'])
    resolved=[r for r in bishop_rows if r['status'] in ('WIN','LOSS','BREAK_EVEN') and r.get('result_r') is not None]
    result['bishop']={'closed':len(resolved),'wins':sum(r['status']=='WIN' for r in resolved),
        'losses':sum(r['status']=='LOSS' for r in resolved),'total_r':round(sum(r['result_r'] for r in resolved),2),
        'open':sum(r['status'] in ('PENDING','TRIGGERED') for r in bishop_rows),
        'unknown':sum(r['status']=='UNKNOWN' for r in bishop_rows),'cost_note':'Zero-cost paper estimates',
        'scope':'Most recent 500 Bishop signals; resolved records retained for 30 days'}
    return result


def _bishop_rows(uid):
    from slk.bishop_paper import public_entry
    from slk.trading_session import started_at
    since=started_at(db)
    rows=_db(db.query,'SELECT payload FROM bishop_app_entries WHERE user_id=%s AND created_at>=%s ORDER BY created_at DESC LIMIT 500',(int(uid),since))
    return [public_entry(json.loads(r['payload'])) for r in rows if isinstance(r.get('payload'),str)]


@app.get('/api/bishop/status')
def bishop_status(user=Depends(require_user)):
    rows=_db(db.query,'SELECT pair,activated_at,checked_at,note FROM bishop_app_state WHERE user_id=%s ORDER BY pair',(int(user['id']),))
    return {'strategy':'Bishop','paper_only':True,'markets':rows,'entry_timeframes':['H4','H3','H2','H1'],
        'note':'Bishop confirmation profile with bounded 35-day context (older monthly/weekly context may be unavailable). Primary cTrader FX/continuous Deriv only; H1/H2/H3/H4. Starts with new setups after activation. Zero-cost paper estimates assume submission at setup close; hourly delivery may be later. Ambiguous outcomes stay Unknown.'}


@app.get('/api/bishop/recognition')
def bishop_recognition(user=Depends(require_user)):
    try:
        rows=_db(db.query,'SELECT pair,activated_at,checked_at,payload FROM bishop_flow_state WHERE user_id=%s ORDER BY checked_at DESC',(int(user['id']),))
    except Exception:
        return {'available':False,'markets':[]}
    return {'available':True,'markets':[{'pair':r['pair'],'activated_at':r['activated_at'],'checked_at':r['checked_at'],
        'study':json.loads(r['payload']) if r['payload'] else {'flows':[],'note':'Activated; waiting for the next scan'}} for r in rows],
        'note':'Recognition study only. Plans are not orders or fills. All current watches plus latest 100 completed/retired records per market.'}


@app.get('/api/bishop/rr-study')
def bishop_rr_study(user=Depends(require_user)):
    from slk.bishop_rr import report
    try:
        study_summary,data=_db(report,db,int(user['id']))
    except Exception:
        return {'available':False,'note':'Study is waiting for its first scanner initialization.'}
    entries=[]
    for r in data[:50]:
        tick=float(r['instrument']['tick_size']);o=r['source_order'];proof=r['stop_proof']
        entries.append({'pair':r['pair'],'tf':r['tf'],'side':r['side'],'model':r['model'],'created_at':r['created_at'],
            'entry':o['entry_ticks']*tick,'stop':proof.get('stop_ticks',0)*tick if proof.get('stop_ticks') is not None else None,
            'status':r['status'],'reason':proof.get('reason') or r.get('reason'),
            'variants':{k:{'target':v['order']['target_ticks']*tick,'outcome':'UNKNOWN' if r['status']=='UNKNOWN' or v['observation']['outcome']=='CENSORED' else v['observation']['outcome'],
                'r':None if r['status']=='UNKNOWN' else v['observation'].get('net_r')} for k,v in r['variants'].items()}})
    return {'available':True,'summary':study_summary,'entries':entries,'scope':'Full enrolled history; details show the latest 50. No Telegram notifications.'}


@app.get("/api/entries")
def entries(status: str = "", limit: int = 100, strategy: str = "", user=Depends(require_user)):
    if strategy not in ("", "kk", "bishop"):raise HTTPException(422,"Unknown entry strategy")
    sql = "SELECT * FROM entries"
    args = []
    if status.lower() == "closed":
        sql += " WHERE status IN (%s, %s, %s, %s)"
        args += list(PAPER_CLOSED)
    elif status:
        sql += " WHERE status = %s"
        args.append(status.upper())
    sql += " ORDER BY created_at DESC LIMIT %s"
    kk=[] if strategy=='bishop' else _db(db.query, sql, args + [_clamp(limit)])
    from slk.trading_session import current,started_at
    kk=current(kk,started_at(db))
    for row in kk:row.update(strategy='kk',strategy_label='KK · Paper',paper_only=True,backdated=row.get('status')=='BACKDATED' or backdated(row))
    bishop=[] if strategy=='kk' else _bishop_rows(user['id'])
    if status.lower()=='closed':bishop=[r for r in bishop if r['status'] in ('WIN','LOSS','BREAK_EVEN','EXPIRED','CANCELLED','REPLACED')]
    elif status:bishop=[r for r in bishop if r['status']==status.upper()]
    def sort_key(row):return str(row.get('created_at') or '')[:19].replace('T',' ')
    from demo_review import attach_execution
    return attach_execution(db,user['id'],sorted([*kk,*bishop],key=sort_key,reverse=True)[:_clamp(limit)])


@app.get("/api/orders")
def orders(limit: int = 100, user=Depends(require_user)):
    return _db(db.query, "SELECT * FROM orders ORDER BY id DESC LIMIT %s", [_clamp(limit)])


@app.get("/api/runs")
def runs(limit: int = 30, user=Depends(require_user)):
    rows = _db(db.query, "SELECT * FROM runs ORDER BY id DESC LIMIT %s", [_clamp(limit, 200)])
    for r in rows:
        p, s, f = r.get("planned_at"), r.get("started_at"), r.get("finished_at")
        r["delay_s"] = (s - p).total_seconds() if p and s and hasattr(s, "__sub__") else None
        r["duration_s"] = (f - s).total_seconds() if s and f and hasattr(f, "__sub__") else None
    return rows


@app.get("/api/settings/schema")
def settings_schema(user=Depends(require_user)):
    schema = S.schema_json()
    groups = {}
    catalogue = Path(__file__).resolve().parents[1] / "data" / "broker_symbols.json"
    if catalogue.exists():
        data = json.loads(catalogue.read_text())
        groups = {r["key"]: "IC Markets · " + instruments.market_category(r["name"]) for r in data["symbols"]}
        choices = sorted({r["key"] for r in data["symbols"] if 3 <= len(r["key"]) <= 12})
        for field in schema["settings"]:
            if field["name"] == "pairs":
                field["choices"] = choices
                field["help"] = ("IC Markets account symbols. Select markets you want scanned. "
                                 + ("Empty = default 28 FX pairs." if user["id"] == tenancy.owner_id() else "Up to 30 markets. Empty restores your three starter pairs."))
        schema["broker_catalogue"] = {"updated_at": data["updated_at"], "count": len(choices)}
    deriv=instruments.deriv_symbols()
    for field in schema["settings"]:
        if field["name"]=="pairs":
            field["choices"]=sorted(set(field["choices"])|{r["key"] for r in deriv})
            field["groups"]={**groups, **{r["key"]:"Deriv · "+instruments.market_category(r["symbol"],r.get("market")) for r in deriv}}
            field["labels"]={r["key"]:"Deriv · "+r["name"]+" ("+r["key"]+")" for r in deriv}
            field["help"]+=" Deriv labels use its public API and UTC candles; broker order execution is unavailable for these markets."
    if "broker_catalogue" in schema:
        schema["broker_catalogue"]["count"]=len(next(f for f in schema["settings"] if f["name"]=="pairs")["choices"])
        schema["broker_catalogue"]["deriv_count"]=len(deriv)
    if user["id"] != tenancy.owner_id():
        for field in schema["settings"]:
            if field["name"] == "auto_trade":
                field["choices"] = ["off"]
                field["help"] = "Alerts and paper tracking only. Broker trading is unavailable for this account."
    return schema


@app.get("/api/settings")
def get_settings(user=Depends(require_user)):
    return S.as_strings(_db(db.get_settings))


def clean_settings(body) -> dict:
    try:
        return S.clean_all(body)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@app.post("/api/settings")
def post_settings(body: dict = Body(...), user=Depends(require_user)):
    changes = clean_settings(body)
    if user["id"] != tenancy.owner_id():
        if changes.get("auto_trade", "off") != "off":
            raise HTTPException(422, "Broker trading is unavailable for this account; leave auto_trade off.")
        if "pairs" in changes and len(changes["pairs"].split(",")) > 30:
            raise HTTPException(422, "Select up to 30 markets per watchlist.")
        # Empty = no surprise expansion to the legacy owner's 28-market watchlist.
        if "pairs" in changes and not changes["pairs"]:
            changes["pairs"] = tenancy.STARTER["pairs"]
    _db(db.set_settings, changes)
    return get_settings(user)


@app.post("/api/entries/{entry_id}/approve")
def approve(entry_id: int, request: Request, user=Depends(require_user)):
    if getattr(request.state, "auth_method", "") != "telegram":
        raise HTTPException(403, "Approve broker orders from the Telegram Mini App.")
    if user["id"] != tenancy.owner_id():
        raise HTTPException(403, "Broker order approval is available only to the account owner.")
    st = S.load(_db(db.get_settings))  # invalid stored values -> defaults (off)
    if st["auto_trade"] != "confirm":
        raise HTTPException(409, "auto_trade is not 'confirm'")
    if st["kill_switch"] == "on":
        raise HTTPException(409, "kill switch is on")
    owned=_db(db.query,"SELECT pair FROM entries WHERE id=%s",(entry_id,))
    if owned and instruments.is_deriv(owned[0]["pair"]):
        raise HTTPException(409,"Deriv markets provide signals only; broker order execution is unavailable.")
    n = _db(db.execute, "UPDATE entries SET status = 'APPROVED' WHERE id = %s AND status = 'PENDING'", (entry_id,))
    if not n:
        raise HTTPException(409, "entry not found or not PENDING")
    return {"id": entry_id, "status": "APPROVED"}


# ---------------------------------------------------------------- Telegram bot commands (webhook)
def owner_chat_id() -> str:
    return (os.environ.get("TELEGRAM_CHAT_ID", "").strip() or OWNER_CHAT_ID)


def bot_reply(update: dict):
    """Webhook reply for one Telegram update, or None. Only the owner's chat gets an answer; only /terms is known.
    The reply goes back in the webhook response body (Telegram runs it as a sendMessage call), so the web service
    needs no outbound request and never handles the bot token here."""
    msg = update.get("message") or update.get("edited_message") or {}
    chat = (msg.get("chat") or {}).get("id")
    if chat is None or str(chat) != owner_chat_id() or not T.is_terms(msg.get("text")):
        return None
    return {"method": "sendMessage", "chat_id": chat, "text": T.TERMS, "disable_web_page_preview": True}


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    """Telegram setWebhook target (HANDOVER.md: owner sets TELEGRAM_WEBHOOK_SECRET on Render and registers the URL
    with that secret_token). Requests without the matching X-Telegram-Bot-Api-Secret-Token header are refused;
    with no secret configured the endpoint is off."""
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    got = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not secret or not hmac.compare_digest(got.encode(), secret.encode()):
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        update = await request.json()
    except Exception:  # noqa: BLE001 - junk body: acknowledge so Telegram does not retry
        return {"ok": True}
    reply = bot_reply(update if isinstance(update, dict) else {})
    return reply or {"ok": True}


# ------------------------------------------------------- AI reviewer bot (@Solivag_bot) instant commands
# The AI reviewer is a separate bot with its own token. Register its webhook at POST /telegram/ai-webhook
# (secret_token = AI_REVIEW_WEBHOOK_SECRET); owner commands are then forwarded to the ai-review workflow at once
# through GH_DISPATCH_TOKEN instead of waiting for the hourly poll. Reply is returned in the webhook body.
import asyncio
import re as _re
_AI_CMD = _re.compile(r"^/(analy[sz]e|help|start|ai_pause|ai_resume|ai_status|ai_stats|ai_review|pause|resume|status|stats)(?:@\w+)?(?:\s+([A-Za-z0-9._/-]{1,32}))?\s*$")


_albums: dict = {}   # media_group_id -> commands of the pictures received so far


def ai_command(update: dict):
    """(command_text, ack_text) for an owner command to the AI reviewer, else None. Owner private chat only."""
    msg = update.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    sender = (msg.get("from") or {}).get("id")
    if chat is None or str(chat) != owner_chat_id() or (sender is not None and str(sender) != owner_chat_id()):
        return None
    raw = (msg.get("text") or msg.get("caption") or "").strip()
    photos = msg.get("photo")
    doc = msg.get("document") or {}
    img = (photos[-1].get("file_id") if isinstance(photos, list) and photos else
           doc.get("file_id") if str(doc.get("mime_type", ""))[:6] == "image/" else None)
    if img and _re.fullmatch(r"[A-Za-z0-9_-]{8,200}", str(img)):
        body = raw[:1500]
        if body.lower().startswith(("/ask", "/chat")):
            body = _re.sub(r"^/(?:ask|chat)(?:@\w+)?\s*", "", body, flags=_re.I)
        return ("/ask " + body + " [img:" + img + "]").replace("/ask  ", "/ask "), \
            "Got your screenshot. Reading it now, reply in about 1-2 minutes. Analysis only, nothing is traded."
    chat_m = _re.match(r"^/(?:ask|chat)(?:@\w+)?\b\s*(.*)$", raw, _re.S | _re.I)
    if chat_m or (raw and not raw.startswith("/")):
        # Free-form chat about a pair: forwarded whole (capped) and answered by the reviewer workflow.
        body = (chat_m.group(1) if chat_m else raw).strip()[:1500]
        cmd = "/ask " + body if body else "/ask"
        return cmd, "Looking at the charts now. Reply in about 1-2 minutes. Analysis only, nothing is traded."
    m = _AI_CMD.match(raw)
    if not m:
        return None
    name, arg = m.group(1), m.group(2)
    if name in ("help", "start"):
        return "", "Commands:\n/ask PAIR what you see - chat with the AI about a pair (e.g. /ask BNBUSD I am short from 440, is it okay?). You can attach a screenshot of your marked-up chart (entry, SL, TP) as a photo with that text as its caption. Then just keep typing to continue.\n/analyze PAIR - analysis now with fresh cTrader candles (e.g. /analyze EURUSD or /analyze JP225)\n/ai_stats - results of AI proposals (wins, losses, net R)\n/ai_status - what each pair is waiting for\n/ai_review - review all aligned pairs now\n/ai_pause and /ai_resume - pause or resume automatic reviews\n/help - this list\nShadow only: nothing here places a trade."
    if name.startswith("analy"):
        pair = _re.sub(r"[/._-]", "", arg or "").upper()
        if not _re.fullmatch(r"[A-Z0-9]{3,12}", pair):
            return "", "Usage: /analyze GBPUSD"
        return f"/analyze {pair}", f"Analysing {pair} now with fresh cTrader candles. Result in about 1-2 minutes. No trade will be placed."
    return "/" + name, "On it."


def dispatch_ai_review(token, command, opener=None):
    """workflow_dispatch of ai-review.yml with the owner command as input. Returns the HTTP status (204 = started)."""
    import urllib.request
    import urllib.error
    wf = os.environ.get("AI_REVIEW_WORKFLOW", "ai-review.yml")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{GH_REPO}/actions/workflows/{wf}/dispatches",
        data=json.dumps({"ref": GH_REF, "inputs": {"command": command}}).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "slk-miniapp"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as exc:
        return exc.code


@app.post("/telegram/ai-webhook")
async def telegram_ai_webhook(request: Request):
    secret = os.environ.get("AI_REVIEW_WEBHOOK_SECRET", "")
    got = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not secret or not hmac.compare_digest(got.encode(), secret.encode()):
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        update = await request.json()
    except Exception:  # noqa: BLE001 - junk body: acknowledge so Telegram does not retry
        return {"ok": True}
    parsed = ai_command(update if isinstance(update, dict) else {})
    if not parsed:
        return {"ok": True}
    command, ack = parsed
    chat = update["message"]["chat"]["id"]
    gid = update["message"].get("media_group_id")
    if gid and "[img:" in command:
        # An album arrives as one update per picture: gather them for a moment and send ONE question with every image.
        gid = str(gid)[:64]
        if gid in _albums:
            _albums[gid].append(command)
            return {"ok": True}
        _albums[gid] = [command]
        await asyncio.sleep(2.5)
        cmds = _albums.pop(gid, [command])
        ids = list(dict.fromkeys(i for c in cmds for i in _re.findall(r"\[img:([A-Za-z0-9_-]{8,200})\]", c)))[:4]
        bodies = [_re.sub(r"\s*\[img:[A-Za-z0-9_-]+\]", "", c).strip() for c in cmds]
        body = next((b for b in bodies if b not in ("", "/ask")), "/ask")
        command = body + "".join(" [img:" + i + "]" for i in ids)
        ack = f"Got your {len(ids)} screenshots. Reading them now, reply in about 1-2 minutes. Analysis only, nothing is traded." if len(ids) > 1 else ack
    reply = {"method": "sendMessage", "chat_id": chat, "text": ack}
    if not command:
        return reply
    token = os.environ.get("GH_DISPATCH_TOKEN", "")
    if not token:
        reply["text"] = "Cannot start the reviewer: GH_DISPATCH_TOKEN is not set on the web service."
        return reply
    try:
        status = await run_in_threadpool(dispatch_ai_review, token, command)
    except Exception as e:  # noqa: BLE001 - never echo the token
        log.warning("ai dispatch failed: %s", type(e).__name__)
        status = 0
    if status != 204:
        reply["text"] = f"Could not start the reviewer (GitHub HTTP {status})."
    return reply


# ------------------------------------------------------------------ hourly tick (GitHub cron is unreliable)
# GitHub's own "hourly" schedule fired only every 4-5 hours (Oct 2026). An outside timer (cron-job.org, free) calls
# /cron/tick every hour with the CRON_SECRET; this server then starts the live workflow through the GitHub API with
# GH_DISPATCH_TOKEN (fine-grained token: this one repo, Actions read/write only). Both live on Render only.
GH_REPO = (os.environ.get("GH_REPO") or os.environ.get("GITHUB_REPO") or "thesolivag/Practice").strip()
GH_WORKFLOW = os.environ.get("GH_WORKFLOW", "live.yml")
GH_REF = os.environ.get("GH_REF", "claude-kevin-king")
TICK_MIN_GAP = 10 * 60  # seconds: repeated ticks inside this window start nothing
_last_tick = {"t": 0.0}


def dispatch_live(token, opener=None):
    """POST workflow_dispatch for the live workflow (inputs tick=1 = obey FX hours like a scheduled run). Returns
    the HTTP status (204 = started)."""
    import urllib.request
    import urllib.error
    req = urllib.request.Request(
        f"https://api.github.com/repos/{GH_REPO}/actions/workflows/{GH_WORKFLOW}/dispatches",
        data=json.dumps({"ref": GH_REF, "inputs": {"tick": "1"}}).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "slk-miniapp"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as exc:
        # Expose only the numeric status, never headers, token or response body.
        return exc.code


@app.api_route("/cron/tick", methods=["GET", "POST"])
def cron_tick(request: Request):
    """Start the live bias run. Needs ?key=<CRON_SECRET> (or header X-Cron-Secret); off when CRON_SECRET or
    GH_DISPATCH_TOKEN is not set."""
    secret, token = os.environ.get("CRON_SECRET", ""), os.environ.get("GH_DISPATCH_TOKEN", "")
    got = request.headers.get("X-Cron-Secret") or request.query_params.get("key") or ""
    if not secret or not token or not hmac.compare_digest(got.encode(), secret.encode()):
        raise HTTPException(status_code=403, detail="forbidden")
    now = time.time()
    if now - _last_tick["t"] < TICK_MIN_GAP:
        return {"ok": True, "started": False, "note": "already started in the last 10 minutes"}
    try:
        status = dispatch_live(token)
    except Exception as e:  # noqa: BLE001 - never echo the token
        log.warning("tick dispatch failed: %s", type(e).__name__)
        raise HTTPException(status_code=502, detail=f"GitHub dispatch failed ({type(e).__name__})")
    if status != 204:
        raise HTTPException(status_code=502, detail=f"GitHub dispatch HTTP {status}: " + {401: "token invalid or expired; replace GH_DISPATCH_TOKEN", 403: "access denied; check token Actions read/write permission and repository access", 404: "repository or workflow inaccessible; check GH_REPO and token repository selection", 422: "check GH_REF and workflow_dispatch inputs"}.get(status, "GitHub rejected the dispatch request"))
    _last_tick["t"] = now
    return {"ok": True, "started": True}


_news_lock = threading.Lock()


@app.api_route("/cron/news", methods=["GET", "POST"])
def news_tick(request: Request):
    secret=os.environ.get("CRON_SECRET", "")
    got=request.headers.get("X-Cron-Secret") or request.query_params.get("key") or ""
    if not secret or not hmac.compare_digest(got.encode(),secret.encode()):
        raise HTTPException(403,"forbidden")
    # Run in-process on Render; no need to start a GitHub job for each external tick.
    from slk import news
    if not _news_lock.acquire(blocking=False):
        return {"ok":True,"skipped":"news tick already running"}
    try:
        return _db(news.tick)
    finally:
        _news_lock.release()


@app.get("/extension/download")
def extension_download():
    import io
    import zipfile
    directory = Path(__file__).resolve().parents[1] / "extension"
    if not (directory / "manifest.json").is_file():
        raise HTTPException(404, "Extension package is unavailable.")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(directory.rglob("*")):
            if path.is_file() and not path.is_symlink() and path.suffix in {".json", ".js", ".html", ".css", ".png", ".md"}:
                archive.write(path, path.relative_to(directory).as_posix())
    output.seek(0)
    return StreamingResponse(output, media_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="slk-chart-alerts.zip"', "Cache-Control": "no-store"})


_personal_scan_lock = threading.Lock()


def run_personal_scan():
    # Own the in-process lock inside the worker: an interrupted HTTP response
    # cannot strand it. The database lease also covers other server replicas.
    if not _personal_scan_lock.acquire(blocking=False):
        return
    try:
        from slk import db as scanner_db, user_alerts
        from slk.jobs import feed_lock
        with feed_lock(scanner_db,0,name="slk_personal_feed") as acquired:
            if not acquired:
                return
            result = user_alerts.tick(budget_seconds=40,max_pairs=4)
            log.info("Personal check: processed=%s sent=%s deferred=%s", result.get("processed"),result.get("sent"),result.get("deferred"))
    except Exception as exc:
        log.warning("Personal check deferred: %s",type(exc).__name__)
    finally:
        _personal_scan_lock.release()


@app.api_route("/cron/alerts", methods=["GET", "POST"])
def alerts_tick(request: Request, background_tasks: BackgroundTasks):
    secret = os.environ.get("CRON_SECRET", "")
    got = request.headers.get("X-Cron-Secret") or request.query_params.get("key") or ""
    if not secret or not hmac.compare_digest(got.encode(), secret.encode()):
        raise HTTPException(403, "forbidden")
    if drake_watchdog.due():  # every 5 min: restart the Drake gold bot workflow if no run is active
        background_tasks.add_task(drake_watchdog.run_safely)
    with tenancy.scope(None):
        waiting = _db(db.query, "SELECT COUNT(*) AS n FROM manual_alerts WHERE status IN ('ACTIVE','TRIGGERED')")
    if not waiting or not int(waiting[0]["n"]):
        return {"ok":True,"accepted":False,"note":"No pending watches."}
    now = int(time.time())
    key = "personal_alerts_last_minute"
    with tenancy.scope(None):
        _db(db.execute, "INSERT IGNORE INTO settings (k,v) VALUES (%s,%s)", (key,"0"))
        claimed = _db(db.execute, "UPDATE settings SET v=%s WHERE k=%s AND CAST(v AS UNSIGNED)<=%s",
                      (str(now),key,now-55))
    if not claimed:
        return {"ok":True,"accepted":False,"note":"A check was accepted in the last 55 seconds."}
    background_tasks.add_task(run_personal_scan)
    return {"ok":True,"accepted":True,"note":"One-minute check accepted for background processing; pending watches catch up on later calls if busy or restarted."}


@app.get("/api/recovery")
def recovery_status(user=Depends(require_user)):
    from slk import recovery, postgres
    return {"postgresql": postgres.enabled(), "notifications_paused": recovery.active()}
