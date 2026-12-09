"""Keep the Drake gold bot (GitHub workflow drake-gold-paper.yml) alive from the minute cron.

/cron/alerts is called every minute by the external cron. At most every CHECK_GAP seconds this looks at the Drake
workflow's runs with GH_DISPATCH_TOKEN; if no run is queued or running, it starts one with mode=auto (the workflow
then picks live or wait from the UTC clock). Crash-loop guard: no start when MAX_RECENT runs began in the last
30 minutes. Never logs the token or response bodies.
"""
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("slk.webapp")
GH_REPO = (os.environ.get("GH_REPO") or "thesolivag/Practice").strip()
WORKFLOW = os.environ.get("DRAKE_WORKFLOW", "drake-gold-paper.yml")
REF = os.environ.get("DRAKE_REF", "main")
CHECK_GAP = 5 * 60
MAX_RECENT = 5
_state = {"t": 0.0}
_lock = threading.Lock()


def _gh(token, method, path, body=None, opener=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{GH_REPO}/actions/workflows/{WORKFLOW}/{path}",
                                 data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "slk-miniapp"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=20) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        return exc.code, None


def due(now=None):
    """True at most once per CHECK_GAP (claims the slot)."""
    now = time.time() if now is None else now
    with _lock:
        if now - _state["t"] < CHECK_GAP:
            return False
        _state["t"] = now
        return True


def check(opener=None, now=None):
    """Start the Drake bot if no run is active. Returns a short status string."""
    token = os.environ.get("GH_DISPATCH_TOKEN", "")
    if not token or os.environ.get("DRAKE_WATCHDOG", "on").lower() in ("off", "0", "no"):
        return "off"
    st, data = _gh(token, "GET", "runs?per_page=20", opener=opener)
    if st != 200 or not data:
        log.warning("Drake watchdog: listing runs failed HTTP %s", st)
        return f"list failed {st}"
    runs = data.get("workflow_runs") or []
    if any(r.get("status") != "completed" for r in runs):
        return "alive"
    now = time.time() if now is None else now
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 1800))
    recent = sum(1 for r in runs if (r.get("created_at") or "") > since)
    if recent >= MAX_RECENT:
        log.warning("Drake watchdog: bot down but %s runs in 30 min; not restarting (crash loop?)", recent)
        return "crash-loop guard"
    st, _ = _gh(token, "POST", "dispatches", {"ref": REF, "inputs": {"mode": "auto", "until": "00:00"}}, opener=opener)
    log.warning("Drake watchdog: bot was down, dispatch HTTP %s", st)
    return "restarted" if st == 204 else f"dispatch failed {st}"


def run_safely():
    try:
        check()
    except Exception as exc:  # noqa: BLE001 - never break the alerts cron
        log.warning("Drake watchdog error: %s", type(exc).__name__)
