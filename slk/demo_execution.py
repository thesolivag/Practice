"""Owner-only cTrader DEMO limit execution and review reconciliation.

Every submission is claimed durably before sending. Unknown submission results
are never retried automatically. Broker demo identity is checked on every run.
"""
import argparse,hashlib,json,math,os,time
from datetime import datetime,timedelta,timezone
from slk import db,tenancy,kk_paper
from ctrader.client import CTraderClient,CTraderError,TradingRefused
from ctrader import sizing
from ctrader.framing import oa,model
from webapp.demo_review import SCHEMA,capture

REGISTRY='''CREATE TABLE IF NOT EXISTS demo_execution_orders (
 client_id VARCHAR(64) PRIMARY KEY, entry_id BIGINT NOT NULL, pair VARCHAR(32) NOT NULL,
 state VARCHAR(32) NOT NULL, plan LONGTEXT NOT NULL, updated_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'''
STATE='''CREATE TABLE IF NOT EXISTS demo_account_review_state (
 user_id BIGINT NOT NULL, account_id VARCHAR(64) NOT NULL, broker_position_id VARCHAR(64) NOT NULL,
 payload LONGTEXT NOT NULL, updated_at BIGINT NOT NULL,
 PRIMARY KEY(user_id,account_id,broker_position_id)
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
 registry={r['client_id']:r for r in db.query('SELECT * FROM demo_execution_orders') if str(json.loads(r['plan']).get('account_id'))==str(c.account_id)}
 reconcile_order_history(c,registry,positions,orders,now)
 for p in positions:
  key=p.get('comment') or p.get('label');r=registry.get(key)
  if not r:continue
  plan=json.loads(r['plan']);pair=plan['pair']
  # Chart failure must not discard proof of a broker fill.
  charts={};error=None
  try:charts=chart_context(c,pair,now)
  except Exception as e:error=type(e).__name__
  snap=dict(pair=pair,side=p['side'],entry=p['price'],stop=plan['stop'],target=plan['target'],opened_at=datetime.fromtimestamp(p['open_time']/1000,timezone.utc).isoformat(),model=plan['model'],strategy_account=plan.get('route'),model_version=plan['model_version'],timeframe=plan['timeframe'],broker_position_id=str(p['position_id']),candles=charts,source_entry_id=plan['entry_id'],price_tick=plan.get('price_tick'),stop_reason=plan['stop_reason'],entry_reason='Kevin continuation/confirmed QM reaction; provisional model',price_basis='BID')
  capture(db,uid,{'id':c.account_id,'is_live':c.account_is_live},snap)
  state={'status':'OPEN','broker_stop':p['stop_loss'],'broker_target':p['take_profit'],'candles':charts,'chart_error':error,'checked_at':int(now.timestamp())}
  db.execute('INSERT INTO demo_account_review_state (user_id,account_id,broker_position_id,payload,updated_at) VALUES (%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload),updated_at=VALUES(updated_at)',(uid,str(c.account_id),str(p['position_id']),json.dumps(state),int(now.timestamp())))
  db.execute('UPDATE demo_execution_orders SET state=%s,updated_at=%s WHERE client_id=%s',('FILLED',int(now.timestamp()),key))
 openids={str(p['position_id']) for p in positions}
 for r in db.query('SELECT broker_position_id,payload FROM demo_account_review_state WHERE user_id=%s AND account_id=%s',(uid,str(c.account_id))):
  if r['broker_position_id'] not in openids:
   state=json.loads(r['payload'])
   if state.get('status')=='CLOSED':continue
   state.update(status='NOT_OPEN_REQUIRES_DEAL_RECONCILIATION',checked_at=int(now.timestamp()))
   db.execute('UPDATE demo_account_review_state SET payload=%s,updated_at=%s WHERE user_id=%s AND account_id=%s AND broker_position_id=%s',(json.dumps(state),int(now.timestamp()),uid,str(c.account_id),r['broker_position_id']))
 reconcile_deals(c,uid,now,registry)
 for order in orders:
  key=order.get('client_order_id')
  if key in registry:
   plan=json.loads(registry[key]['plan']);plan['broker_order_id']=order['order_id']
   db.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',('PENDING',json.dumps(plan),int(now.timestamp()),key))
 return positions,orders


def reconcile_order_history(c,registry,positions,orders,now):
 """Broker history proves terminal states; an absent response stays uncertain."""
 tracked={k:r for k,r in registry.items() if json.loads(r['plan']).get('source_id')}
 if not tracked:return
 for order in list(orders):
  key=order.get('client_order_id');record=tracked.get(key)
  if not record:continue
  plan=json.loads(record['plan'])
  if plan.get('route')=='bishop_standalone' and not plan.get('bishop_episode'):
   # Only broker-confirmed pending orders enter this loop. Filled positions
   # are preserved; the replaced model cannot leave old limits executable.
   result=c.cancel_order(order['order_id'],allow_live=False)
   if result.get('status')=='ORDER_CANCELLED':
    plan['cancellation_reason']='BISHOP_LEGACY_PENDING_REPLACED_BY_EPISODE_MODEL'
    encoded=json.dumps(plan)
    db.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',
               ('CANCELLED',encoded,int(now.timestamp()),key))
    record.update(state='CANCELLED',plan=encoded)
    orders.remove(order)
   continue
  if plan.get('route')=='kk':
   source=db.query('SELECT status FROM entries WHERE id=%s',(plan['entry_id'],))
  else:
   source=db.query('SELECT status FROM bishop_app_entries WHERE user_id=%s AND signal_id=%s',
                   (tenancy.owner_id(),plan['entry_id']))
  if not source or source[0]['status'] not in ('PENDING','TRIGGERED'):
   result=c.cancel_order(order['order_id'],allow_live=False)
   if result.get('status')=='ORDER_CANCELLED':
    db.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',
               ('CANCELLED',record['plan'],int(now.timestamp()),key))
    orders.remove(order)
 history=c.request(oa.ProtoOAOrderListReq(ctidTraderAccountId=c.account_id,
      fromTimestamp=int((now-timedelta(days=7)).timestamp()*1000),toTimestamp=int(now.timestamp()*1000)))
 if getattr(history,'hasMore',False):return
 terminal={'ORDER_STATUS_FILLED':'FILLED','ORDER_STATUS_CANCELLED':'CANCELLED',
           'ORDER_STATUS_EXPIRED':'EXPIRED','ORDER_STATUS_REJECTED':'REJECTED'}
 for order in history.order:
  key=order.clientOrderId or order.tradeData.comment
  if key not in tracked:continue
  state=terminal.get(model.ProtoOAOrderStatus.Name(order.orderStatus))
  if not state:continue
  record=tracked[key]
  if record['state']=='CLOSED':continue
  plan=json.loads(record['plan']);plan['broker_order_id']=order.orderId
  encoded=json.dumps(plan);record.update(plan=encoded,state=state)
  db.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',
             (state,encoded,int(now.timestamp()),key))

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
  capture(db,uid,{'id':c.account_id,'is_live':False},dict(pair=plan['pair'],side=plan['side'],entry=fill,stop=plan['stop'],target=plan['target'],opened_at=datetime.fromtimestamp(min(d.executionTimestamp for d in opens)/1000,timezone.utc).isoformat(),model=plan['model'],strategy_account=plan.get('route'),model_version=plan['model_version'],timeframe=plan['timeframe'],broker_position_id=str(pid),candles=charts,source_entry_id=plan['entry_id'],price_tick=plan.get('price_tick'),stop_reason=plan['stop_reason']))
  gross=sum(d.closePositionDetail.grossProfit/(10**digits(d.closePositionDetail)) for d in closes)
  state=dict(status='CLOSED',checked_at=int(now.timestamp()),gross_pnl=gross,closed_at=max(d.executionTimestamp for d in closes)//1000,candles=charts,
             close_deals=[{'id':d.dealId,'price':d.executionPrice,'volume':d.closePositionDetail.closedVolume,'commission':d.commission/(10**digits(d))} for d in closes],
             deals=[{'id':d.dealId,'price':d.executionPrice,'volume':d.filledVolume,'commission':d.commission/(10**digits(d))} for d in opens+closes])
  db.execute('INSERT INTO demo_account_review_state (user_id,account_id,broker_position_id,payload,updated_at) VALUES (%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload),updated_at=VALUES(updated_at)',(uid,str(c.account_id),str(pid),json.dumps(state),int(now.timestamp())))
  db.execute('UPDATE demo_execution_orders SET state=%s,updated_at=%s WHERE client_id=%s',('CLOSED',int(now.timestamp()),record['client_id']))


ROUTES = {
 'kk': 'CTRADER_KK_ACCOUNT_ID',
 'bishop_standalone': 'CTRADER_BISHOP_STANDALONE_ACCOUNT_ID',
 'bishop_aligned': 'CTRADER_BISHOP_ALIGNED_ACCOUNT_ID',
}
ROUTE_KEY = 'demo_strategy_accounts_v1'


def order_limit(config):
 """None explicitly allows concurrent signals; missing legacy settings stay capped."""
 value=config.get('max_open',1)
 if value is None:return None
 try:maximum=int(value)
 except (TypeError,ValueError,OverflowError):raise ValueError('Invalid demo exposure limit')
 if isinstance(value,bool) or not 1<=maximum<=10 or float(value)!=maximum:raise ValueError('Invalid demo exposure limit')
 return maximum


def account_routes():
 raw=db.get_setting(ROUTE_KEY)
 if not raw:return {}
 routes=json.loads(raw)
 if set(routes)!=set(ROUTES):raise ValueError('Complete three-account demo registry required')
 ids=[]
 for route,value in routes.items():
  if not isinstance(value,dict) or not str(value.get('account_id','')).isdigit():raise ValueError('Invalid demo account registry')
  if float(value.get('risk_pct',0))!=1.0:raise ValueError('Demo risk must be 1 percent')
  if not value.get('enabled_at'):raise ValueError('Demo activation time required')
  order_limit(value)
  ids.append(str(value['account_id']))
 if len(set(ids))!=len(ids):raise ValueError('Each strategy requires its own demo account')
 return routes


def configure_accounts():
 """Validate all three IDs first, then atomically persist routes. Opens no orders."""
 from ctrader.tokens import default_settings,_oauth_lock
 settings=default_settings(strict=True)
 routes={};seen=set();now=datetime.now(timezone.utc).isoformat()
 for route,key in ROUTES.items():
  configured=os.environ.get(key,'').strip()
  if not configured or not configured.isdigit():raise ValueError('Missing or invalid '+key)
  with CTraderClient(env='demo',account_id=configured,settings=settings) as c:
   trader=c.get_trader()
   if c.account_is_live is not False:raise ValueError('Demo account required')
   ident=str(c.account_id)
   if ident in seen:raise ValueError('Three distinct demo accounts required')
   seen.add(ident)
   routes[route]={'account_id':ident,'login':str(trader['login']),'risk_pct':1.0,'max_open':None,'enabled_at':now}
 old=account_routes()
 for route,value in routes.items():
  if str(old.get(route,{}).get('account_id'))==value['account_id']:
   value['enabled_at']=old[route]['enabled_at']
   value['max_open']=old[route].get('max_open',1)
 with _oauth_lock(settings) as conn:
  try:
   conn.begin()
   with conn.cursor() as cur:
    for key,value in ((ROUTE_KEY,json.dumps(routes)),('demo_execution_enabled','on')):
     cur.execute('INSERT INTO settings(k,v) VALUES(%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)',(key,value))
   conn.commit()
  except Exception:conn.rollback();raise
 print(json.dumps({'configured':list(routes),'risk_pct_each':1.0,'orders_submitted':0}),flush=True)
 return routes



def activation_allowed(values):
 """Recovery completion and demo-only account configuration are mandatory."""
 if values.get('recovery_pending')!='off':raise ValueError('Recovery is not complete')
 if values.get('auto_trade','off')!='off':raise ValueError('General automatic trading must remain off')
 drake=json.loads(values.get('drake_accounts') or '{}')
 if not drake or any(a.get('env')!='demo' or a.get('live_ok') for a in drake.values()):
  raise ValueError('All restored Drake accounts must be demo only')


def activate_demo():
 """Release the migration stop after explicit verified demo configuration. Sends no orders."""
 from . import recovery
 from ctrader.tokens import default_settings,_oauth_lock
 if recovery.active():raise ValueError('Database recovery is active')
 routes=account_routes()
 if not routes:raise ValueError('Demo accounts must be configured')
 for route,config in routes.items():
  with CTraderClient(env='demo',account_id=config['account_id']) as c:
   if c.account_is_live is not False or str(c.account_id)!=str(config['account_id']):
    raise ValueError('Configured demo identity not verified')
 settings=default_settings(strict=True)
 with _oauth_lock(settings) as conn:
  try:
   conn.begin()
   with conn.cursor() as cur:
    cur.execute("SELECT k,v FROM settings WHERE k IN (%s,%s,%s,%s) FOR UPDATE",('recovery_pending','auto_trade','drake_accounts',ROUTE_KEY))
    values={r['k']:r['v'] for r in cur.fetchall()}
    activation_allowed(values)
    if json.loads(values.get(ROUTE_KEY) or '{}')!=routes:raise ValueError('Demo configuration changed during verification')
    for key,value in (('kill_switch','off'),('demo_execution_enabled','on'),('demo_activation_at',datetime.now(timezone.utc).isoformat())):
     cur.execute('INSERT INTO settings(k,v) VALUES(%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)',(key,value))
   conn.commit()
  except Exception:conn.rollback();raise
 print(json.dumps({'demo_enabled':True,'kill_switch':'off','general_auto_trade':'off','orders_submitted':0}),flush=True)


def candidates(route,config,now,uid):
 """Only new, still-pending signals after this account's activation may be submitted."""
 start=datetime.fromisoformat(config['enabled_at']).astimezone(timezone.utc)
 if route=='kk':
  rows=db.query("SELECT * FROM entries WHERE status='PENDING' AND created_at>=%s ORDER BY created_at,id LIMIT 100",(start.replace(tzinfo=None),))
  for row in rows:
   if not db.query("SELECT id FROM bias WHERE id=%s AND status='CONFIRMED' AND no_trade=0",(row['bias_id'],)):continue
   yield {**row,'source_id':'kk:'+str(row['id']),'source_entry_id':row['id']}
 else:
  from . import bishop_paper
  rows=db.query("SELECT signal_id,payload FROM bishop_app_entries WHERE user_id=%s AND status='PENDING' AND created_at>=%s ORDER BY created_at,signal_id LIMIT 100",(uid,int(start.timestamp())))
  mode='aligned' if route=='bishop_aligned' else 'standalone'
  for record in rows:
   raw=json.loads(record['payload'])
   if bishop_paper.notification_mode(raw)!=mode or bishop_paper.display_status(raw)!='PENDING':continue
   episode = None
   if route=='bishop_standalone':
    from bishop.v2.broker_admission import verified_episode
    episode=verified_episode(raw)
    if episode is None:continue
   row=bishop_paper.public_entry(raw)
   if not row['source'].startswith('ctrader:'):continue
   yield {**row,'source_id':'bishop:'+record['signal_id'],'source_entry_id':record['signal_id'],
          'bishop_episode':episode}


def client_key(route,account_id,source_id):
 return 'slkd-'+hashlib.sha256((route+':'+str(account_id)+':'+source_id).encode()).hexdigest()[:40]


def submit_candidates(c,route,config,positions,orders,now,uid):
 maximum=order_limit(config);exposure=len(positions)+len(orders)
 if maximum is not None and exposure>=maximum:
  print(route+': account order cap reached ('+str(exposure)+'/'+str(maximum)+')',flush=True);return
 pending=db.query("SELECT plan FROM demo_execution_orders WHERE state='SUBMITTING'")
 if any(str(json.loads(r['plan']).get('account_id'))==str(c.account_id) for r in pending):
  print(route+': uncertain earlier submission blocks new exposure',flush=True);return
 if route=='kk' and not db.get_setting('demo_policy_ready_at'):
  print(route+': awaiting structural-stop scan',flush=True);return
 trader=c.get_trader()
 light=c.request(oa.ProtoOASymbolsListReq(ctidTraderAccountId=c.account_id)).symbol
 legacy_pairs=set()
 if route=='bishop_standalone':
  for record in db.query('SELECT state,plan FROM demo_execution_orders'):
   prior=json.loads(record['plan'])
   if (str(prior.get('account_id'))==str(c.account_id) and prior.get('route')==route
       and not prior.get('bishop_episode') and record['state'] not in ('CLOSED','CANCELLED','REJECTED','EXPIRED')):
    legacy_pairs.add(prior['pair'])
 for row in candidates(route,config,now,uid):
  if maximum is not None and exposure>=maximum:return
  from . import instruments
  if instruments.is_deriv(row['pair']):continue
  episode=row.get('bishop_episode') if route=='bishop_standalone' else None
  if route=='bishop_standalone' and (not episode or row['pair'] in legacy_pairs):
   print(route+': missing episode proof or earlier exposure requires review',flush=True);continue
  key=client_key(route,c.account_id,'episode:'+episode['id'] if episode else row['source_id'])
  if db.query('SELECT client_id FROM demo_execution_orders WHERE client_id=%s',(key,)):continue
  try:
   info=c.symbol(row['pair']);side=row['side']
   entry=round(float(row['entry']),info['digits']);stop=round(float(row['stop']),info['digits']);target=round(float(row['tp2']),info['digits'])
   if side not in ('BUY','SELL') or not all(math.isfinite(v) and v>0 for v in (entry,stop,target)):continue
   if not (stop<entry<target if side=='BUY' else target<entry<stop):continue
   bid,ask=c.get_spot(row['pair'])
   if not (entry<ask if side=='BUY' else entry>bid):continue
   if route=='bishop_standalone' and (bid>=target if side=='BUY' else bid<=target):continue
   symbol=next(s for s in light if s.symbolId==info['symbol_id'])
   conversion=quote_conversion(c,light,symbol.quoteAssetId,trader['deposit_asset_id'])
   volume=sized_volume(trader['balance'],config['risk_pct'],entry,stop,info,conversion)
   if volume<=0:continue
   commission=None
   if route=='bishop_standalone':
    from bishop.v2.broker_admission import commission_rate,commission_qualified_volume,objective_with_tick_tail
    # Match symbols using their immutable position snapshot, not another market's fee.
    evidence=db.query('SELECT s.payload,t.snapshot FROM demo_account_review_state s JOIN demo_review_trades t ON t.account_id=s.account_id AND t.broker_position_id=s.broker_position_id AND t.user_id=s.user_id WHERE s.account_id=%s ORDER BY s.updated_at DESC LIMIT 100',(str(c.account_id),))
    states=[json.loads(r['payload']) for r in evidence if json.loads(r['snapshot']).get('pair')==row['pair']]
    rate=commission_rate(states,now.timestamp())
    volume=commission_qualified_volume(trader['balance'],config['risk_pct'],entry,stop,target,conversion,
                                     volume,info['min_volume'],info['step_volume'],rate)
    if volume<=0:
     print(route+': commission evidence missing or net reward/risk admission failed',flush=True);continue
    published=datetime.fromisoformat(row['created_at']).astimezone(timezone.utc)
    admission_at=datetime.now(timezone.utc)
    history=c.trendbar_rows(row['pair'],'M1',published,admission_at)
    tail=max(published.timestamp(),int(admission_at.timestamp()//60)*60)
    ticks=c.request(oa.ProtoOAGetTickDataReq(ctidTraderAccountId=c.account_id,
        symbolId=info['symbol_id'],type=model.ProtoOAQuoteType.Value('BID'),
        fromTimestamp=int(tail*1000),toTimestamp=int(admission_at.timestamp()*1000)))
    if not objective_with_tick_tail(history,[(t.timestamp,t.tick) for t in ticks.tickData],
            bool(ticks.hasMore),side,target,published.timestamp(),admission_at.timestamp()):
     print(route+': first objective delivered or admission history incomplete',flush=True);continue
    commission=dict(policy='observed_same_account_pair_roundtrip_v1',per_volume_unit=rate,
                    estimated_roundtrip=rate*volume,observed_at=now.isoformat(),quote_spread=ask-bid)
  except Exception as exc:
   print(route+': candidate unavailable ('+type(exc).__name__+')',flush=True);continue
  plan=dict(entry_id=row['source_entry_id'],source_id=row['source_id'],route=route,account_id=str(c.account_id),pair=row['pair'],side=side,entry=entry,stop=stop,target=target,timeframe=row['tf'],model=row['model'],model_version=os.environ.get('GITHUB_SHA','unknown'),stop_reason='Frozen source signal stop',price_tick=10.0**-info['digits'],volume=volume,risk_pct=config['risk_pct'])
  if episode:
   plan.update(bishop_episode=episode,commission_estimate=commission)
  # Persist before send. Any ambiguous result remains blocked until reconciled.
  db.execute('INSERT INTO demo_execution_orders (client_id,entry_id,pair,state,plan,updated_at) VALUES (%s,%s,%s,%s,%s,%s)',(key,row['source_entry_id'] if route=='kk' else 0,row['pair'],'SUBMITTING',json.dumps(plan),int(now.timestamp())))
  try:
   result=c.place_limit_order(row['pair'],side,volume,entry,stop_loss=stop,take_profit=target,client_order_id=key,label='SLK '+route,allow_live=False)
   plan['broker_order_id']=result.get('order_id')
   db.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',(result['status'],json.dumps(plan),int(time.time()),key))
   print(route+': broker acknowledged '+result['status'],flush=True)
   exposure+=1
  except Exception as exc:
   if definite_rejection(exc):
    plan['rejection']=rejection_code(exc)
    db.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',('REJECTED',json.dumps(plan),int(time.time()),key))
    print(route+': broker submission rejected ('+plan['rejection']+')',flush=True)
   else:
    print(route+': submission uncertain; automatic retry blocked ('+type(exc).__name__+')',flush=True)
    return


def rejection_code(exc):
 if isinstance(exc,TradingRefused):return 'LOCAL_TRADING_GUARD'
 if 'TRADE permission required' in str(exc):return 'TRADE_PERMISSION_REQUIRED'
 return str(getattr(exc,'code','ORDER_REJECTED'))


def definite_rejection(exc):
 """An explicit refusal is different from losing the response after submitting."""
 if isinstance(exc,TradingRefused):return True
 if not isinstance(exc,CTraderError):return False
 if 'TRADE permission required' in str(exc):return True
 return str(exc.code) in {'ORDER_REJECTED','TRADING_BAD_VOLUME','TRADING_BAD_STOPS',
     'TRADING_BAD_PRICES','TRADING_BAD_EXPIRATION_DATE','TRADING_DISABLED',
     'TRADING_NOT_ALLOWED','NOT_ENOUGH_MONEY','MAX_EXPOSURE_REACHED',
     'CH_ACCESS_TOKEN_INVALID','ACCOUNT_NOT_AUTHORIZED','OA_AUTH_TOKEN_EXPIRED'}


def run(enable=False,check_only=False):
 from . import recovery
 if recovery.active():
  print('Database recovery: broker worker disabled',flush=True);return
 # The original rollout remains paper-only unless an explicit account registry is installed.
 routes=account_routes()
 if not routes:
  print('Demo accounts are not configured; broker worker disabled',flush=True);return
 for stmt in SCHEMA.split(';'):
  if stmt.strip():db.execute(stmt)
 db.execute(REGISTRY);db.execute(STATE)
 lock=db.connect()
 try:
  with lock.cursor() as cur:
   cur.execute("SELECT GET_LOCK('slk-owner-demo-execution',0) AS acquired")
   if cur.fetchone()['acquired']!=1:return
  failures=[]
  for route,config in routes.items():
   try:
    with CTraderClient(env='demo',account_id=config['account_id']) as c:
     if c.account_is_live is not False or str(c.account_id)!=str(config['account_id']):raise ValueError('Configured demo identity not verified')
     positions,orders=reconcile(c,tenancy.owner_id(),datetime.now(timezone.utc))
     print(json.dumps({'strategy_account':route,'demo_verified':True,'risk_pct':config['risk_pct'],'open':len(positions),'pending':len(orders)}),flush=True)
     if check_only:continue
     if db.get_setting('demo_execution_enabled')!='on' or db.get_setting('kill_switch','off')!='off':continue
     submit_candidates(c,route,config,positions,orders,datetime.now(timezone.utc),tenancy.owner_id())
   except Exception as exc:
    print(route+': worker failed ('+type(exc).__name__+')',flush=True);failures.append(route)
  if failures:raise RuntimeError('Demo routes failed: '+', '.join(failures))
 finally:
  try:
   with lock.cursor() as cur:cur.execute("SELECT RELEASE_LOCK('slk-owner-demo-execution')")
  finally:lock.close()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--configure',action='store_true');p.add_argument('--activate',action='store_true');p.add_argument('--enable',action='store_true');p.add_argument('--check-only',action='store_true');a=p.parse_args()
 if a.configure:configure_accounts()
 elif a.activate:activate_demo()
 else:run(a.enable,check_only=a.check_only)

