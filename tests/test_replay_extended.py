from types import SimpleNamespace
import pytest
from webapp import journal_replay as J, replay_minutes as M, replay_monthly as N

def epoch(s):return J.epoch(s)
def minute_rows(a,b):return [[t,10.,12.,8.,11.] for t in range(a,b,60)]

@pytest.mark.parametrize('tf',['M1','M2','M3','M5','M10','M15','M30','M45'])
def test_minute_views_use_only_completed_source_and_keep_clock(monkeypatch,tf):
    clock=epoch('2026-10-20T14:17:00Z');now=clock+86400
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','test')
    monkeypatch.setattr(J.time,'time',lambda:now)
    def load(db,pair,lo,hi,now):
        rows=minute_rows(lo,hi)
        for r in rows:
            if r[0]+60>clock:r[2]=1e8;r[4]=1e8
        return {'rows':rows,'provider':'deriv'}
    monkeypatch.setattr(M,'load',load)
    src=dict(mode='price',pair='DVR25',anchor=clock)
    view=J.replay_view(None,42,src,timeframe=tf)
    assert view['clock']==clock and view['available']
    assert view['bars'] and all(b['end']<=clock and b['high']<1e8 for b in view['bars'])
    if view['forming_bar']:assert view['forming_bar']['as_of']<=clock and view['forming_bar']['high']<1e8
    assert J._read_token(view['cursor'],42)['timeframe']==tf

@pytest.mark.parametrize('tf',['H6','H8','H12'])
def test_extra_hourly_buckets(tf):
    a=epoch('2026-10-20T00:00:00Z');rows=[[t,10,12,8,11] for t in range(a,a+86400,3600)]
    bars=J.aggregate_replay(rows,tf,'DVR25',a+86400)
    assert len(bars)==24//int(tf[1:])
    assert not J.aggregate_replay(rows[1:],tf,'DVR25',a+int(tf[1:])*3600)

def test_months_calendar_leap_gap_and_future():
    a=epoch('2024-02-01T00:00:00Z');end=epoch('2024-04-01T00:00:00Z')
    days=[dict(time=t,end=t+86400,open=10,high=12,low=8,close=11) for t in range(a,end,86400)]
    bars=N.aggregate(days,'DVR25',end)
    assert len(bars)==2 and bars[0]['end']==epoch('2024-03-01T00:00:00Z')
    assert len(N.aggregate(days[1:],'DVR25',end))==1
    assert N.aggregate(days,'DVR25',a+14*86400)==[]

def test_monthly_same_clock_forming_no_future(monkeypatch):
    clock=epoch('2026-10-20T14:00:00Z');now=epoch('2026-11-30T00:00:00Z')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','test')
    monkeypatch.setattr(J.time,'time',lambda:now)
    start=epoch('2026-08-01T00:00:00Z');midnight=clock//86400*86400
    days=[dict(time=t,end=t+86400,open=10,high=12 if t+86400<=clock else 1e8,low=8,close=11) for t in range(start,now,86400)]
    monkeypatch.setattr(N.replay_native,'history',lambda *a,**kw:dict(available=True,bars=days,provider='deriv',before=start))
    monkeypatch.setattr(J,'replay_view',lambda *a,**kw:dict(available=True,provider='deriv',forming_bar=dict(time=midnight,end=midnight+86400,as_of=clock,open=10,high=13,low=7,close=12)))
    view=N.view(None,42,dict(mode='price',pair='DVR25',anchor=clock))
    assert view['clock']==clock
    assert len(view['bars'])==2 and all(b['end']<=clock for b in view['bars'])
    assert view['forming_bar']['high']==13 and view['forming_bar']['close']==12
    assert view['forming_bar']['as_of']==clock

def test_native_monthly_closed_boundary(monkeypatch):
    from webapp import replay_native
    start=epoch('2026-10-01T00:00:00Z')
    a,b=N.bounds(start,'EURUSD')
    # Native monthly opens follow broker calendar, not a fixed30day duration.
    bars=replay_native._validate([[a,10,12,8,11]],'MN','EURUSD',a,b)
    assert bars[0]['time']==a and bars[0]['end']==b
    assert replay_native._validate([[a,10,12,8,11]],'MN','EURUSD',a,b-1)==[]

def test_minute_step_loads_next_session_after_weekend(monkeypatch):
    clock=epoch('2026-11-27T22:00:00Z');opened=epoch('2026-11-29T22:00:00Z');now=opened+6*3600
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','test');monkeypatch.setattr(J.time,'time',lambda:now)
    calls=[]
    def load(db,pair,lo,hi,now,refresh=False):
        calls.append((lo,hi,refresh))
        rows=minute_rows(clock-3600,clock) if len(calls)==1 else minute_rows(opened,opened+3600)
        return {'rows':rows,'provider':'ctrader'}
    monkeypatch.setattr(M,'load',load)
    src=dict(mode='price',pair='EURJPY',anchor=clock)
    result=J.replay_view(None,42,src,dict(revealed=clock,timeframe='M3'),1)
    assert result['clock']==opened+180 and len(calls)==2
    assert calls[1][0]<=opened<calls[1][1]
    assert all(b['end']<=result['clock'] for b in result['bars'])

def test_minute_step_refreshes_short_cached_page(monkeypatch):
    clock=epoch('2026-11-24T14:00:00Z');now=clock+86400
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','test');monkeypatch.setattr(J.time,'time',lambda:now)
    calls=[]
    def load(db,pair,lo,hi,now,refresh=False):
        calls.append(refresh)
        return {'rows':minute_rows(clock-3600,clock+(180 if refresh else 0)),'provider':'ctrader'}
    monkeypatch.setattr(M,'load',load)
    result=J.replay_view(None,42,dict(mode='price',pair='EURJPY',anchor=clock),dict(revealed=clock,timeframe='M3'),1)
    assert calls==[False,True] and result['clock']==clock+180

def test_missing_next_batch_keeps_replay_clock(monkeypatch):
    clock=epoch('2026-11-24T14:00:00Z')
    monkeypatch.setattr(J.time,'time',lambda:clock+86400)
    monkeypatch.setattr(M,'load',lambda *a,**kw:{'rows':minute_rows(clock-3600,clock),'provider':'ctrader'})
    result=J.replay_view(None,42,dict(mode='price',pair='EURJPY',anchor=clock),dict(revealed=clock,timeframe='M3'),1)
    assert not result['available'] and result['clock']==clock

def test_dec31_holiday_seeks_real_next_session(monkeypatch):
    clock=epoch('2025-12-31T22:00:00Z');next_session=epoch('2026-01-02T00:00:00Z');now=next_session+86400
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','test');monkeypatch.setattr(J.time,'time',lambda:now)
    calls=[]
    def load(db,pair,lo,hi,now,refresh=False):
        calls.append((lo,hi,refresh))
        rows=minute_rows(next_session,next_session+3600) if lo<=next_session<hi else minute_rows(clock-3600,clock)
        return {'rows':rows,'provider':'ctrader'}
    monkeypatch.setattr(M,'load',load)
    monkeypatch.setattr(J.replay_cache,'available',lambda *a,**kw:{'rows':[[next_session,99,999,1,100]],'provider':'ctrader'})
    result=J.replay_view(None,42,dict(mode='price',pair='EURJPY',anchor=clock),dict(revealed=clock,timeframe='M3'),1)
    assert result['available'] and result['clock']==next_session+180
    assert result['bars'][-1]['high']==12,'Hourly search prices must never become minute OHLC'
    assert len(calls)==3 and result['gaps']
