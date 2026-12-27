import io,json
from unittest.mock import patch
import pandas as pd
from slk import alignment_bot as B
from slk.alignment_status import reading_label
from webapp import alignment_refresh as refresh


def test_closed_weekend_uses_last_expected_fx_hour(monkeypatch):
    now=pd.Timestamp('2026-12-26T12:30Z')
    # Use the application's FX calendar to locate the last completed trading bar.
    expected=now.floor('h')-pd.Timedelta(hours=1)
    while B.store.fx_closed(expected):expected-=pd.Timedelta(hours=1)
    h=pd.DataFrame({'open':[1.0],'high':[1.2],'low':[.9],'close':[1.1]},index=pd.DatetimeIndex([expected]))
    monkeypatch.setattr(B.pd.Timestamp,'now',lambda **k:now)
    monkeypatch.setattr(B.live,'prepare_candles',lambda *a:{})
    monkeypatch.setattr(B.store,'recent',lambda *a:h)
    monkeypatch.setattr(B,'evaluate',lambda *a:('UP','W UP\nD UP\nH4 UP'))
    result=list(B.scan({'EURUSD':'W D H4'}))[0][1]
    assert result[0]=='UP' and result[2]['fresh'] is True and result[2]['market_closed'] is True
    assert 'market closed' in reading_label({'status':result[0],**result[2]})


def test_delayed_candles_show_last_known_reading_without_new_alert(monkeypatch):
    now=pd.Timestamp('2026-12-27T22:30Z');latest=pd.Timestamp('2026-12-24T21:00Z')
    h=pd.DataFrame({'open':[1.0],'high':[1.2],'low':[.9],'close':[1.1]},index=pd.DatetimeIndex([latest]))
    monkeypatch.setattr(B.pd.Timestamp,'now',lambda **k:now)
    monkeypatch.setattr(B.live,'prepare_candles',lambda *a:{})
    monkeypatch.setattr(B.store,'recent',lambda *a:h)
    clocks=[]
    monkeypatch.setattr(B,'evaluate',lambda p,f,h,at:clocks.append(at) or ('UP','details'))
    result=list(B.scan({'EURUSD':'W D H4'}))[0][1]
    assert result[2]['fresh'] is False and clocks==[latest+pd.Timedelta(hours=1)]
    state={**B.initial(),'pairs':{'EURUSD':None}}
    assert B.record(state,'EURUSD',result) is None
    assert state['last']['EURUSD']['confirmed'] is None
    assert 'last known' in B.command(state,'/pairs') and '24 Dec 2026 22:00 UTC' in B.command(state,'/check EURUSD')
    state['last']['EURUSD']['confirmed']='DOWN'
    assert B.record(state,'EURUSD',result) is None
    assert state['last']['EURUSD']['confirmed']=='DOWN'
    assert B.record(state,'EURUSD',('UP','fresh',{'fresh':True})) is not None


def test_dispatch_starts_worker_without_revealing_token():
    calls=[]
    class Response(io.BytesIO):
        status=204
    def opener(request,timeout):
        calls.append(request)
        return Response(json.dumps({'workflow_runs':[]}).encode()) if request.get_method()=='GET' else Response()
    assert refresh.dispatch('private-token',opener=opener)
    assert len(calls)==2 and calls[1].get_method()=='POST'
    assert json.loads(calls[1].data)=={'ref':'main'}


def test_active_alignment_job_is_reused():
    calls=[]
    def opener(request,timeout):
        calls.append(request)
        return io.BytesIO(json.dumps({'workflow_runs':[{'status':'in_progress'}]}).encode())
    assert refresh.dispatch('private-token',opener=opener)
    assert len(calls)==1


def test_restore_full_menu_stays_inside_telegram_message_limit():
    from slk.restore_owner_pairs import merge_alignment
    from webapp import alignment_routes as R
    state=merge_alignment(B.initial())
    for p in state['pairs']:
        B.record(state,p,('MIXED','details',{'fresh':False,'data_as_of':'24 Dec 2026 22:00 UTC','market_closed':False}))
    for module in (B,R):
        text=module.command(state,'/pairs')
        assert len(text)<4096
        assert 'last known' in text


def test_private_scan_commits_request_before_starting_worker(monkeypatch):
    from contextlib import contextmanager
    from webapp import alignment_routes as R
    events=[]
    state={**B.initial(),'pairs':{'EURUSD':None},'refresh':False}
    users={'7':state};meta={'update':1}
    @contextmanager
    def locked(uid):
        yield users,meta
        events.append('committed')
    monkeypatch.setattr(R,'authenticate',lambda *a:None)
    monkeypatch.setattr(R,'locked',locked)
    monkeypatch.setattr(refresh,'queue_refresh',lambda:events.append('dispatch'))
    result=R.webhook({'update_id':2,'message':{'chat':{'id':7,'type':'private'},'from':{'id':7},'text':'/scan'}},'test')
    assert events==['committed','dispatch']
    assert state['refresh'] is True and result['text']=='Refresh queued.'
