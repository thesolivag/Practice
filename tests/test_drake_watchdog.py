import json
import time
import tests.test_webapp  # noqa: F401  (puts webapp/ on sys.path)
import drake_watchdog as W


class R:
    def __init__(s, status, body=None): s.status, s.b = status, body
    def read(s): return json.dumps(s.b).encode() if s.b is not None else b""
    def __enter__(s): return s
    def __exit__(s, *a): return False


def opener_for(runs, calls):
    def op(req, timeout=20):
        calls.append((req.get_method(), req.full_url, req.data))
        return R(200, {"workflow_runs": runs}) if req.get_method() == "GET" else R(204)
    return op


def iso(t): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def test_off_without_token(monkeypatch):
    monkeypatch.delenv("GH_DISPATCH_TOKEN", raising=False)
    assert W.check(opener=lambda *a, **k: 1 / 0) == "off"


def test_alive_does_nothing(monkeypatch):
    monkeypatch.setenv("GH_DISPATCH_TOKEN", "t"); calls = []
    runs = [{"status": "pending", "created_at": iso(time.time())}, {"status": "completed", "created_at": iso(0)}]
    assert W.check(opener=opener_for(runs, calls)) == "alive" and [c[0] for c in calls] == ["GET"]


def test_down_restarts_auto_on_main(monkeypatch):
    monkeypatch.setenv("GH_DISPATCH_TOKEN", "t"); calls = []
    runs = [{"status": "completed", "created_at": iso(time.time() - 7200)}]
    assert W.check(opener=opener_for(runs, calls)) == "restarted"
    m, url, data = calls[1]
    assert m == "POST" and url.endswith("/drake-gold-paper.yml/dispatches")
    assert json.loads(data) == {"ref": "main", "inputs": {"mode": "auto", "until": "00:00"}}


def test_crash_loop_guard(monkeypatch):
    monkeypatch.setenv("GH_DISPATCH_TOKEN", "t"); calls = []
    runs = [{"status": "completed", "created_at": iso(time.time() - 60 * i)} for i in range(5)]
    assert W.check(opener=opener_for(runs, calls)) == "crash-loop guard" and len(calls) == 1


def test_due_throttles():
    W._state["t"] = 0
    assert W.due(1000) and not W.due(1100) and W.due(1000 + W.CHECK_GAP)
