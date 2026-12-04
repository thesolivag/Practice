import pytest
import pandas as pd
from slk.ai_review import validate,parse,closed_bars

def packet():return {'bars':{'H1':[{'low':90,'high':120}]}}
def decision():return dict(action='BUY',bias='BUY',entry=100,stop=95,target=110,evidence=['H4 close'],reasoning='Test',invalidation='Close below 95',watch=True)
def test_valid_proposal():assert validate(decision(),packet())['action']=='BUY'
def test_wrong_side_rejected():
 d=decision();d['bias']='SELL'
 with pytest.raises(ValueError,match='direction'):validate(d,packet())
def test_wrong_stop_rejected():
 d=decision();d['stop']=101
 with pytest.raises(ValueError,match='order'):validate(d,packet())
def test_invented_price_rejected():
 d=decision();d['target']=9999
 with pytest.raises(ValueError,match='context'):validate(d,packet())
def test_nonfinite_rejected():
 d=decision();d['stop']=float('nan')
 with pytest.raises(ValueError):validate(d,packet())
def test_no_evidence_rejected():
 d=decision();d['evidence']=[]
 with pytest.raises(ValueError):validate(d,packet())
def test_fenced_json():assert parse('```json\n{"action":"WAIT"}\n```')['action']=='WAIT'
def test_closed_timeframes():
 from slk import candles
 h=pd.DataFrame(dict(open=range(48),high=range(1,49),low=range(48),close=range(48)),index=pd.date_range('2026-12-01T22:00Z',periods=48,freq='h'))
 now=pd.Timestamp('2026-12-03T03:00Z')
 with candles.market('GBPUSD'):
  for tf in ('D','H4','H2','H1'):
   b=closed_bars(h,tf,now)
   assert all((pd.Timestamp(t)+pd.Timedelta(hours=1) if tf=='H1' else candles.nominal_end(pd.Timestamp(t),tf))<=now for t in b['start'])
   short=closed_bars(h[h.index+pd.Timedelta(hours=1)<=now],tf,now)
   pd.testing.assert_frame_equal(b,short)

def test_empty_model_content_is_handled():
 with pytest.raises(ValueError,match='empty_model_content'):parse(None)

def test_outbox_retries_text_without_resending_photo(monkeypatch):
 from slk import ai_review as a,db
 record={'packet':{'pair':'GBPUSD','as_of':'2026-12-04T08:00Z'},'primary':{'model':'test','decision':decision()},'telegram_receipts':{'photo':11}}
 sent=[]
 monkeypatch.setattr(a,'save_receipt',lambda *args:None)
 monkeypatch.setattr(db,'execute',lambda *args:None)
 monkeypatch.setattr(a,'tg',lambda *args,**kw:pytest.fail('photo must not resend'))
 monkeypatch.setattr(a,'notify',lambda text:sent.append(text) or {'message_id':12,'chat':{'id':a.OWNER}})
 assert a.deliver('abc',record)
 assert record['telegram_receipts']=={'photo':11,'text':12}
 assert a.deliver('abc',record)
 assert len(sent)==1

def test_budget_does_not_reset_regular_calls(monkeypatch):
 from slk import ai_review as a
 state={'calls:2026-12-04':24}
 monkeypatch.setattr(a,'get',lambda k,d=None:state.get(k,d))
 monkeypatch.setattr(a,'put',lambda k,v:state.__setitem__(k,v))
 monkeypatch.setattr(a,'VERIFY',True)
 now=pd.Timestamp('2026-12-04T08:00Z')
 a.reserve(now);a.reserve(now)
 with pytest.raises(ValueError):a.reserve(now)
 assert state['calls:2026-12-04']==24
 monkeypatch.setattr(a,'VERIFY',False)
 with pytest.raises(ValueError):a.reserve(now)
