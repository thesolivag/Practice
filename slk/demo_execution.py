"""Owner-only cTrader DEMO limit execution and review reconciliation.

Every submission is claimed durably before sending. Unknown submission results
are never retried automatically. Broker demo identity is checked on every run.
"""
import argparse,json,math,os,time
from datetime import datetime,timedelta,timezone
from slk import db,tenancy,kk_paper
from ctrader.client import CTraderClient
from ctrader import sizing
from ctrader.framing import oa
from webapp.demo_review import SCHEMA,capture

REGISTRY='''CREATE TABLE IF NOT EXISTS demo_execution_orders (
 client_id VARCHAR(64) PRIMARY KEY, entry_id BIGINT NOT NULL, pair VARCHAR(32) NOT NULL,
 state VARCHAR(32) NOT NULL, plan LONGTEXT NOT NULL, updated_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'''
STATE='''CREATE TABLE IF NOT EXISTS demo_review_state (
 user_id BIGINT NOT NULL, broker_position_id VARCHAR(64) NOT NULL,
 payload LONGTEXT NOT NULL, updated_at BIGINT NOT NULL,
 PRIMARY KEY(user_id,broker_position_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'''

def config():
 risk=float(db.get_setting('risk_pct','0.5'))
 maximum=int(db.get_setting('demo_max_open','1'))
 if not math.isfinite(risk) or not 0<risk<=2 or not 1<=maximum<=10:raise ValueError('Invalid saved demo risk settings')
 return risk,maximum

def quote_conversion(c,light,quote,deposit):
 if quote==deposit:return 1.0
 for s in light:
  if not s.enabled:continue
  if s.baseAssetId==quote and s.quoteAssetId==deposit:
   bid,ask=c.get_spot(s.symbolName);rate=ask
  elif s.baseAssetId==deposit and s.quoteAssetId==quote:
   bid,ask=c.get_spot(s.symbolName);rate=1/bid
  else:continue
  if not math.isfinite(rate) or rate<=0:raise ValueError('Invalid conversion quote')
  return rate
 raise ValueError('No verified quote-to-account conversion')

def sized_volume(balance,risk,entry,stop,info,conversion):
 if not all(math.isfinite(float(v)) and float(v)>0 for v in (balance,risk,entry,stop,conversion)):raise ValueError('Invalid sizing inputs')
 distance=abs(entry-stop)
 if not distance:raise ValueError('Zero stop distance')
 pip=sizing.pip_size(info['pip_position'])
 return sizing.volume_for_risk(balance,risk,distance/pip,sizing.pip_value_per_lot(info['pip_position'],info['lot_size'],conversion),info['lot_size'],info['min_volume'],info['step_volume'],info['max_volume'])

def chart_context(c,pair,now):
 from webapp.journal_replay import aggregate_replay
 rows=c.trendbar_rows(pair,'H1',now-timedelta(days=21),now)
 return {tf:aggregate_replay(rows,tf,pair,int(now.timestamp())) for tf in ('H1','H2','H4','D')}

def reconcile(c,uid,now):
 c.get_symbols()
 positions=c.get_positions();orders=c.get_orders()
 registry={r['client_id']:r for r in db.query('SELECT * FROM demo_execution_orders')}
 for p in positions:
  key=p.get('comment') or p.get('label');r=registry.get(key)
  if not r:continue
  plan=json.loads(r['plan']);pair=plan['pair']
  # Chart failure must not discard proof of a broker fill.
  charts={};error=None
  try:charts=chart_context(c,pair,now)
  except Exception as e:error=type(e).__name__
  snap=dict(pair=pair,side=p['side'],entry=p['price'],stop=plan['stop'],target=plan['target'],opened_at=datetime.fromtimestamp(p['open_time']/1000,timezone.utc).isoformat(),model=plan['model'],model_version=plan['model_version'],timeframe=plan['timeframe'],broker_position_id=str(p['position_id']),candles=charts,source_entry_id=plan['entry_id'],stop_reason=plan['stop_reason'],entry_reason='Kevin continuation/confirmed QM reaction; provisional model',price_basis='BID')
  capture(db,uid,{'id':c.account_id,'is_live':c.account_is_live},snap)
  state={'status':'OPEN','broker_stop':p['stop_loss'],'broker_target':p['take_profit'],'candles':charts,'chart_error':error,'checked_at':int(now.timestamp())}
  db.execute('INSERT INTO demo_review_state (user_id,broker_position_id,payload,updated_at) VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload),updated_at=VALUES(updated_at)',(uid,str(p['position_id']),json.dumps(state),int(now.timestamp())))
  db.execute('UPDATE demo_execution_orders SET state=%s,updated_at=%s WHERE client_id=%s',('FILLED',int(now.timestamp()),key))
 openids={str(p['position_id']) for p in positions}
 for r in db.query('SELECT broker_position_id,payload FROM demo_review_state WHERE user_id=%s',(uid,)):
  if r['broker_position_id'] not in openids:
   state=json.loads(r['payload'])
   if state.get('status')=='CLOSED':continue
   state.update(status='NOT_OPEN_REQUIRES_DEAL_RECONCILIATION',checked_at=int(now.timestamp()))
   db.execute('UPDATE demo_review_state SET payload=%s,updated_at=%s WHERE user_id=%s AND broker_position_id=%s',(json.dumps(state),int(now.timestamp()),uid,r['broker_position_id']))
 reconcile_deals(c,uid,now,registry)
 for order in orders:
  key=order.get('client_order_id')
  if key in registry:
   plan=json.loads(registry[key]['plan']);plan['broker_order_id']=order['order_id']
   db.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',('PENDING',json.dumps(plan),int(now.timestamp()),key))
 return positions,orders

