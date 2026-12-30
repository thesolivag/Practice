import json
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from slk import demo_execution as m

NOW=datetime.now(timezone.utc)

def routes():
 return {name:dict(account_id=str(i+5),risk_pct=1.0,max_open=1,enabled_at=(NOW-timedelta(hours=1)).isoformat()) for i,name in enumerate(m.ROUTES)}

class Cursor:
 def __enter__(self):return self
 def __exit__(self,*a):pass
 def execute(self,*a):pass
 def fetchone(self):return {'acquired':1}
class Conn:
 def cursor(self):return Cursor()
 def close(self):pass
class DB:
 def __init__(self):
  self.settings={m.ROUTE_KEY:json.dumps(routes()),'kill_switch':'off','demo_execution_enabled':'on','demo_policy_ready_at':'ready'}
  self.registry={};self.calls=[];self.rows=[]
 def get_setting(self,k,default=None):return self.settings.get(k,default)
 def set_setting(self,k,v):self.settings[k]=v
 def connect(self):return Conn()
 def execute(self,sql,args=None):
  self.calls.append((sql,args))
  if sql.startswith('INSERT INTO demo_execution_orders'):
   key,ident,pair,state,plan,at=args;assert key not in self.registry
   self.registry[key]=dict(client_id=key,plan=plan,state=state)
  if sql.startswith('UPDATE demo_execution_orders SET state='):
   self.registry[args[-1]].update(state=args[0],plan=args[1])
  return 1
 def query(self,sql,args=None):
  if "state='SUBMITTING'" in sql:return [r for r in self.registry.values() if r['state']=='SUBMITTING']
  if 'WHERE client_id=' in sql:return [self.registry[args[0]]] if args[0] in self.registry else []
  if 'FROM entries' in sql:return self.rows
  if 'FROM bias' in sql:return [{'id':1}]
  if 'bishop_app_entries' in sql:return self.rows
  return []

class Broker:
 def __init__(self,db,account_id='5'):
  self.account_is_live=False;self.account_id=int(account_id);self.db=db;self.sent=[];self.fail=False
 def __enter__(self):return self
 def __exit__(self,*a):pass
 def get_trader(self):return dict(login=100+self.account_id,balance=100000,deposit_asset_id=2)
 def request(self,msg):
  if msg.DESCRIPTOR.name=='ProtoOAGetTickDataReq':return SimpleNamespace(tickData=[],hasMore=False)
  return SimpleNamespace(symbol=[SimpleNamespace(symbolId=1,quoteAssetId=2,enabled=True)])
 def symbol(self,p):return dict(symbol_id=1,digits=5,pip_position=4,lot_size=10000000,min_volume=100000,step_volume=100000,max_volume=100000000)
 def get_spot(self,p):return 1.101,1.102
 def trendbar_rows(self,p,tf,start,end):
  return [[t,1.101,1.101,1.101,1.101,0] for t in range(int(start.timestamp()),int(end.timestamp())+1,60)]
 def place_limit_order(self,*a,**k):
  assert k['client_order_id'] in self.db.registry
  assert self.db.registry[k['client_order_id']]['state']=='SUBMITTING'
  assert k['allow_live'] is False
  self.sent.append((a,k))
  if self.fail:raise TimeoutError()
  return {'status':'PENDING','order_id':99}

def entry():return dict(id=1,bias_id=1,pair='EURUSD',side='BUY',entry=1.1,stop=1.09,tp2=1.12,tf='H1',model='continuation',source_id='kk:1',source_entry_id=1)

def run(db,brokers,**kw):
 with patch.object(m,'db',db),patch.object(m,'CTraderClient',side_effect=lambda **k:brokers[k['account_id']]),patch.object(m,'reconcile',return_value=([],[])),patch.object(m.recovery if hasattr(m,'recovery') else __import__('slk.recovery',fromlist=['active']),'active',return_value=False):
  return m.run(**kw)

def test_three_accounts_use_distinct_ids_and_one_percent_risk():
 db=DB();brokers={str(i):Broker(db,str(i)) for i in (5,6,7)}
 with patch.object(m,'candidates',return_value=iter(())):
  run(db,brokers,check_only=True)
 assert not any(b.sent for b in brokers.values())
 assert {c['account_id'] for c in m_routes(db).values()}=={'5','6','7'}

def m_routes(db):
 with patch.object(m,'db',db):return m.account_routes()

def test_account_registry_rejects_reused_account():
 db=DB();r=routes();r['bishop_standalone']['account_id']='5';db.settings[m.ROUTE_KEY]=json.dumps(r)
 with pytest.raises(ValueError,match='own demo account'):m_routes(db)

