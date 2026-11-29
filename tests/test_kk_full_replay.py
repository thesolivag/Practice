from slk.kk_full_replay import inspect_bar,outcome
from slk import entry,live
import pandas as pd

def plan():return dict(side='BUY',entry=100,stop=90,observed_at=0)
def test_no_predecision_fill():
 p=plan();p['observed_at']=3600
 assert outcome([[-3600,105,130,80,100],[0,105,130,80,100]],p,120,lambda t:[])['status']=='UNFILLED_END'
def test_limit_expires():
 assert outcome([[0,110,111,105,110],[3600,110,111,105,110],[7200,105,110,99,100]],plan(),120,lambda t:[])['status']=='UNFILLED'
def test_missing_minute_not_loss():
 assert outcome([[0,105,110,89,100]],plan(),120,lambda t:[])['status']=='UNKNOWN'
def test_same_minute_both_unknown():
 minutes=[[i*60,105,110,101,105] for i in range(60)]
 minutes[1]=[60,105,121,89,100]
 assert outcome([[0,105,121,89,100]],plan(),120,lambda t:minutes)['status']=='UNKNOWN'
def test_later_tp():
 r=outcome([[0,105,110,99,105],[3600,105,121,100,120]],plan(),120,lambda t:[])
 assert r['status']=='WIN' and r['r']==2

def test_sell_mirror():
 p=dict(side='SELL',entry=100,stop=110,observed_at=0)
 r=outcome([[0,95,101,94,98],[3600,95,100,79,80]],p,80,lambda t:[])
 assert r['status']=='WIN' and r['r']==2

def test_closed_h4_excludes_forming_candle():
 idx=pd.date_range('2026-01-05T22:00Z',periods=8,freq='h')
 df=pd.DataFrame(dict(open=range(8),high=range(1,9),low=range(8),close=range(8)),index=idx)
 now=pd.Timestamp('2026-01-06T03:00Z')
 a=entry.resample(live.drop_forming(df,'H4',now),'H4')
 b=entry.resample(live.drop_forming(df.iloc[:5],'H4',now),'H4')
 pd.testing.assert_frame_equal(a,b)
 assert len(a)==1 and a.iloc[0]['end']==pd.Timestamp('2026-01-06T02:00Z')

def test_all_entry_timeframes_closed_only():
 from slk import candles
 idx=pd.date_range('2026-01-05T22:00Z',periods=24,freq='h')
 df=pd.DataFrame(dict(open=range(24),high=range(1,25),low=range(24),close=range(24)),index=idx)
 for pair in ('EURUSD','BTCUSD'):
  with candles.market(pair):
   for tf in ('H1','H2','H4'):
    for hour in range(5,20):
     now=idx[hour]
     result=entry.resample(live.drop_forming(df,tf,now),tf)
     assert (pd.to_datetime(result['end'],utc=True)<=now).all()

def test_causal_story_remains_open_until_observed_invalidation():
 import numpy as np
 from types import SimpleNamespace
 now=np.datetime64('2026-03-02T12:00','ns')
 conf=now-np.timedelta64(2,'h')
 origin=dict(end=np.array([conf]),close=np.array([100.]))
 h=dict(start=np.array([conf]),end=np.array([now]),low=np.array([95.]),high=np.array([105.]))
 px=SimpleNamespace(bars=lambda tf:origin,h1=h)
 story=dict(story='D',level=110.,target=90.)
 cfg=dict(max_story_bars=None,causal_open_horizon=True)
 assert entry._story_end(px,story,True,conf,dict(max_hold=20),cfg)>now
 h['low'][0]=89.
 assert entry._story_end(px,story,True,conf,dict(max_hold=20),cfg)==conf
 h['low'][0]=95.
 story['end_time']='2026-03-02T11:00:00'
 assert entry._story_end(px,story,True,conf,dict(max_hold=20),cfg)==np.datetime64(story['end_time'])

def test_new_candidate_is_pending_before_future_fill(monkeypatch):
 import numpy as np
 from types import SimpleNamespace
 now=np.datetime64('2026-03-02T12:00','ns')
 conf=now-np.timedelta64(2,'h')
 h=dict(start=np.array([conf]),end=np.array([now]),low=np.array([95.]),high=np.array([105.]))
 cfg=dict(avoid_pairs=[],story_cfg=dict(max_hold=20),max_story_bars=None,causal_open_horizon=True,
          entry_models=['continuation'],alignment='off',entry_tfs={'D':['H1']},spread_pips=0)
 px=SimpleNamespace(pair='EURUSD',cfg=cfg,P=.0001,h1=h,bars=lambda tf:dict(end=np.array([conf]),close=np.array([100.])))
 c=dict(active=now,expires=now+np.timedelta64(2,'h'),entry=99.,model='continuation',tf='H1')
 monkeypatch.setattr(entry,'_candidates',lambda *args:([c],{}))
 story=dict(story='D',side='BUY',tap_time=str(conf),confirm_time=str(conf),breakout_time=str(conf),target=120.,level=90.)
 row=entry.find_entry(px,story)
 assert row['status']=='PENDING'
 assert 'fill_time' not in row
