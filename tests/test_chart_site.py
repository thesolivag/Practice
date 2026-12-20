"""Standalone charts must use IC feed and never share signed cursors across users."""
import sys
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

def test_unavailable_retains_actionable_loader_message(source):
    source.side_effect=None
    source.return_value={'available':False,'status':'queued','message':'Broker history is busy; retry shortly.'}
    result=chart_site.latest(None,1,'UK100','H4')
    assert result['message']=='Broker history is busy; retry shortly.'
    assert result['status']=='queued'