def test_live_account_rejected_before_submission():
 db=DB();brokers={str(i):Broker(db,str(i)) for i in (5,6,7)};brokers['5'].account_is_live=True
 with pytest.raises(RuntimeError,match='kk'):run(db,brokers)
 assert not brokers['5'].sent

def test_kill_switch_stops_all_new_orders():
 db=DB();db.settings['kill_switch']='on';brokers={str(i):Broker(db,str(i)) for i in (5,6,7)}
 with patch.object(m,'submit_candidates',side_effect=AssertionError('must not submit')):run(db,brokers)

def test_uncertain_send_blocks_only_that_account():
 db=DB();b=Broker(db);b.fail=True
 with patch.object(m,'db',db),patch.object(m,'candidates',return_value=iter([entry()])):
  m.submit_candidates(b,'kk',routes()['kk'],[],[],NOW,7)
 with patch.object(m,'db',db),patch.object(m,'candidates',side_effect=AssertionError('ambiguous order retried')):
  m.submit_candidates(b,'kk',routes()['kk'],[],[],NOW,7)
 assert len(b.sent)==1
 assert next(iter(db.registry.values()))['state']=='SUBMITTING'

@pytest.mark.parametrize('route',m.ROUTES)
def test_account_bound_claim_and_correct_risk(route):
 db=DB();cfg=routes()[route];b=Broker(db,cfg['account_id'])
 # This test isolates routing/sizing with a verified episode and observed zero
 # commission. Missing fee evidence is covered separately by admission tests.
 from bishop.v2 import broker_admission
 candidate={**entry(),'bishop_episode':{'id':'routing-test'},
            'created_at':NOW.replace(second=0,microsecond=0).isoformat()}
 with patch.object(m,'db',db),patch.object(m,'candidates',side_effect=lambda *a:iter([candidate])),patch.object(broker_admission,'commission_rate',return_value=0.):
  m.submit_candidates(b,route,cfg,[],[],NOW,7)
  m.submit_candidates(b,route,cfg,[],[],NOW,7)
 assert len(b.sent)==1
 args,kw=b.sent[0];volume=args[2]
 # EURUSD quote equals USD account; 100-pip stop: risk <= $1000, within one volume step.
 risk=(volume/100)*.01
 assert 990<=risk<=1000
 plan=json.loads(next(iter(db.registry.values()))['plan'])
 assert plan['route']==route and plan['account_id']==cfg['account_id'] and plan['risk_pct']==1.0
 assert plan['price_tick']==1e-5

def test_no_capacity_no_order():
 db=DB();b=Broker(db)
 with patch.object(m,'db',db),patch.object(m,'candidates',side_effect=AssertionError('at capacity')):
  m.submit_candidates(b,'kk',routes()['kk'],[{}],[],NOW,7)


def test_uncapped_account_accepts_all_distinct_pending_signals_with_existing_order():
 db=DB();b=Broker(db);cfg={**routes()['kk'],'max_open':None}
 rows=[{**entry(),'id':i,'source_entry_id':i,'source_id':'kk:'+str(i)} for i in (1,2,3)]
 with patch.object(m,'db',db),patch.object(m,'candidates',side_effect=lambda *a:iter(rows)):
  m.submit_candidates(b,'kk',cfg,[{}],[{}],NOW,7)
  m.submit_candidates(b,'kk',cfg,[{}],[{}],NOW,7)
 assert len(b.sent)==3 and len(db.registry)==3
 assert all(json.loads(r['plan'])['risk_pct']==1.0 for r in db.registry.values())
 assert all((args[2]/100)*.01<=1000 for args,kwargs in b.sent)


def test_explicit_numeric_cap_still_counts_new_submissions_within_batch():
 db=DB();b=Broker(db);cfg={**routes()['kk'],'max_open':2}
 rows=[{**entry(),'id':i,'source_entry_id':i,'source_id':'kk:'+str(i)} for i in (1,2,3)]
 with patch.object(m,'db',db),patch.object(m,'candidates',return_value=iter(rows)):
  m.submit_candidates(b,'kk',cfg,[],[{}],NOW,7)
 assert len(b.sent)==1


def test_uncapped_batch_stops_on_uncertain_submission_without_trying_later_signals():
 db=DB();b=Broker(db);b.fail=True;cfg={**routes()['kk'],'max_open':None}
 rows=[{**entry(),'id':i,'source_entry_id':i,'source_id':'kk:'+str(i)} for i in (1,2)]
 with patch.object(m,'db',db),patch.object(m,'candidates',return_value=iter(rows)):
  m.submit_candidates(b,'kk',cfg,[],[{}],NOW,7)
 assert len(b.sent)==1 and len(db.registry)==1
 assert next(iter(db.registry.values()))['state']=='SUBMITTING'


