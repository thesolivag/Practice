import sys
from pathlib import Path
from unittest.mock import Mock
import threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'webapp'))
import live_history as history
from slk import replay_cache


def test_missing_older_month_does_not_hide_closed_session_bars():
    now=1801526400
    hi=now//3600*3600
    rows=[[hi-72*3600,100,102,99,101]]
    db=Mock()
    db.query.side_effect=lambda sql,args: [{'payload':replay_cache.encode(rows),'provider':'ctrader','updated_at':now}] if args[1]==replay_cache.month_bounds(hi-1)[0] else []
    result=history._seed(db,'UK100',now)
    assert result['rows']==rows


def test_existing_snapshot_returns_without_waiting_for_broker(monkeypatch):
    history._CACHE.clear();history._PENDING.clear();history._LAST.clear()
    now=1801526400
    result={'rows':[[now-3600,100,102,99,101]],'provider':'ctrader','checked_at':now-120}
    monkeypatch.setattr(history,'_seed',lambda *a:result)
    workers=[]
    class Worker:
        def __init__(self,**kwargs):workers.append(kwargs)
        def start(self):pass
    monkeypatch.setattr(history.threading,'Thread',Worker)
    assert history.load(None,'UK100',now)['rows']==result['rows']
    assert history.load(None,'UK100',now)['refresh_pending']
    assert len(workers)==1
    history._PENDING.clear()


def test_first_request_schedules_one_bounded_refresh(monkeypatch):
    history._CACHE.clear();history._PENDING.clear();history._LAST.clear()
    monkeypatch.setattr(history,'_seed',lambda *a:None)
    workers=[]
    class Worker:
        def __init__(self,**kwargs):workers.append(kwargs)
        def start(self):pass
    monkeypatch.setattr(history.threading,'Thread',Worker)
    assert history.load(None,'BTCUSD',1801526400) is None
    assert history.load(None,'BTCUSD',1801526400) is None
    assert len(workers)==1
    history._PENDING.clear()


def test_broker_connection_is_reused_and_dead_connection_replaced(monkeypatch):
    import types
    import slk
    first=Mock(_dead=False); second=Mock(_dead=False)
    opener=Mock(side_effect=[first,second])
    module=types.SimpleNamespace(_open_ctrader=opener)
    monkeypatch.setitem(sys.modules,'slk.alert_data',module)
    monkeypatch.setattr(slk,'alert_data',module,raising=False)
    monkeypatch.setattr(history,'_CLIENT',None)
    monkeypatch.setattr(history,'_CLIENT_AT',0)
    assert history._broker_client() is first
    assert history._broker_client() is first
    assert opener.call_count==1
    first._dead=True
    assert history._broker_client() is second
    first.close.assert_called_once()
    assert second.timeout==8


def test_old_broker_connection_is_replaced(monkeypatch):
    import types
    import slk
    old=Mock(_dead=False); fresh=Mock(_dead=False)
    module=types.SimpleNamespace(_open_ctrader=Mock(return_value=fresh))
    monkeypatch.setitem(sys.modules,'slk.alert_data',module)
    monkeypatch.setattr(slk,'alert_data',module,raising=False)
    monkeypatch.setattr(history,'_CLIENT',old)
    monkeypatch.setattr(history,'_CLIENT_AT',history.time.monotonic()-301)
    assert history._broker_client() is fresh
    old.close.assert_called_once()
