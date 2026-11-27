import unittest
from unittest.mock import patch
from types import SimpleNamespace
from datetime import datetime
from slk import demo_execution as m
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
  self.settings={'risk_pct':'0.5','demo_max_open':'1','kill_switch':'off','demo_execution_enabled':'on','demo_policy_ready_at':'ready','demo_enabled_at':'2026-11-27T00:00:00+00:00'};self.claimed=False;self.calls=[]
 def get_setting(self,k,default=None):return self.settings.get(k,default)
 def set_setting(self,k,v):self.settings[k]=v
 def connect(self):return Conn()
 def execute(self,sql,args=None):
  self.calls.append((sql,args))
  if sql.startswith('INSERT INTO demo_execution_orders'):self.claimed=True
  return 1
 def query(self,sql,args=None):
  if "state='SUBMITTING'" in sql:return []
  if 'FROM entries' in sql:return [dict(id=1,bias_id=1,pair='EURUSD',side='BUY',entry=1.1,stop=1.09,tp2=1.12,tf='H1',model='continuation')]
  if 'FROM bias' in sql:return [{'id':1}]
  if 'WHERE client_id=' in sql:return [{'client_id':'kkdemo-e1'}] if self.claimed else []
  return []
class Broker:
 def __init__(self,db):self.account_is_live=False;self.account_id=5;self.db=db;self.sent=[];self.fail=False
 def __enter__(self):return self
 def __exit__(self,*a):pass
 def get_trader(self):return {'login':10124283,'balance':10000,'deposit_asset_id':2}
 def request(self,msg):return SimpleNamespace(symbol=[SimpleNamespace(symbolId=1,quoteAssetId=2,enabled=True)])
 def symbol(self,p):return dict(symbol_id=1,digits=5,pip_position=4,lot_size=10000000,min_volume=100000,step_volume=100000,max_volume=100000000)
 def get_spot(self,p):return 1.101,1.102
 def place_limit_order(self,*a,**k):
  assert self.db.claimed,'Must persist claim before broker send'
  assert k['allow_live'] is False
  self.sent.append((a,k))
  if self.fail:raise TimeoutError()
  return {'status':'PENDING','order_id':99}
class Tests(unittest.TestCase):
 def setUp(self):self.db=DB();self.b=Broker(self.db)
 def run_worker(self,positions=None):
  with patch.object(m,'db',self.db),patch.object(m,'CTraderClient',return_value=self.b),patch.object(m,'reconcile',return_value=(positions or [],[])):m.run()
 def test_claim_before_send_and_no_repeat(self):
  self.run_worker();self.run_worker();self.assertEqual(len(self.b.sent),1)
 def test_saved_kill_switch(self):
  self.db.settings['kill_switch']='on';self.run_worker();self.assertFalse(self.b.sent)
 def test_account_identity(self):
  self.b.account_is_live=True
  with self.assertRaises(ValueError):self.run_worker()
  self.assertFalse(self.b.sent)
 def test_waits_for_policy_scan(self):
  self.db.settings.pop('demo_policy_ready_at');self.run_worker();self.assertFalse(self.b.sent)
 def test_capacity(self):self.run_worker([{'id':1}]);self.assertFalse(self.b.sent)
 def test_uncertain_send_not_retried(self):
  self.b.fail=True;self.run_worker();self.run_worker();self.assertEqual(len(self.b.sent),1)
 def test_wider_stop_sizes_down(self):
  info=self.b.symbol('EURUSD')
  a=m.sized_volume(10000,.5,1.1,1.09,info,1);b=m.sized_volume(10000,.5,1.1,1.08,info,1)
  self.assertLess(b,a);self.assertLessEqual(a/100*.01,50)
 def test_below_broker_minimum(self):self.assertEqual(m.sized_volume(10,.5,1.1,1.09,self.b.symbol('EURUSD'),1),0)
if __name__=='__main__':unittest.main()