@pytest.mark.parametrize('value',[0,-1,1.5,True,'bad',11])
def test_invalid_order_limits_fail_closed(value):
 with pytest.raises(ValueError):m.order_limit({'max_open':value})


def test_only_pending_signals_are_submitted_not_historical_paper_fills():
 db=DB();calls=[]
 def query(sql,args=None):calls.append(sql);return []
 with patch.object(m,'db',db),patch.object(db,'query',side_effect=query):
  list(m.candidates('kk',routes()['kk'],NOW,7))
 assert "status='PENDING'" in calls[0] and 'TRIGGERED' not in calls[0]


def test_concurrency_policy_refuses_a_live_account_before_writing(monkeypatch):
 from scripts import apply_demo_concurrency as policy
 from contextlib import nullcontext
 cfg=routes();before=json.loads(json.dumps(cfg))
 monkeypatch.setattr(policy.execution,'account_routes',lambda:cfg)
 monkeypatch.setattr(policy,'feed_lock',lambda *a,**k:nullcontext(True))
 class Client:
  def __init__(self,**kwargs):self.account_is_live=kwargs['account_id']=='6';self.permission_scope='SCOPE_TRADE'
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get_positions(self):return []
  def get_orders(self):return [{'order_id':123}]
 monkeypatch.setattr(policy,'CTraderClient',Client)
 monkeypatch.setattr(policy.db,'connect',lambda:pytest.fail('No policy write before every demo account is verified'))
 with pytest.raises(RuntimeError,match='demo trading'):policy.main()
 assert cfg==before


def test_concurrency_policy_changes_only_the_order_limit_and_keeps_existing_orders(monkeypatch):
 from scripts import apply_demo_concurrency as policy
 from contextlib import nullcontext
 cfg=routes();saved=[]
 monkeypatch.setattr(policy.execution,'account_routes',lambda:cfg)
 monkeypatch.setattr(policy,'feed_lock',lambda *a,**k:nullcontext(True))
 class Client:
  account_is_live=False;permission_scope='SCOPE_TRADE'
  def __init__(self,**kwargs):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get_positions(self):return [{'position_id':1}]
  def get_orders(self):return [{'order_id':123}]
 class Cur:
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def execute(self,sql,args):
   if sql.startswith('INSERT'):saved.append(json.loads(args[1]))
  def fetchone(self):return {'v':json.dumps(cfg)}
 class Connection:
  def begin(self):pass
  def cursor(self):return Cur()
  def commit(self):pass
  def rollback(self):pytest.fail('Valid policy must commit')
  def close(self):pass
 monkeypatch.setattr(policy,'CTraderClient',Client)
 monkeypatch.setattr(policy.db,'connect',lambda:Connection())
 policy.main();assert len(saved)==1
 for route,value in saved[0].items():
  assert value=={**cfg[route],'max_open':None}

def test_keys_differ_for_same_signal_across_accounts_and_strategies():
 assert len({m.client_key(r,a,'bishop:same') for r in m.ROUTES for a in ('5','6')})==6


def test_remodel_retires_only_tracked_legacy_standalone_pending_limits():
 db=DB();b=Broker(db,'6');cancelled=[]
 plan=dict(route='bishop_standalone',source_id='bishop:old',entry_id='old',account_id='6')
 record=dict(client_id='old-key',state='PENDING',plan=json.dumps(plan))
 db.registry['old-key']=record;db.rows=[{'status':'PENDING'}]
 b.cancel_order=lambda oid,**kw:cancelled.append((oid,kw)) or {'status':'ORDER_CANCELLED'}
 pending=[{'order_id':12,'client_order_id':'old-key'},{'order_id':99,'client_order_id':'manual'}]
 positions=[{'position_id':8}]
 with patch.object(m,'db',db),patch.object(b,'request',return_value=SimpleNamespace(order=[],hasMore=False)):
  m.reconcile_order_history(b,db.registry,positions,pending,NOW)
 assert cancelled==[(12,{'allow_live':False})]
 assert pending==[{'order_id':99,'client_order_id':'manual'}] and positions==[{'position_id':8}]
 assert db.registry['old-key']['state']=='CANCELLED'
 assert json.loads(db.registry['old-key']['plan'])['cancellation_reason'].startswith('BISHOP_LEGACY')

