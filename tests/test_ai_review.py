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