def reconcile_deals(c,uid,now,registry):
 # Bounded history. A truncated broker response is not treated as complete proof.
 response=c.request(oa.ProtoOADealListReq(ctidTraderAccountId=c.account_id,fromTimestamp=int((now-timedelta(days=7)).timestamp()*1000),toTimestamp=int(now.timestamp()*1000),maxRows=1000))
 if getattr(response,'hasMore',False):print('Demo deal history truncated; reconciliation deferred');return
 deals=list(response.deal)
 account_digits=c.get_trader()['money_digits']
 def digits(obj):return obj.moneyDigits if obj.HasField('moneyDigits') else account_digits
 for record in registry.values():
  plan=json.loads(record['plan']);oid=plan.get('broker_order_id')
  opens=[d for d in deals if d.orderId==oid and not d.HasField('closePositionDetail') and d.filledVolume>0]
  if not opens:continue
  pid=opens[0].positionId
  closes=[d for d in deals if d.positionId==pid and d.HasField('closePositionDetail')]
  if not closes:continue
  volume=sum(d.filledVolume for d in opens)
  if sum(d.closePositionDetail.closedVolume for d in closes)<volume:continue
  fill=sum(d.executionPrice*d.filledVolume for d in opens)/volume
  charts={}
  try:charts=chart_context(c,plan['pair'],now)
  except Exception:pass
  capture(db,uid,{'id':c.account_id,'is_live':False},dict(pair=plan['pair'],side=plan['side'],entry=fill,stop=plan['stop'],target=plan['target'],opened_at=datetime.fromtimestamp(min(d.executionTimestamp for d in opens)/1000,timezone.utc).isoformat(),model=plan['model'],model_version=plan['model_version'],timeframe=plan['timeframe'],broker_position_id=str(pid),candles=charts,source_entry_id=plan['entry_id'],stop_reason=plan['stop_reason']))
  gross=sum(d.closePositionDetail.grossProfit/(10**digits(d.closePositionDetail)) for d in closes)
  state=dict(status='CLOSED',checked_at=int(now.timestamp()),gross_pnl=gross,closed_at=max(d.executionTimestamp for d in closes)//1000,candles=charts,\n             close_deals=[{'id':d.dealId,'price':d.executionPrice,'volume':d.closePositionDetail.closedVolume,'commission':d.commission/(10**digits(d))} for d in closes],\n             deals=[{'id':d.dealId,'price':d.executionPrice,'volume':d.filledVolume,'commission':d.commission/(10**digits(d))} for d in opens+closes])
  db.execute('INSERT INTO demo_review_state (user_id,broker_position_id,payload,updated_at) VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload),updated_at=VALUES(updated_at)',(uid,str(pid),json.dumps(state),int(now.timestamp())))
  db.execute('UPDATE demo_execution_orders SET state=%s,updated_at=%s WHERE client_id=%s',('CLOSED',int(now.timestamp()),record['client_id']))


def run(enable=False):
 from . import recovery
 if recovery.active():
  print("Database recovery: broker worker disabled",flush=True)
  return
 if kk_paper.PAPER_ONLY:
  print('KK paper rollout: broker worker disabled', flush=True)
  return
 for stmt in SCHEMA.split(';'):
  if stmt.strip():db.execute(stmt)
 db.execute(REGISTRY);db.execute(STATE)
 # Dedicated advisory lock is held for the entire broker operation.
 lock=db.connect()
 try:
  with lock.cursor() as cur:
   cur.execute("SELECT GET_LOCK('slk-owner-demo-execution',0) AS acquired")
   if cur.fetchone()['acquired']!=1:print('Demo worker already running');return
  with CTraderClient(env='demo') as c:
   t=c.get_trader()
   if c.account_is_live is not False or str(t['login'])!='10124283':raise ValueError('Expected demo account not verified')
   risk,maximum=config();now=datetime.now(timezone.utc);uid=tenancy.owner_id()
   if enable:
    if not db.get_setting('demo_enabled_at'):db.set_setting('demo_enabled_at',now.isoformat())
    db.set_setting('demo_execution_enabled','on');db.set_setting('demo_max_open',str(maximum))
   positions,orders=reconcile(c,uid,now)
   print(json.dumps({'demo_verified':True,'risk_pct':risk,'max_open':maximum,'open':len(positions),'pending':len(orders),'enabled':db.get_setting('demo_execution_enabled')=='on'}))
   if db.get_setting('demo_execution_enabled')!='on' or db.get_setting('kill_switch','off')!='off':return
   if not db.get_setting('demo_policy_ready_at'):print('Demo awaiting first scan with structural-stop policy');return
   if len(positions)+len(orders)>=maximum:return
   # An uncertain send blocks new exposure until reconciled; never guess it failed.
   if db.query("SELECT client_id FROM demo_execution_orders WHERE state='SUBMITTING' LIMIT 1"):return
   enabled=datetime.fromisoformat(db.get_setting('demo_enabled_at')).astimezone(timezone.utc).replace(tzinfo=None)
   rows=db.query("SELECT * FROM entries WHERE status='PENDING' AND created_at>=%s AND created_at>=UTC_TIMESTAMP()-INTERVAL 2 HOUR ORDER BY created_at,id",(enabled,))
   light=c.request(oa.ProtoOASymbolsListReq(ctidTraderAccountId=c.account_id)).symbol
   for row in rows:
    key='kkdemo-e'+str(row['id'])
    if db.query('SELECT client_id FROM demo_execution_orders WHERE client_id=%s',(key,)):continue
    bias=db.query("SELECT id FROM bias WHERE id=%s AND status='CONFIRMED' AND no_trade=0",(row['bias_id'],))
    if not bias:continue
    try:
     info=c.symbol(row['pair']);side=row['side'];entry=round(float(row['entry']),info['digits']);stop=round(float(row['stop']),info['digits']);target=round(float(row['tp2']),info['digits'])
     if not (stop<entry<target if side=='BUY' else target<entry<stop):continue
     bid,ask=c.get_spot(row['pair'])
     if not (entry<ask if side=='BUY' else entry>bid):continue # Never chase a missed limit.
     symbol=next(s for s in light if s.symbolId==info['symbol_id'])
     conversion=quote_conversion(c,light,symbol.quoteAssetId,t['deposit_asset_id'])
     volume=sized_volume(t['balance'],risk,entry,stop,info,conversion)
     if volume<=0:print('Demo skipped: below broker minimum volume');continue
    except Exception as e:print('Demo candidate unavailable:',row['pair'],type(e).__name__);continue
    plan=dict(entry_id=row['id'],pair=row['pair'],side=side,entry=entry,stop=stop,target=target,timeframe=row['tf'],model=row['model'],model_version=os.environ.get('GITHUB_SHA','unknown'),stop_reason='Trigger formation wick extreme plus configured buffer; no 20-pip cutoff',volume=volume,risk_pct=risk)
    db.execute('INSERT INTO demo_execution_orders (client_id,entry_id,pair,state,plan,updated_at) VALUES (%s,%s,%s,%s,%s,%s)',(key,row['id'],row['pair'],'SUBMITTING',json.dumps(plan),int(now.timestamp())))
    try:
     result=c.place_limit_order(row['pair'],side,volume,entry,stop_loss=stop,take_profit=target,client_order_id=key,label='KK DEMO REVIEW',allow_live=False,expiry=now+timedelta(hours=2))
     plan['broker_order_id']=result.get('order_id')
     db.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',(result['status'],json.dumps(plan),int(time.time()),key))
     print('Demo order broker acknowledged:',result['status'])
    except Exception as e:
     print('Demo submission uncertain; automatic retry blocked:',type(e).__name__)
    break
 finally:
  try:
   with lock.cursor() as cur:cur.execute("SELECT RELEASE_LOCK('slk-owner-demo-execution')")
  finally:lock.close()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--enable',action='store_true');a=p.parse_args();run(a.enable)