def test_candidate_queries_cutoff_at_activation_and_do_not_replay_old_signals():
 db=DB();db.rows=[entry()];cfg=routes()['kk'];cfg['enabled_at']=NOW.isoformat()
 calls=[]
 def query(sql,args):calls.append((sql,args));return [entry()] if 'entries' in sql else [{'id':1}]
 with patch.object(m,'db',db),patch.object(db,'query',side_effect=query):
  assert len(list(m.candidates('kk',cfg,NOW,7)))==1
 assert calls[0][1][0]==NOW.replace(tzinfo=None)

def test_bishop_route_uses_frozen_classification_and_primary_source():
 from slk import bishop_paper as bp
 db=DB();db.rows=[{'signal_id':'signal','payload':json.dumps({'web_bias':{'bias':{'id':1}}})}]
 frozen={**entry(),'source':'ctrader:EURUSD'}
 with patch.object(m,'db',db),patch.object(bp,'display_status',return_value='PENDING'),patch.object(bp,'public_entry',return_value=frozen):
  assert not list(m.candidates('bishop_standalone',routes()['bishop_standalone'],NOW,7))
  assert len(list(m.candidates('bishop_aligned',routes()['bishop_aligned'],NOW,7)))==1

def test_sizing_reduces_volume_for_wider_stops_and_refuses_below_minimum():
 b=Broker(DB());info=b.symbol('EURUSD')
 assert m.sized_volume(100000,1,1.1,1.08,info,1)<m.sized_volume(100000,1,1.1,1.09,info,1)
 assert m.sized_volume(10,1,1.1,1.09,info,1)==0

def test_reconciliation_filters_registry_and_state_by_account():
 db=DB();b=Broker(db,'5')
 for account in ('5','6'):
  key='own'+account
  db.registry[key]={'client_id':key,'plan':json.dumps({'account_id':account}),'state':'PENDING'}
 queries=[]
 def query(sql,args=None):
  queries.append((sql,args))
  return list(db.registry.values()) if sql=='SELECT * FROM demo_execution_orders' else []
 b.get_symbols=lambda:None;b.get_positions=lambda:[];b.get_orders=lambda:[]
 with patch.object(m,'db',db),patch.object(db,'query',side_effect=query),patch.object(m,'reconcile_deals') as deals:
  m.reconcile(b,7,NOW)
 assert set(deals.call_args.args[3])=={'own5'}
 assert any('account_id=%s' in sql and args==(7,'5') for sql,args in queries)


def test_live_account_in_configuration_prevents_all_registry_writes(monkeypatch):
 from ctrader import tokens
 db=DB();brokers={str(i):Broker(db,str(i)) for i in (5,6,7)};brokers['6'].account_is_live=True
 for route,key in m.ROUTES.items():monkeypatch.setenv(key,routes()[route]['account_id'])
 with patch.object(m,'db',db),patch.object(m,'CTraderClient',side_effect=lambda **k:brokers[k['account_id']]),patch.object(tokens,'default_settings',return_value=object()),patch.object(tokens,'_oauth_lock') as lock:
  with pytest.raises(ValueError,match='Demo account'):m.configure_accounts()
  lock.assert_not_called()
 assert not db.calls


def test_explicit_permission_rejection_is_recorded_and_does_not_block_account():
 from ctrader.client import CTraderError
 db=DB();b=Broker(db)
 def reject(*a,**k):raise CTraderError('UNKNOWN_ERROR','TRADE permission required')
 b.place_limit_order=reject
 with patch.object(m,'db',db),patch.object(m,'candidates',return_value=iter([entry()])):
  m.submit_candidates(b,'kk',routes()['kk'],[],[],NOW,7)
 record=next(iter(db.registry.values()))
 assert record['state']=='REJECTED'
 assert json.loads(record['plan'])['rejection']=='TRADE_PERMISSION_REQUIRED'
 assert not db.query("SELECT plan FROM demo_execution_orders WHERE state='SUBMITTING'")


def test_demo_activation_rejects_recovery_live_drake_and_general_auto_trade():
 safe={'recovery_pending':'off','auto_trade':'off','drake_accounts':json.dumps({'demo1':{'env':'demo','live_ok':False}})}
 m.activation_allowed(safe)
 for override in ({'recovery_pending':'on'}, {'auto_trade':'on'}, {'drake_accounts':'{}'}, {'drake_accounts':json.dumps({'real':{'env':'live','live_ok':True}})}):
  with pytest.raises(ValueError):m.activation_allowed({**safe,**override})

