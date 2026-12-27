import sys,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'webapp'))
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
from demo_review import register_routes,capture,clean_review,classify_demo_outcome
class DB:
 def __init__(self):self.calls=[];self.rows={};self.reviews=[]
 def execute(self,sql,args):
  self.calls.append((sql,args))
  if 'INSERT IGNORE' in sql:
   uid,account,pos,payload,at=args;self.rows.setdefault((uid,account,pos),dict(id=len(self.rows)+1,user_id=uid,snapshot=payload,created_at=at))
  else:self.reviews.append(dict(user_id=args[0],trade_id=args[1],payload=args[2],created_at=args[3],id=len(self.reviews)+1))
  return 1
 def query(self,sql,args=None):
  if 'FROM settings' in sql:return []
  if 'demo_review_state' in sql or 'demo_account_review_state' in sql:return []
  if 'demo_trade_reviews' in sql:return [r for r in self.reviews if r['user_id']==args[0] and r['trade_id']==args[1]]
  return [r for r in self.rows.values() if r['user_id']==args[0] and (len(args)==1 or r['id']==args[1])]
class Tests(unittest.TestCase):
 def setUp(self):
  self.db=DB();self.s=dict(pair='EURUSD',side='BUY',entry=1.1,stop=1.09,target=1.12,opened_at='2026-11-27T10:00:00Z',model='test',model_version='sha',timeframe='H1',broker_position_id='123')
  app=FastAPI();register_routes(app,lambda:{'id':7},self.db);self.client=TestClient(app)
 def seed(self,uid=7):capture(self.db,uid,{'id':'abc','is_live':False},self.s)
 def test_demo_only(self):
  for a in ({'id':'a'},{'id':'a','is_live':True},{'id':'a','is_live':'false'}):
   with self.assertRaises(ValueError):capture(self.db,7,a,self.s)
 def test_idempotent_original(self):
  self.seed();self.s['stop']=1.08;self.seed();self.assertEqual(json.loads(next(iter(self.db.rows.values()))['snapshot'])['stop'],1.09)
 def test_ownership(self):
  self.seed(8);self.assertEqual(self.client.get('/api/demo-review/trades').json()['trades'],[])
  self.assertEqual(self.client.post('/api/demo-review/trades/1/reviews',json={'notes':'x'}).status_code,404)
 def test_append_only(self):
  self.seed()
  for x in (1.08,1.07):self.assertEqual(self.client.post('/api/demo-review/trades/1/reviews',json={'notes':'fix','proposed_stop':x}).status_code,200)
  d=self.client.get('/api/demo-review/trades/1').json();self.assertEqual(len(d['reviews']),2);self.assertEqual(d['trade']['stop'],1.09)
  self.assertFalse(any('UPDATE' in sql for sql,a in self.db.calls))
 def test_invalid_price(self):
  for v in (True,-1,float('nan'),float('inf'),'1.2'):
   with self.assertRaises(HTTPException):clean_review({'proposed_stop':v})
 def test_unknown_field(self):
  with self.assertRaises(HTTPException):clean_review({'execute':True})
 def test_closed_outcome_requires_broker_exit_match(self):
  closed={'status':'CLOSED','close_deals':[{'price':1.12}]}
  self.assertEqual(classify_demo_outcome(self.s,closed),'TP')
  self.assertEqual(classify_demo_outcome(self.s,{**closed,'close_deals':[{'price':1.09}]}),'SL')
  self.assertEqual(classify_demo_outcome(self.s,{**closed,'close_deals':[{'price':1.105}]}),'OTHER')
  self.assertEqual(classify_demo_outcome(self.s,{'status':'CLOSED'}),'UNKNOWN')
  self.assertEqual(classify_demo_outcome(self.s,{'status':'OPEN'}),'OPEN')
if __name__=='__main__':unittest.main()

def test_same_broker_position_id_on_different_accounts_is_not_mixed():
 db=DB()
 snapshot=dict(pair='EURUSD',side='BUY',entry=1.1,stop=1.09,target=1.12,opened_at='2026-11-27T10:00:00Z',model='continuation',model_version='v1',timeframe='H1',broker_position_id='42',price_tick=.00001)
 capture(db,7,{'id':'account-a','is_live':False},{**snapshot,'strategy_account':'kk'})
 capture(db,7,{'id':'account-b','is_live':False},{**snapshot,'strategy_account':'bishop_aligned'})
 original=db.query
 def query(sql,args=None):
  if 'demo_account_review_state' in sql:
   return [{'account_id':'account-a','broker_position_id':'42','payload':json.dumps({'status':'CLOSED','close_deals':[{'price':1.12}]})},
           {'account_id':'account-b','broker_position_id':'42','payload':json.dumps({'status':'CLOSED','close_deals':[{'price':1.09}]})}]
  return original(sql,args)
 db.query=query
 app=FastAPI();register_routes(app,lambda:{'id':7},db)
 result=TestClient(app).get('/api/demo-review/trades').json()
 assert {r['account_id']:r['outcome'] for r in result['trades']}=={'account-a':'TP','account-b':'SL'}
 assert len(result['by_entry_type'])==2


def test_small_stop_does_not_mislabel_an_sl_as_tp():
 snapshot={'stop':1.1000,'target':1.1003,'price_tick':.00001}
 assert classify_demo_outcome(snapshot,{'status':'CLOSED','close_deals':[{'price':1.1000}]})=='SL'
