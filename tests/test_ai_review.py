import pytest
import pandas as pd
from slk.ai_review import validate,parse,closed_bars

@pytest.fixture(autouse=True)
def _no_ambient_command(monkeypatch):
 monkeypatch.delenv('AI_REVIEW_COMMAND',raising=False)

def packet():return {'as_of':'2026-12-04T08:00Z','bars':{'H1':[
 {'start':'2026-12-04T06:00Z','end':'2026-12-04T07:00Z','open':100,'close':102,'low':95,'high':108},
 {'start':'2026-12-04T07:00Z','end':'2026-12-04T08:00Z','open':102,'close':110,'low':90,'high':120}]}}
def decision():return dict(action='BUY',bias='BUY',entry=100,stop=95,target=110,evidence=['H4 close'],reasoning='Test',invalidation='Close below 95',watch=True,assessment='SETUP_CANDIDATE',claims=[{'kind':'sweep_low_reclaim','tf':'H1','candle_start':'2026-12-04T07:00Z','reference_start':'2026-12-04T06:00Z'}])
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
 d=decision();d['claims']=None
 with pytest.raises(ValueError):validate(d,packet())
def test_fenced_json():assert parse('```json\n{"action":"WAIT"}\n```')['action']=='WAIT'
def test_closed_timeframes():
 from slk import candles
 h=pd.DataFrame(dict(open=range(48),high=range(1,49),low=range(48),close=range(48)),index=pd.date_range('2026-12-01T22:00Z',periods=48,freq='h'))
 now=pd.Timestamp('2026-12-03T03:00Z')
 with candles.market('GBPUSD'):
  for tf in ('D','H4','H2','H1'):
   b=closed_bars(h,tf,now)
   assert all((pd.Timestamp(t)+pd.Timedelta(hours=1) if tf=='H1' else pd.Timestamp(t)+pd.Timedelta(hours=int(tf[1:])) if tf in ('H2','H4') else candles.nominal_end(pd.Timestamp(t),tf))<=now for t in b['start'])
   short=closed_bars(h[h.index+pd.Timedelta(hours=1)<=now],tf,now)
   pd.testing.assert_frame_equal(b,short)

def test_empty_model_content_is_handled():
 with pytest.raises(ValueError,match='empty_model_content'):parse(None)

def test_outbox_retries_text_without_resending_photo(monkeypatch):
 from slk import ai_review as a,db
 record={'packet':{**packet(),'pair':'GBPUSD'},'primary':{'model':'test','decision':decision()},'telegram_receipts':{'photo':11}}
 sent=[]
 monkeypatch.setattr(a,'save_receipt',lambda *args:None)
 monkeypatch.setattr(db,'execute',lambda *args:None)
 monkeypatch.setattr(a,'tg',lambda *args,**kw:pytest.fail('photo must not resend'))
 monkeypatch.setattr(a,'notify',lambda text:sent.append(text) or {'message_id':12,'chat':{'id':a.OWNER}})
 assert a.deliver('abc',record)
 assert record['telegram_receipts']=={'photo':11,'text':12}
 assert a.deliver('abc',record)
 assert len(sent)==1

def test_no_daily_cap_by_default_and_optional_ceiling(monkeypatch):
 from slk import ai_review as a
 state={'calls:2026-12-04':500}
 monkeypatch.setattr(a,'get',lambda k,d=None:state.get(k,d))
 monkeypatch.setattr(a,'put',lambda k,v:state.__setitem__(k,v))
 monkeypatch.delenv('AI_REVIEW_DAILY_CAP',raising=False)
 now=pd.Timestamp('2026-12-04T08:00Z')
 a.reserve(now);assert state['calls:2026-12-04']==501
 monkeypatch.setenv('AI_REVIEW_DAILY_CAP','501')
 with pytest.raises(ValueError):a.reserve(now)

def test_reported_false_reclaim_is_rejected():
 p=packet();p['bars']['H1'][0]['low']=1.29927
 p['bars']['H1'][1].update(low=1.29566,close=1.29651)
 d=decision()
 with pytest.raises(ValueError,match='contradicts'):validate(d,p)



def test_future_reference_rejected():
 d=decision();d['claims'][0]['reference_start']='2026-12-04T07:00Z'
 with pytest.raises(ValueError,match='prior'):validate(d,packet())

def test_break_cannot_use_wick_threshold():
 d=decision();d['claims'][0].update(kind='close_above',reference_field='high')
 with pytest.raises(ValueError,match='body_reference'):validate(d,packet())

def test_false_free_text_is_not_published_as_evidence():
 d=decision();d['reasoning']='The candle closed above 99999';d['evidence']=['made up']
 v=validate(d,packet())
 assert '99999' not in v['reasoning'] and 'made up' not in str(v['evidence'])

def test_telegram_read_retries_connection_failure(monkeypatch):
 from slk import ai_review as a
 import requests,time
 from types import SimpleNamespace
 monkeypatch.setenv('AI_REVIEW_TELEGRAM_BOT_TOKEN','test-only')
 calls=[]
 def post(*args,**kwargs):
  calls.append(1)
  if len(calls)<3:raise requests.ConnectionError('sensitive URL must not escape')
  return SimpleNamespace(ok=True,status_code=200,json=lambda:{'ok':True,'result':{'id':1}})
 monkeypatch.setattr(a.requests,'post',post);monkeypatch.setattr(time,'sleep',lambda _:None)
 assert a.tg('getChat',{'chat_id':1})=={'id':1}
 assert len(calls)==3

def test_telegram_send_not_retried_on_uncertain_failure(monkeypatch):
 from slk import ai_review as a, recovery
 import requests
 # This is a unit test of Telegram retry behavior; do not consult the live
 # database recovery gate from the integration environment running this suite.
 monkeypatch.setattr(recovery,'active',lambda:False)
 monkeypatch.setenv('AI_REVIEW_TELEGRAM_BOT_TOKEN','test-only')
 calls=[]
 def post(*args,**kwargs):
  calls.append(1);raise requests.ConnectionError('sensitive URL must not escape')
 monkeypatch.setattr(a.requests,'post',post)
 with pytest.raises(RuntimeError,match='after 1 attempt') as exc:a.tg('sendMessage',{})
 assert 'sensitive' not in str(exc.value) and len(calls)==1

