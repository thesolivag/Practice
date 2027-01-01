"""Standalone charts must use IC feed and never share signed cursors across users."""
import sys
import threading
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'webapp'))
import chart_site

@pytest.fixture
def source(monkeypatch):
    chart_site._CACHE.clear()
    chart_site._INFLIGHT.clear()
    monkeypatch.setattr(chart_site.live_history, "load", lambda *a: {"rows": [], "provider": "ctrader", "refresh_pending": False})
    monkeypatch.setattr(chart_site.journal_replay, 'price_source', lambda body, **kw: {'pair':body['pair'], 'anchor':body['start'], 'mode':'price'})
    view=Mock(side_effect=lambda db, uid, src, **kw: {'available':True,'provider':'ctrader','cursor':f'user-{uid}','bars':[]})
    monkeypatch.setattr(chart_site.journal_replay, 'replay_view', view)
    return view

def test_user_cursor_isolation_and_cache(source):
    first=chart_site.latest(None, 1, 'EURUSD', 'H1')
    assert chart_site.latest(None, 1, 'EURUSD', 'H1') == first
    second=chart_site.latest(None, 2, 'EURUSD', 'H1')
    assert first['cursor'] != second['cursor']
    assert source.call_count == 2

def test_substitute_feed_rejected(source):
    source.side_effect=None
    source.return_value={'available':True,'provider':'dukascopy'}
    with pytest.raises(HTTPException) as e: chart_site.latest(None, 1, 'EURUSD', 'H1')
    assert e.value.status_code == 503

def test_deriv_rejected(source):
    with pytest.raises(HTTPException) as e: chart_site.latest(None, 1, 'DVR75', 'H1')
    assert e.value.status_code == 422
    source.assert_not_called()

def test_requires_authentication(source):
    app=FastAPI()
    def deny():raise HTTPException(401, 'Connect')
    chart_site.register_routes(app, deny, None)
    response=TestClient(app).get('/api/charts/latest?pair=EURUSD')
    assert response.status_code == 401
    assert TestClient(app).get('/api/charts/quote?pair=EURUSD').status_code == 401
    source.assert_not_called()

@pytest.mark.parametrize('timeframe', ['M5', 'H4', 'D', 'W'])
def test_live_source_keeps_hour_anchor_for_history(source, monkeypatch, timeframe):
    now=1797726840  # Deliberately between hourly boundaries.
    monkeypatch.setattr(chart_site.time, 'time', lambda: now)
    chart_site.latest(None, 1, 'BTCUSD', timeframe)
    call=source.call_args
    assert call.args[2]['anchor'] == now//3600*3600
    assert call.kwargs['cursor']['revealed'] == now//60*60
    assert call.args[2]['anchor'] <= call.kwargs['cursor']['revealed']

def test_live_anchor_passes_real_history_source_validation(monkeypatch):
    chart_site._CACHE.clear()
    chart_site._INFLIGHT.clear()
    monkeypatch.setattr(chart_site.live_history, "load", lambda *a: {"rows": [], "provider": "ctrader", "refresh_pending": False})
    now=1797726840
    monkeypatch.setattr(chart_site.time, 'time', lambda: now)
    monkeypatch.setattr(chart_site.journal_replay, 'known_pairs', lambda: {'BTCUSD'})
    def view(db, uid, src, cursor, timeframe, **kwargs):
        restored=chart_site.journal_replay._cursor_source(db, uid, {
            'mode':'price','pair':src['pair'],'anchor':src['anchor']})
        assert restored['anchor']==src['anchor']
        assert cursor['revealed']==now//60*60
        return {'available':True,'provider':'ctrader','bars':[]}
    monkeypatch.setattr(chart_site.journal_replay, 'replay_view', view)
    assert chart_site.latest(None,1,'BTCUSD','H4')['available']


@pytest.mark.parametrize('timeframe', ['D', 'W'])
def test_daily_weekly_open_from_recent_broker_bars_without_replay_cache(monkeypatch, timeframe):
    chart_site._CACHE.clear()
    chart_site._INFLIGHT.clear()
    now = int(datetime(2027, 1, 1, 12, tzinfo=timezone.utc).timestamp())
    monkeypatch.setattr(chart_site.time, 'time', lambda: now)
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN', 'test-signing-key')
    hi = now // 3600 * 3600
    rows = [[t, 100, 101, 99, 100.5] for t in range(hi - 14 * 86400, hi, 3600)]
    monkeypatch.setattr(chart_site.live_history, 'load',
                        lambda *args: {'rows': rows, 'provider': 'ctrader', 'refresh_pending': False})

    class NoReplayCache:
        def query(self, *args):
            raise AssertionError('Recent daily and weekly charts must not require replay storage')

    result = chart_site.latest(NoReplayCache(), 1, 'BTCUSD', timeframe)
    assert result['available'] and result['provider'] == 'ctrader'
    assert result['bars'] and result['cursor']
    assert result['market_open'] and result['candle_open'] <= now < result['candle_close']

def test_unavailable_retains_actionable_loader_message(source):
    source.side_effect=None
    source.return_value={'available':False,'status':'queued','message':'Broker history is busy; retry shortly.'}
    result=chart_site.latest(None,1,'UK100','H4')
    assert result['message']=='Broker history is busy; retry shortly.'
    assert result['status']=='queued'


def test_slow_daily_load_does_not_block_cached_or_other_chart(source):
    cached = chart_site.latest(None, 1, 'EURUSD', 'H1')
    started = threading.Event()
    release = threading.Event()

    def view(db, uid, src, **kwargs):
        if kwargs['timeframe'] == 'D':
            started.set()
            assert release.wait(5), 'Test did not release the blocked daily load'
        return {'available': True, 'provider': 'ctrader', 'cursor': f"{uid}:{src['pair']}", 'bars': []}

    source.side_effect = view
    with ThreadPoolExecutor(max_workers=3) as pool:
        slow = pool.submit(chart_site.latest, None, 1, 'GBPUSD', 'D')
        try:
            assert started.wait(2)
            hit = pool.submit(chart_site.latest, None, 1, 'EURUSD', 'H1')
            assert hit.result(timeout=1) == cached
            other = pool.submit(chart_site.latest, None, 1, 'BTCUSD', 'H4')
            assert other.result(timeout=1)['available']
            duplicate = pool.submit(chart_site.latest, None, 1, 'GBPUSD', 'D')
            assert duplicate.result(timeout=1)['status'] == 'loading'
            assert source.call_count == 3  # Seed, daily, BTC; no duplicate daily load.
        finally:
            release.set()
        assert slow.result(timeout=2)['available']
    assert not chart_site._INFLIGHT


def test_failed_load_does_not_leave_chart_marked_inflight(source):
    source.side_effect = RuntimeError('Fixture failure')
    with pytest.raises(RuntimeError):
        chart_site.latest(None, 1, 'EURUSD', 'H1')
    assert not chart_site._INFLIGHT
    source.side_effect = None
    source.return_value = {'available': True, 'provider': 'ctrader', 'bars': []}
    assert chart_site.latest(None, 1, 'EURUSD', 'H1')['available']