def test_telegram_read_does_not_retry_forbidden(monkeypatch):
 from slk import ai_review as a
 from types import SimpleNamespace
 monkeypatch.setenv('AI_REVIEW_TELEGRAM_BOT_TOKEN','test-only')
 calls=[]
 def post(*args,**kwargs):
  calls.append(1);return SimpleNamespace(ok=False,status_code=403,json=lambda:{'ok':False})
 monkeypatch.setattr(a.requests,'post',post)
 with pytest.raises(RuntimeError,match='403'):a.tg('getChat',{})
 assert len(calls)==1

def test_analyze_command_normalizes_pair_and_restricts_owner(monkeypatch):
 from slk import ai_review as a
 state={'telegram_offset':0};notes=[];now=pd.Timestamp('2026-12-07T12:00Z')
 monkeypatch.setattr(a,'get',lambda k,d=None:state.get(k,d))
 monkeypatch.setattr(a,'put',lambda k,v:state.__setitem__(k,v))
 monkeypatch.setattr(a,'tg',lambda *args,**kwargs:{'url':''} if args[0]=='getWebhookInfo' else
  [{'update_id':1,'message':{'text':'/analyze EUR/USD','from':{'id':a.OWNER},'chat':{'id':a.OWNER},'date':int(now.timestamp())}}])
 monkeypatch.setattr(a,'notify',lambda x:notes.append(x))
 assert a.commands(now)==(False,['EURUSD'])
 assert any('Analysing EURUSD' in n for n in notes)

def test_analyze_command_ignores_non_owner(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-07T12:00Z')
 monkeypatch.setattr(a,'get',lambda k,d=None:d)
 monkeypatch.setattr(a,'put',lambda *args:None)
 monkeypatch.setattr(a,'tg',lambda *args,**kwargs:{'url':''} if args[0]=='getWebhookInfo' else
  [{'update_id':1,'message':{'text':'/analyze EURUSD','from':{'id':123},'chat':{'id':123},'date':int(now.timestamp())}}])
 monkeypatch.setattr(a,'notify',lambda x:pytest.fail('not owner'))
 assert a.commands(now)==(False,[])

def test_analyze_command_rejects_malformed(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-07T12:00Z');notes=[]
 monkeypatch.setattr(a,'get',lambda k,d=None:d);monkeypatch.setattr(a,'put',lambda *args:None)
 monkeypatch.setattr(a,'tg',lambda *args,**kwargs:{'url':''} if args[0]=='getWebhookInfo' else
  [{'update_id':1,'message':{'text':'/analyze EUR$USD','from':{'id':a.OWNER},'chat':{'id':a.OWNER},'date':int(now.timestamp())}}])
 monkeypatch.setattr(a,'notify',lambda x:notes.append(x))
 assert a.commands(now)==(False,[]) and any('Usage' in x for x in notes)

def test_instant_command_from_workflow_dispatch_works_with_webhook_set(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-07T12:00Z')
 monkeypatch.setenv('AI_REVIEW_COMMAND','/analyze eur/usd')
 monkeypatch.setattr(a,'get',lambda k,d=None:d);monkeypatch.setattr(a,'put',lambda *args:None)
 monkeypatch.setattr(a,'tg',lambda *args,**kwargs:{'url':'https://example.com/hook'})
 monkeypatch.setattr(a,'notify',lambda x:pytest.fail('web service already replied'))
 assert a.commands(now)==(False,['EURUSD'])

def test_bot_suffix_and_resume_force(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-07T12:00Z');state={}
 monkeypatch.setattr(a,'get',lambda k,d=None:state.get(k,d));monkeypatch.setattr(a,'put',lambda k,v:state.__setitem__(k,v))
 monkeypatch.setattr(a,'notify',lambda x:None)
 assert a.handle('/analyze@Solivag_bot XAU/USD',now)==(False,'XAUUSD')
 assert a.handle('/ai_resume',now)==(True,None) and state['paused'] is False

def test_reviewer_has_no_order_capability():
 import pathlib,re
 src=pathlib.Path(__file__).resolve().parents[1].joinpath('slk','ai_review.py').read_text()
 assert not re.search(r'place_market_order|place_limit_order|amend_position|close_position|cancel_order|CTraderClient|get_positions|get_orders',src)

def test_manual_analyze_run_fetches_ctrader_and_delivers(monkeypatch):
 from slk import ai_review as a, store, db
 state={'introduced':True};notes=[];fetched=[];delivered=[];asked=[]
 monkeypatch.setenv('AI_REVIEW_COMMAND','/analyze EURUSD');monkeypatch.delenv('AI_REVIEW_DAILY_CAP',raising=False)
 monkeypatch.setattr(a,'init_db',lambda:None)
 monkeypatch.setattr(a,'get',lambda k,d=None:state.get(k,d));monkeypatch.setattr(a,'put',lambda k,v:state.__setitem__(k,v))
 def tg(method,payload=None,files=None):
  return {'getMe':{'username':'solivag_bot'},'getChat':{'id':a.OWNER,'type':'private'},'getWebhookInfo':{'url':''},'getUpdates':[]}[method]
 monkeypatch.setattr(a,'tg',tg);monkeypatch.setattr(a,'notify',lambda x:notes.append(x))
 monkeypatch.setattr(a,'recover_notifications',lambda:None)
 monkeypatch.setattr(a,'model_catalog',lambda:{a.VISION[0],a.SECONDARY[0]})
 monkeypatch.setattr(store,'fx_closed',lambda t:True)   # weekend: an explicit request must still run
 monkeypatch.setattr(store,'update',lambda pair,**kw:fetched.append((pair,kw)))
 monkeypatch.setattr(a,'packet',lambda pair,now,relaxed=False:{'pair':pair,'as_of':str(now),'closed_h1_end':'2026-12-07T08:00Z','bars':{}})
 monkeypatch.setattr(a,'chart',lambda p:b'png')
 dec={'action':'WAIT','bias':'UNCLEAR','watch':False,'engine_agreement':'UNCLEAR'}
 monkeypatch.setattr(a,'ask',lambda model,p,png,vision,now:asked.append(model) or {'model':model,'decision':dec})
 monkeypatch.setattr(a,'deliver',lambda fp,rec:delivered.append(rec['packet']['pair']) or True)
 monkeypatch.setattr(db,'query',lambda *x,**k:[]);monkeypatch.setattr(db,'execute',lambda *x,**k:1)
 monkeypatch.chdir(__import__('tempfile').mkdtemp())
 a.run()
 assert fetched==[('EURUSD',{'now':fetched[0][1]['now'],'days':60,'source':'ctrader'})]
 assert delivered==['EURUSD'] and asked and not notes

def test_lenient_keeps_ai_call_and_drops_unverifiable_claims():
 d=decision();d['reasoning']='Daily tapped and rejected the level; waiting for the H1 break.'
 d['claims']=d['claims']+[{'kind':'sweep_low_reclaim','tf':'H1','candle_start':'2026-12-04T05:00:00Z','reference_start':'2026-12-04T04:00:00Z'}]  # not in packet
 with pytest.raises(ValueError):validate(d,packet())
 v=validate(d,packet(),lenient=True)
 assert v['action']=='BUY' and v['dropped_claims']==1 and len(v['claims'])==1
 assert 'tapped and rejected' in v['ai_reasoning']
 assert validate(v,packet(),lenient=True)['dropped_claims']==1   # idempotent when delivered

def test_lenient_still_enforces_price_sanity():
 d=decision();d['stop']=105   # stop above entry for a BUY
 with pytest.raises(ValueError,match='invalid_price_order'):validate(d,packet(),lenient=True)
 d=decision();d['claims']=[]
 assert validate(d,packet(),lenient=True)['evidence']==['No verified candle event supplied.']   # trade kept, flagged unverified

def test_teaching_sources_include_notes_and_worked_examples():
 from slk import ai_review as a
 src=a.sources();names=[x['source'] for x in src]
 assert sum('notes_' in n for n in names)==4 and any('cadjpy' in n for n in names) and any('eurgbp' in n for n in names)
 assert all(len(x['excerpt'])>1000 for x in src)

def _h(rows,start='2026-12-07T10:00Z'):
 idx=pd.date_range(start,periods=len(rows),freq='h',tz='UTC')
 return pd.DataFrame([{'open':o,'high':h,'low':l,'close':c} for o,h,l,c in rows],index=idx)
NOW=pd.Timestamp('2026-12-08T12:00Z');CR=pd.Timestamp('2026-12-07T09:30Z')

def test_outcome_buy_win_after_entry_touch():
 from slk.ai_review import evaluate
 h=_h([(101,102,100.5,101),(101,101.5,99.8,100.5),(100.5,111,100.4,110)])   # touches 100, then reaches 110
 assert evaluate('BUY',100,95,110,CR,h,NOW)==('WIN',2.0)

def test_outcome_stop_first_when_same_candle_hits_both():
 from slk.ai_review import evaluate
 h=_h([(101,101.5,99.9,100.5),(100.5,111,94,100)])
 assert evaluate('BUY',100,95,110,CR,h,NOW)==('LOSS',-1.0)

def test_outcome_sell_and_untriggered_expiry():
 from slk.ai_review import evaluate
 h=_h([(99,99.5,98.5,99),(99,100.5,98.9,100),(100,100.1,89,90)])
 assert evaluate('SELL',100,105,90,CR,h,NOW)==('WIN',2.0)
 far=_h([(120,121,119,120)]*3)
 assert evaluate('BUY',100,95,110,CR,far,pd.Timestamp('2026-12-20T00:00Z'))==('NOT_TRIGGERED',None)
 assert evaluate('BUY',100,95,110,CR,far,pd.Timestamp('2026-12-07T14:00Z'))==('OPEN',None)

def test_trade_proposal_is_tracked_on_delivery(monkeypatch):
 from slk import ai_review as a,db
 tracked=[];record={'packet':{**packet(),'pair':'GBPUSD'},'primary':{'model':'m','decision':decision()},'telegram_receipts':{'photo':1}}
 monkeypatch.setattr(a,'save_receipt',lambda *x:None);monkeypatch.setattr(db,'execute',lambda *x:None)
 monkeypatch.setattr(a,'notify',lambda t:{'message_id':2,'chat':{'id':a.OWNER}})
 monkeypatch.setattr(a,'track',lambda *x:tracked.append(x))
 assert a.deliver('abc',record) and tracked and tracked[0][1:3]==('GBPUSD',tracked[0][2]) and tracked[0][2]['action']=='BUY'

def _bias(story,status,**k):return {'story':story,'status':status,'no_trade':0,'end_reason':None,**k}

def test_focus_follows_the_bias_chain(monkeypatch):
 from slk import ai_review as a,db
 ents=[]
 monkeypatch.setattr(db,'get_entries',lambda pair:ents)
 monkeypatch.setattr(db,'get_bias',lambda pair:[])
 assert a.focus('GBPUSD')==('IDLE','D')                                           # nothing set up: look once per daily close
 monkeypatch.setattr(db,'get_bias',lambda pair:[_bias('D','TAPPED'),_bias('W','CONFIRMED',no_trade=1)])
 assert a.focus('GBPUSD')==('TAPPED','H4')                                        # daily tapped: wait for the H4 close
 monkeypatch.setattr(db,'get_bias',lambda pair:[_bias('D','CONFIRMED')])
 assert a.focus('GBPUSD')==('CONFIRMED','H4')                                     # aligned, no entry yet: H4 close
 ents.append({'story':'D','status':'PENDING','tf':'H2'});assert a.focus('GBPUSD')==('CONFIRMED','H2')
 ents.append({'story':'D','status':'PENDING','tf':'H1'});assert a.focus('GBPUSD')==('CONFIRMED','H1')
 ents[:]=[{'story':'D','status':'EXPIRED','tf':'H1'}];assert a.focus('GBPUSD')==('CONFIRMED','H4')   # finished entries ignored
 monkeypatch.setattr(db,'get_bias',lambda pair:[_bias('W','TAPPED'),_bias('D','TAPPED')])
 assert a.focus('GBPUSD')==('TAPPED','H4')                                        # lowest confirming TF wins
 monkeypatch.setattr(db,'get_bias',lambda pair:[_bias('D','TAPPED',end_reason='target')])
 assert a.focus('GBPUSD')==('IDLE','D')                                           # ended stories do not count

def test_review_only_when_the_focus_candle_has_closed(monkeypatch):
 from slk import ai_review as a,store,candles
 import contextlib
 monkeypatch.setattr(a,'focus',lambda pair:('TAPPED','H4'))
 monkeypatch.setattr(store,'load',lambda pair:type('S',(),{'frame':lambda self:None})())
 monkeypatch.setattr(candles,'market',lambda pair:contextlib.nullcontext())
 bars=lambda end:pd.DataFrame([{'start':'x','end':end}])
 monkeypatch.setattr(a,'closed_bars',lambda h,tf,now:bars('2026-12-07T12:00Z'))
 now=pd.Timestamp('2026-12-07T13:05Z')
 assert a.review_due('GBPUSD',now,{})[0] is True                                  # never reviewed
 assert a.review_due('GBPUSD',now,{'closed':'2026-12-07T12:00Z'})[0] is False     # same H4 close: stay quiet at 13:00
 monkeypatch.setattr(a,'closed_bars',lambda h,tf,now:bars('2026-12-07T16:00Z'))
 assert a.review_due('GBPUSD',now,{'closed':'2026-12-07T12:00Z'})[:3]==(True,'TAPPED','H4')   # next H4 close: review

def test_plan_orders_by_chain_stage_caps_and_skips_idle_noncore(monkeypatch):
 from slk import ai_review as a
 monkeypatch.setattr(a,'get',lambda k,d=None:d)
 info={'EURUSD':('IDLE','D'),'GBPUSD':('IDLE','D'),'AUDUSD':('TAPPED','H4'),'NZDJPY':('CONFIRMED','H1'),'EURJPY':('TAPPED','D'),'CADJPY':('CONFIRMED','H4')}
 monkeypatch.setattr(a,'review_due',lambda pair,now,last:(True,)+info.get(pair,('IDLE','D'))+('m',))
 monkeypatch.setenv('AI_REVIEW_MAX_PER_RUN','4')
 plan=a.plan_reviews(pd.Timestamp('2026-12-07T12:00Z'),False)
 assert [x[0] for x in plan]==['NZDJPY','CADJPY','AUDUSD','EURJPY']      # confirmed first, then tapped (list order within a stage); capped at 4
 monkeypatch.setenv('AI_REVIEW_MAX_PER_RUN','20')
 names=[x[0] for x in a.plan_reviews(pd.Timestamp('2026-12-07T12:00Z'),False)]
 assert 'GBPUSD' in names and 'XAUUSD' in names and 'EURUSD' not in names  # core idle pairs still get the daily scan

def test_non_core_wait_is_saved_but_not_sent(monkeypatch):
 from slk import ai_review as a,db
 d=decision();d.update(action='WAIT',bias='UNCLEAR',entry=None,stop=None,target=None,invalidation='',assessment='WAIT_CONFIRMATION')
 record={'packet':{**packet(),'pair':'EURCAD'},'primary':{'model':'m','decision':d}}
 monkeypatch.setattr(a,'save_receipt',lambda *x:None);monkeypatch.setattr(db,'execute',lambda *x:None)
 monkeypatch.setattr(a,'tg',lambda *x,**k:pytest.fail('must stay silent'));monkeypatch.setattr(a,'notify',lambda t:pytest.fail('must stay silent'))
 assert a.deliver('abc',record) is True

def test_friendly_dates():
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-09T00:39Z')   # Wednesday 01:39 in Lagos (UTC+1)
 assert a.when(now,now)=='Today - Wednesday 9th December, 01:39 WAT'
 assert a.when('2026-12-08T15:00Z',now)=='Yesterday - Tuesday 8th December, 16:00 WAT'
 assert a.when('2026-12-07T10:00Z',now).startswith('2 days ago - Monday 7th December, 11:00')
 assert a.when('2026-12-03T10:00Z',now).startswith('6 days ago - Thursday 3rd December')
 assert a.when('2026-12-02T10:00Z',now).startswith('Last week Wednesday - Wednesday 2nd December')
 assert a.when('2026-10-14T10:00Z',now).startswith('56 days ago - Wednesday 14th October')
 assert a.when('2026-12-07T10:00Z',now,short=True)=='2 days ago 11:00 (Mon 7 Dec)'
 assert a.humanize('close 436.55 (reference 2026-12-08T14:00:00.000Z)',now)=='close 436.55 (reference Yesterday 15:00 (Tue 8 Dec))'

def test_humanize_catches_short_month_day_forms():
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-09T10:00Z')
 out=a.humanize('The 12-08 02:00-06:00 candle closed 105.582 and 12-07 18:00 swept; on 12-06 it held. Price 106.15-106.30 and 1-2 pips stay.',now)
 assert 'Yesterday 03:00 to 07:00 (Tue 8 Dec)' in out and '2 days ago 19:00 (Mon 7 Dec)' in out and '3 days ago (Sun 6 Dec)' in out
 assert '106.15-106.30' in out and '1-2 pips' in out and '12-08' not in out

def test_bars_are_labelled_for_the_ai():
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-09T10:00Z')
 m=a.label_bars({'bars':{'H4':[{'start':'2026-12-08T22:00:00.000Z','open':2,'close':1}]}},now)
 assert m['bars']['H4'][0]['when']=='Yesterday 23:00 (Tue 8 Dec)' and m['bars']['H4'][0]['color']=='red'
 assert 'TIME STYLE' in a.CHAT_SYSTEM and 'TIME STYLE' in a.SYSTEM

def test_message_is_plain_and_has_no_raw_timestamps():
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-09T00:39Z')
 d=a.validate(dict(action='WAIT',bias='SELL',entry=None,stop=None,target=None,evidence=[],reasoning='x',invalidation='',watch=False,assessment='WAIT_CONFIRMATION',claims=[],ai_reasoning='Daily swept 2026-12-07T10:00:00.000Z then closed lower.'),{**packet(),'pair':'BNBUSD'},lenient=True)
 d['evidence']=['H1 2026-12-08T15:00:00.000Z: close 436.55 below reference close 438.05']
 text=a.compose(d,{**packet(),'pair':'BNBUSD'},'model-x',now,'c060f5bd15aa')
 assert 'T15:00' not in text and 'AI OPINION' not in text and '/ask BNBUSD' in text
 assert text.startswith('⚪ BNBUSD - WAIT') and 'Reviewed: Today - Wednesday 9th December' in text and 'Yesterday 16:00 (Tue 8 Dec)' in text

def test_chat_parsing():
 from slk import ai_review as a
 assert a.split_chat('/ask BNBUSD I am short from 440')==('BNBUSD','I am short from 440')
 assert a.split_chat('/ask bnb/usd is this ok')==('BNBUSD','is this ok')
 assert a.split_chat('/ask should I enter')==(None,'should I enter')      # English word, not a pair
 assert a.split_chat('what about the 4H?')==(None,'what about the 4H?')
 assert a.split_chat('/analyze EURUSD') is None and a.split_chat('/ai_status') is None

def test_chat_flow_answers_and_remembers(monkeypatch):
 from slk import ai_review as a, store
 now=pd.Timestamp('2026-12-09T00:39Z');state={};notes=[];photos=[];asked=[]
 monkeypatch.setattr(a,'get',lambda k,d=None:state.get(k,d));monkeypatch.setattr(a,'put',lambda k,v:state.__setitem__(k,v))
 monkeypatch.setattr(a,'tg',lambda m,payload=None,files=None:photos.append(m) or {'chat':{'id':a.OWNER}})
 monkeypatch.setattr(a,'notify',lambda x:notes.append(x) or {'chat':{'id':a.OWNER}})
 monkeypatch.setattr(a,'model_catalog',lambda:{a.VISION[0]})
 monkeypatch.setattr(store,'update',lambda *x,**k:None)
 monkeypatch.setattr(a,'packet',lambda pair,now,relaxed=False:{'pair':pair,'as_of':str(now),'closed_h1_end':str(now),'bars':{'H1':[1]}})
 monkeypatch.setattr(a,'chart',lambda p:b'png')
 monkeypatch.setattr(a,'chat_ask',lambda model,p,png,vision,history,q,prev,user_img=None,**kw:asked.append((len(history),q)) or 'Looks fine. Verdict: DECENT BUT RISKY')
 a.CHATS[:]=[('BNBUSD','I am short from 440')]
 a.answer_chats(now)
 assert state['chat:last']=='BNBUSD' and photos==['sendPhoto'] and 'Verdict' in notes[0] and asked==[(0,'I am short from 440')]
 a.CHATS[:]=[(None,'and the 4H?')]
 a.answer_chats(now+pd.Timedelta(minutes=5))
 assert asked[1]==(2,'and the 4H?') and photos==['sendPhoto']     # same pair remembered, no second chart photo

def test_chat_command_collected_without_trading(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-09T12:00Z')
 monkeypatch.setenv('AI_REVIEW_COMMAND','/ask BNBUSD short from 440, ok?')
 monkeypatch.setattr(a,'get',lambda k,d=None:d);monkeypatch.setattr(a,'put',lambda *x:None)
 monkeypatch.setattr(a,'tg',lambda *x,**k:{'url':'https://example.com/hook'})
 monkeypatch.setattr(a,'notify',lambda x:pytest.fail('web service already replied'))
 assert a.commands(now)==(False,[]) and a.CHATS==[('BNBUSD','short from 440, ok?')]

def test_photo_message_becomes_chat_with_image(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-09T12:00Z')
 monkeypatch.setenv('AI_REVIEW_COMMAND','/ask BNBUSD is my TP fine? [img:AgACAgQAAxkBAAIB]')
 monkeypatch.setattr(a,'get',lambda k,d=None:d);monkeypatch.setattr(a,'put',lambda *x:None)
 monkeypatch.setattr(a,'tg',lambda *x,**k:{'url':'https://example.com/hook'})
 monkeypatch.setattr(a,'notify',lambda x:pytest.fail('web service already replied'))
 a.commands(now)
 assert a.CHATS==[('BNBUSD','is my TP fine?','AgACAgQAAxkBAAIB')]
 monkeypatch.setenv('AI_REVIEW_COMMAND','/ask [img:AgACAgQAAxkBAAIB]');a.commands(now)
 assert a.CHATS==[(None,'','AgACAgQAAxkBAAIB')]

def test_polled_photo_with_caption(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-09T12:00Z')
 monkeypatch.setattr(a,'get',lambda k,d=None:d);monkeypatch.setattr(a,'put',lambda *x:None)
 msg={'caption':'/ask BNBUSD check my levels','photo':[{'file_id':'small_id_000'},{'file_id':'big_id_00001'}],'from':{'id':a.OWNER},'chat':{'id':a.OWNER},'date':int(now.timestamp())}
 monkeypatch.setattr(a,'tg',lambda *x,**k:{'url':''} if x[0]=='getWebhookInfo' else [{'update_id':1,'message':msg}])
 monkeypatch.setattr(a,'notify',lambda x:None)
 a.commands(now)
 assert a.CHATS==[('BNBUSD','check my levels','big_id_00001')]

def test_chat_sends_user_screenshot_to_vision_model(monkeypatch):
 from slk import ai_review as a
 sent={}
 class R:
  ok=True
  def json(self):return {'choices':[{'message':{'content':'Your TP sits at the daily level.'}}]}
 monkeypatch.setenv('NVIDIA_API_KEY','k');monkeypatch.setattr(a,'sources',lambda:[])
 monkeypatch.setattr(a.requests,'post',lambda url,headers=None,json=None,timeout=0:sent.update(body=json) or R())
 out=a.chat_ask(a.VISION[0],{'pair':'BNBUSD','bars':{}},b'png',True,[],'check my levels',None,(b'jpgbytes','image/jpeg'))
 last=sent['body']['messages'][-1]['content']
 assert out.startswith('Your TP') and last[1]['type']=='image_url' and last[1]['image_url']['url'].startswith('data:image/jpeg;base64,')

def _chat_env(monkeypatch,fetch,packet_fn):
 from slk import ai_review as a, store
 import time
 state={};notes=[];asked=[]
 monkeypatch.setattr(time,'sleep',lambda s:None)
 monkeypatch.setattr(a,'get',lambda k,d=None:state.get(k,d));monkeypatch.setattr(a,'put',lambda k,v:state.__setitem__(k,v))
 monkeypatch.setattr(a,'tg',lambda m,payload=None,files=None:{'chat':{'id':a.OWNER}})
 monkeypatch.setattr(a,'notify',lambda x:notes.append(x) or {'chat':{'id':a.OWNER}})
 monkeypatch.setattr(a,'model_catalog',lambda:{a.VISION[0]});monkeypatch.setattr(store,'update',fetch)
 monkeypatch.setattr(a,'packet',packet_fn);monkeypatch.setattr(a,'chart',lambda p:b'png')
 monkeypatch.setattr(a,'telegram_image',lambda fid:(b'jpg','image/jpeg'))
 monkeypatch.setattr(a,'chat_ask',lambda model,p,png,vision,history,q,prev,user_img=None,**kw:asked.append((bool(p['bars']),q,bool(user_img))) or 'Looks fine.')
 return notes,asked

def test_chat_retries_then_uses_saved_candles(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-10T07:47Z');calls=[]
 def fetch(*x,**k):calls.append(1);raise RuntimeError('cTrader unavailable: timeout')
 notes,asked=_chat_env(monkeypatch,fetch,lambda pair,now,relaxed=False:{'pair':pair,'as_of':str(now),'closed_h1_end':'2026-12-10T06:00Z','bars':{'H1':[1]}})
 a.CHATS[:]=[('AUDJPY','my TP ok?')];a.answer_chats(now)
 assert len(calls)==2 and asked[0][0] is True and 'used the latest saved ones' in notes[0]

def test_chat_with_screenshot_works_even_without_candles(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-10T07:47Z')
 def stale(pair,now,relaxed=False):raise ValueError('stale_or_missing_candles')
 notes,asked=_chat_env(monkeypatch,lambda *x,**k:(_ for _ in ()).throw(RuntimeError('x')),stale)
 a.CHATS[:]=[('AUDJPY','check my levels','AgACAgQAAxkB')];a.answer_chats(now)
 assert asked[0][0] is False and asked[0][2] is True and 'screenshot only' in notes[0]
 a.CHATS[:]=[('AUDJPY','no picture')];a.answer_chats(now)
 assert len(asked)==1 and 'screenshot' in notes[1]       # text-only with no candles: asks for a screenshot instead

def test_album_of_images_goes_to_the_model(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-09T12:00Z')
 monkeypatch.setenv('AI_REVIEW_COMMAND','/ask AUDJPY is this not a 4H breakout? [img:AAAAAAAAAA01] [img:BBBBBBBBBB02]')
 monkeypatch.setattr(a,'get',lambda k,d=None:d);monkeypatch.setattr(a,'put',lambda *x:None)
 monkeypatch.setattr(a,'tg',lambda *x,**k:{'url':'https://example.com/hook'})
 a.commands(now)
 assert a.CHATS==[('AUDJPY','is this not a 4H breakout?','AAAAAAAAAA01','BBBBBBBBBB02')]
 sent={}
 class R:
  ok=True
  def json(self):return {'choices':[{'message':{'content':'ok'}}]}
 monkeypatch.setenv('NVIDIA_API_KEY','k');monkeypatch.setattr(a,'sources',lambda:[])
 monkeypatch.setattr(a.requests,'post',lambda url,headers=None,json=None,timeout=0:sent.update(body=json) or R())
 a.chat_ask(a.VISION[0],{'pair':'AUDJPY','bars':{}},b'',True,[],'q',None,[(b'1','image/jpeg'),(b'2','image/jpeg')])
 assert [c['type'] for c in sent['body']['messages'][-1]['content']]==['text','image_url','image_url']

def test_trader_corrections_are_taught_first():
 from slk import ai_review as a
 src=a.sources()
 assert src[0]['source'].endswith('trader_corrections.md') and 'last v-shape' in src[0]['excerpt'].lower() and 'close' in src[0]['excerpt'].lower() and 'NO_TAP' in src[0]['excerpt']

def test_ai_is_independent_of_the_engine(monkeypatch):
 import pathlib
 from slk import ai_review as a
 src=pathlib.Path(a.__file__).read_text()
 import inspect
 assert 'get_bias' not in inspect.getsource(a.packet) and 'get_entries' not in inspect.getsource(a.packet) and 'engine_alignment' not in src
 assert 'engine' not in a.SYSTEM.lower() and 'engine' not in a.CHAT_SYSTEM.lower()
 assert all('engine' not in x['excerpt'].lower() for x in a.sources()[:1])
 d=a.validate(decision(),packet(),lenient=True)
 assert 'engine_agreement' not in d
 sent={}
 class R:
  ok=True
  def json(self):return {'choices':[{'message':{'content':'ok'}}]}
 monkeypatch.setenv('NVIDIA_API_KEY','k')
 monkeypatch.setattr(a.requests,'post',lambda url,headers=None,json=None,timeout=0:sent.update(body=json) or R())
 a.chat_ask(a.VISION[0],{'pair':'X','bars':{}},b'',True,[],'q',None)
 assert 'engine' not in str(sent['body']).lower() and 'earlier_automatic_review' not in str(sent['body'])

def test_database_retry_then_tells_the_owner(monkeypatch):
 from slk import ai_review as a
 import time
 monkeypatch.setattr(time,'sleep',lambda s:None);notes=[];calls=[]
 monkeypatch.setenv('AI_REVIEW_COMMAND','/ask AUDJPY hi')
 def bad():calls.append(1);raise RuntimeError('timed out')
 monkeypatch.setattr(a,'init_db',bad);monkeypatch.setattr(a,'notify',lambda x:notes.append(x))
 with pytest.raises(RuntimeError):a.init_db_retrying()
 assert len(calls)==3 and 'could not reach the database' in notes[0]
 calls.clear();notes.clear();ok=[]
 monkeypatch.setattr(a,'init_db',lambda:ok.append(1) if len(ok)>=1 else (ok.append(0),(_ for _ in ()).throw(RuntimeError('x')))[1])
 a.init_db_retrying();assert not notes

def test_chat_tries_thinking_then_quick_mode(monkeypatch):
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-10T07:47Z');modes=[]
 def ask(model,p,png,vision,history,q,prev,user_img=None,thinking=False):
  modes.append(thinking)
  if thinking:raise ValueError('empty_model_content')
  return 'quick answer'
 notes,asked=_chat_env(monkeypatch,lambda *x,**k:None,lambda pair,now,relaxed=False:{'pair':pair,'as_of':str(now),'closed_h1_end':str(now),'bars':{'H1':[1]}})
 monkeypatch.setattr(a,'chat_ask',ask)
 a.CHATS[:]=[('AUDJPY','check it')];a.answer_chats(now)
 assert modes==[True,False] and 'quick answer' in notes[0]

def test_h4_and_h2_bars_are_not_hidden_for_a_day():
 # Regression: closed_bars used the daily nominal_end for H4/H2, so the newest ~24 hours of H4/H2 candles never reached the AI.
 from slk import candles
 idx=pd.date_range('2026-12-07T22:00Z','2026-12-10T08:00Z',freq='h')
 h=pd.DataFrame(dict(open=range(len(idx)),high=[i+2 for i in range(len(idx))],low=range(len(idx)),close=[i+1 for i in range(len(idx))]),index=idx)
 now=pd.Timestamp('2026-12-10T09:40Z');h=h[h.index+pd.Timedelta(hours=1)<=now]
 with candles.market('AUDJPY'):
  h4=closed_bars(h,'H4',now);h2=closed_bars(h,'H2',now)
 assert pd.Timestamp(h4['start'].iloc[-1])==pd.Timestamp('2026-12-10T02:00Z')   # 06:00-10:00 is still forming at 09:40
 assert pd.Timestamp(h4['end'].iloc[-1])==pd.Timestamp('2026-12-10T06:00Z')
 assert pd.Timestamp(h2['start'].iloc[-1])==pd.Timestamp('2026-12-10T06:00Z')   # 06:00-08:00 finished, 08:00-10:00 forming
 assert len(h4)==len({pd.Timestamp(x) for x in h4['start']}) and all(pd.Timestamp(e)<=now for e in h4['end'])


def test_trade_without_verified_claims_is_blocked():
 d=decision();d['claims']=[]
 v=validate(d,packet(),lenient=True)
 assert v['action']=='WAIT' and 'entry' not in v and 'candle claims' in v['downgrade']
 from slk import ai_review as a
 text=a.compose(v,{**packet(),'pair':'CADJPY'},'m',pd.Timestamp('2026-12-04T10:00Z'),'abcdef1234567890')
 assert 'PROPOSED TRADE' not in text and 'code blocked it' in text

def test_trade_with_target_smaller_than_risk_is_blocked():
 d=decision();d['target']=102   # risk 5, reward 2
 v=validate(d,packet(),lenient=True)
 assert v['action']=='WAIT' and 'smaller than the risk' in v['downgrade']

def test_good_trade_still_stands():
 v=validate(decision(),packet(),lenient=True)
 assert v['action']=='BUY' and not v.get('downgrade')


def test_deriv_names_are_recognised_in_chat_and_analyze():
 from slk import ai_review as a
 assert a.deriv_pair('DV1HZ100V')=='DV1HZ100V' and a.deriv_pair('1HZ100V')=='DV1HZ100V'
 assert a.deriv_pair('BOOM1000')=='DVBOOM1000' and a.deriv_pair('crash500')=='DVCRASH500'
 assert a.deriv_pair('R_100')=='DVR100' and a.deriv_pair('Volatility100')=='DVR100'
 assert a.deriv_pair('EURUSD') is None and a.deriv_pair('HELLO') is None
 assert a.split_chat('/ask BOOM1000 I see a sell here')==('DVBOOM1000','I see a sell here')
 assert a.split_chat('/ask EURUSD hi')==('EURUSD','hi')
 assert a.handle('/analyze R_100',pd.Timestamp('2026-12-12T10:00Z'))==(False,'DVR100')

def test_deriv_synthetics_are_24_7_and_h4_bars_close_on_utc_bins():
 from slk import store,candles,ai_review as a
 assert store.is_24_7('DVR100') and store.is_24_7('DVBOOM1000') and not store.is_24_7('DVFRXEURUSD') and not store.is_24_7('EURUSD')
 idx=pd.date_range('2026-12-01',periods=24*10,freq='h',tz='UTC')
 h=pd.DataFrame({'open':1.0,'high':2.0,'low':0.5,'close':1.5},index=idx)
 now=pd.Timestamp('2026-12-10T09:30Z')
 with candles.market('DVR100'):
  b=a.closed_bars(h,'H4',now)
 assert pd.Timestamp(b['start'].iloc[-1])==pd.Timestamp('2026-12-10T04:00Z')   # 04:00-08:00 is done, 08:00-12:00 is still forming


def test_message_naming_several_pairs_loads_each_pair(monkeypatch):
 from slk import ai_review as a, store
 now=pd.Timestamp('2026-12-16T06:39Z');state={'chat:last':'BTCUSD'};notes=[];fetched=[];asked=[]
 monkeypatch.setattr(a,'get',lambda k,d=None:state.get(k,d));monkeypatch.setattr(a,'put',lambda k,v:state.__setitem__(k,v))
 monkeypatch.setattr(a,'tg',lambda m,payload=None,files=None:{'chat':{'id':a.OWNER}})
 monkeypatch.setattr(a,'notify',lambda x:notes.append(x) or {'chat':{'id':a.OWNER}})
 monkeypatch.setattr(a,'model_catalog',lambda:{a.VISION[0]})
 monkeypatch.setattr(store,'update',lambda pair,**k:fetched.append(pair))
 monkeypatch.setattr(a,'packet',lambda pair,now,relaxed=False:{'pair':pair,'as_of':str(now),'closed_h1_end':str(now),'bars':{'H1':[1]}})
 monkeypatch.setattr(a,'chart',lambda p:b'png')
 monkeypatch.setattr(a,'chat_ask',lambda model,p,png,vision,history,q,prev,user_img=None,**kw:asked.append(p['pair']) or 'Fine. Verdict: WEAK')
 msg='USDCAD · BUY · M↑ W↑\nUSDCHF · BUY\nGBPUSD · SELL\nNZDUSD · SELL\nAlignment only'
 assert a.mentioned_pairs(msg)==['USDCAD','USDCHF','GBPUSD','NZDUSD'] and a.mentioned_pairs('hello world')==[]
 a.CHATS[:]=[(None,msg)];a.answer_chats(now)
 assert fetched==['USDCAD','USDCHF','GBPUSD','NZDUSD'] and asked==fetched     # not BTCUSD
 assert state['chat:last']=='USDCAD' and sum('Verdict' in n for n in notes)==4


def _case_packet(side='BUY'):
 from slk import ai_eval
 case=ai_eval.make_case(7,'WITH_ENTRY',side);nd=case.get('nd',3)
 h4=[dict(start=c['start'],end=(pd.Timestamp(c['start'])+pd.Timedelta(hours=4)).isoformat(),open=c['open'],high=c['high'],low=c['low'],close=c['close']) for c in case['candles']]
 lv=case['level'];up=side=='SELL'
 d=[dict(start=str(pd.Timestamp('2026-12-%02dT22:00:00Z'%(8+i))),end='',open=lv*(1.001 if not up else .999),high=lv*(1.002 if not up else 1.0003),low=lv*(.9997 if not up else .998),close=lv*(1.0015 if not up else .9985)) for i in range(8)]
 return case,{'pair':'USDCAD','as_of':'2026-12-16T09:00:00+00:00','bars':{'H4':h4,'D':d}}

def test_structure_facts_apply_the_method_at_the_traders_level():
 from slk import ai_review as a
 for side in ('BUY','SELL'):
  case,p=_case_packet(side)
  txt=a.structure_facts(p,'is this a '+side.lower()+' reject day at '+('%.*f'%(case.get('nd',3),case['level']))+'?',None,'m',pd.Timestamp('2026-12-16T09:30Z'))
  assert 'CODE-CHECKED FACTS' in txt and 'External breakout' in txt and 'WITH_ENTRY' in txt and 'daily reject day' in txt
 assert a.structure_facts(p,'no price in this message',None,'m',pd.Timestamp('2026-12-16T09:30Z'))==''
 assert a.structure_facts(p,'look at 99999.5',None,'m',pd.Timestamp('2026-12-16T09:30Z'))==''   # far from price: not a level

def test_levels_come_from_the_screenshot_when_not_typed(monkeypatch):
 from slk import ai_review as a
 case,p=_case_packet('BUY')
 monkeypatch.setattr(a,'read_levels',lambda model,imgs,pair:([case['level']],'BUY'))
 txt=a.structure_facts(p,'is this not a daily reject day on the blue line?',[(b'x','image/png')],'m',pd.Timestamp('2026-12-16T09:30Z'))
 assert 'BUY story' in txt and 'External breakout' in txt

def test_daily_candle_is_named_by_its_trading_day():
 from slk import ai_review as a
 now=pd.Timestamp('2026-12-16T09:33Z')   # Wednesday morning in Lagos
 bar=dict(start='2026-12-14T22:00:00Z',end='2026-12-15T22:00:00Z',open=1,high=2,low=.5,close=1.5)   # starts Mon 23:00 WAT, is TUESDAY's candle
 out=a.label_bars({'pair':'USDCAD','bars':{'D':[bar],'H4':[dict(bar,start='2026-12-16T06:00:00Z')]}},now)['bars']
 assert out['D'][0]['when']=='Yesterday (Tue 15 Dec)' and out['H4'][0]['when'].startswith('Today 07:00')


def test_code_finds_the_tapped_daily_level_without_any_screenshot():
 from slk import ai_review as a
 D=lambda o,h,l,c:dict(open=o,high=h,low=l,close=c)
 dd=[D(1.4500,1.4510,1.4300,1.4320),D(1.4320,1.4330,1.4210,1.4230),D(1.4230,1.4380,1.4220,1.4360),D(1.4250,1.4410,1.4240,1.4400),   # big green day, closes 1.4400
     D(1.4400,1.4402,1.4370,1.4382),                      # red day after it: the A shape, level 1.4400
     D(1.4382,1.4440,1.4371,1.4427),                      # green day wicks through 1.4400 and closes above
     D(1.4427,1.4458,1.4396,1.4425)]                      # doji wicks to 1.4396 and closes above
 assert a.auto_levels(dd,1.4465)==[(1.44,'BUY')]
 flat=[D(1.0,1.01,.99,1.005)]*9
 assert a.auto_levels(flat,1.0)==[]


def test_a_line_a_few_pips_off_still_counts_because_brokers_differ():
 from slk import ai_review as a, ai_eval
 case,p=_case_packet('BUY');sol=ai_eval.solve(case);tap=case['candles'][sol['tap']-1]
 atr=sum(c['high']-c['low'] for c in case['candles'])/len(case['candles'])
 off=tap['low']-.1*atr                      # the trader's line sits just below the wick on his broker's feed
 txt=a.structure_facts(p,'buy reject at '+('%.*f'%(case.get('nd',3)+1,off)),None,'m',pd.Timestamp('2026-12-16T09:30Z'))
 assert 'tolerance' not in txt and 'price differences between brokers' in txt and '4H tap candle' in txt

def test_solve_tolerance_is_off_by_default():
 from slk import ai_eval
 case=ai_eval.make_case(7,'WITH_ENTRY','SELL');assert ai_eval.solve(case)==ai_eval.solve(case,0.0)


def test_automatic_review_keeps_daily_timestamps_and_gets_code_checked_facts(monkeypatch):
 from slk import ai_review as a
 case,p=_case_packet('BUY');sent=[]
 out=a.label_bars({'pair':'USDCAD','bars':{'D':p['bars']['D'][:2]}},pd.Timestamp('2026-12-16T09:30Z'))['bars']['D'][0]
 assert 'start' in out and 'when' in out                                    # claims need the exact start
 assert 'start' not in a.label_bars({'pair':'USDCAD','bars':{'D':p['bars']['D'][:2]}},pd.Timestamp('2026-12-16T09:30Z'),chat=True)['bars']['D'][0]
 class R:
  ok=True
  def json(s):return {'choices':[{'message':{'content':'{}'},'finish_reason':'stop'}],'usage':{}}
 monkeypatch.setattr(a.requests,'post',lambda url,headers=None,json=None,timeout=0:sent.append(json) or R())
 monkeypatch.setattr(a,'reserve',lambda now:None);monkeypatch.setenv('NVIDIA_API_KEY','k')
 monkeypatch.setattr(a,'structure_facts',lambda *x,**k:'[CODE-CHECKED FACTS: test]')
 try:a.ask('m',p,b'',False,pd.Timestamp('2026-12-16T09:30Z'))
 except Exception:pass
 assert 'CODE-CHECKED FACTS: test' in sent[0]['messages'][1]['content']
