"""Demo execution evidence and append-only human reviews. Never sends broker orders."""
import json, math, time
from fastapi import APIRouter, Body, Depends, HTTPException

SCHEMA = '''CREATE TABLE IF NOT EXISTS demo_review_trades (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT NOT NULL,
 account_id VARCHAR(64) NOT NULL,
 broker_position_id VARCHAR(64) NOT NULL,
 snapshot LONGTEXT NOT NULL,
 created_at BIGINT NOT NULL,
 UNIQUE KEY demo_review_identity(user_id,account_id,broker_position_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS demo_trade_reviews (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT NOT NULL,
 trade_id BIGINT NOT NULL,
 payload TEXT NOT NULL,
 created_at BIGINT NOT NULL,
 KEY demo_review_owner(user_id,trade_id,id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;'''


SCHEMA += '''
CREATE TABLE IF NOT EXISTS demo_review_state (user_id BIGINT NOT NULL, broker_position_id VARCHAR(64) NOT NULL, payload LONGTEXT NOT NULL, updated_at BIGINT NOT NULL, PRIMARY KEY(user_id,broker_position_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;'''

SCHEMA += '''CREATE TABLE IF NOT EXISTS demo_account_review_state (user_id BIGINT NOT NULL, account_id VARCHAR(64) NOT NULL, broker_position_id VARCHAR(64) NOT NULL, payload LONGTEXT NOT NULL, updated_at BIGINT NOT NULL, PRIMARY KEY(user_id,account_id,broker_position_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;'''


def execution_orders(db, uid):
    from slk import tenancy
    from slk.trading_session import started_at,setting
    if int(uid) != tenancy.owner_id():
        return {'available': False, 'orders': [], 'accounts': [], 'session_started_at': None}
    since=started_at(db)
    routes=json.loads(setting(db,'demo_strategy_accounts_v1','{}') or '{}')
    rows=db.query('SELECT client_id,pair,state,plan,updated_at FROM demo_execution_orders ORDER BY updated_at DESC LIMIT 200')
    orders=[]
    for row in rows:
        if not isinstance(row.get('plan'),str):continue
        plan=json.loads(row['plan'])
        if row['updated_at']<since or plan.get('session_reset_at'):continue
        orders.append(dict(client_id=row['client_id'],pair=row['pair'],status=row['state'],
            route=plan.get('route'),source_id=plan.get('source_id'),order_id=plan.get('broker_order_id'),
            side=plan.get('side'),entry=plan.get('entry'),stop=plan.get('stop'),target=plan.get('target'),
            rejection=plan.get('rejection'),checked_at=row['updated_at']))
    return {'available':True,'orders':orders,'session_started_at':since or None,
        'accounts':[{'route':k,'login':v.get('login'),'risk_pct':v.get('risk_pct'),'max_open':v.get('max_open',1)} for k,v in routes.items()]}


def attach_execution(db,uid,rows):
    orders=execution_orders(db,uid)['orders']
    by_source={(o['route'],o['source_id']):o for o in orders}
    for row in rows:
        route='kk' if row.get('strategy')!='bishop' else 'bishop_'+row.get('bishop_mode','aligned')
        source='kk:'+str(row['id']) if route=='kk' else row['id']
        proof=by_source.get((route,source))
        row['broker_status']=proof['status'] if proof else 'NOT_SUBMITTED'
        row['broker_order_id']=proof.get('order_id') if proof else None
        row['broker_checked_at']=proof.get('checked_at') if proof else None
        row['broker_note']=('Deriv simulation · cannot execute on IC Markets' if row.get('source','').startswith('deriv:')
                            else 'cTrader order #'+str(proof['order_id']) if proof and proof.get('order_id')
                            else 'Paper fill only · no cTrader order recorded for this signal' if row.get('status')=='TRIGGERED'
                            else 'No cTrader order submitted')
    return rows

def clean_review(body):
    allowed={'notes','verdict','proposed_entry','proposed_stop','proposed_target'}
    if set(body)-allowed: raise HTTPException(422,'Unknown review field')
    notes=body.get('notes','')
    if not isinstance(notes,str) or len(notes)>4000: raise HTTPException(422,'Notes must be text, at most 4000 characters')
    verdict=body.get('verdict','uncertain')
    if verdict not in ('correct','incorrect','uncertain'): raise HTTPException(422,'Invalid verdict')
    result={'notes':notes,'verdict':verdict}
    for key in ('proposed_entry','proposed_stop','proposed_target'):
        value=body.get(key)
        if value is not None and (isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<value<1e12):
            raise HTTPException(422,'Proposed prices must be positive finite numbers')
        result[key]=value
    return result


def capture(db,uid,account,snapshot):
    """Trusted execution/reconciliation adapter only; never called from a public API.
    Caller must obtain account.is_live from authenticated broker account metadata.
    Snapshot freezes original fill/SL/TP and strategy revision. Repeats do not overwrite.
    """
    if account.get('is_live') is not False: raise ValueError('Broker-verified demo account required')
    required=('pair','side','entry','stop','target','opened_at','model','model_version','timeframe','broker_position_id')
    if any(snapshot.get(k) is None for k in required): raise ValueError('Incomplete execution evidence')
    if snapshot['side'] not in ('BUY','SELL'): raise ValueError('Invalid side')
    for k in ('entry','stop','target'):
        v=snapshot[k]
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0: raise ValueError('Invalid execution price')
    if not account.get('id'): raise ValueError('Missing account identity')
    payload={k:snapshot[k] for k in required}
    payload['status']='EXECUTION_SNAPSHOT'
    payload['environment']='demo'
    payload['account_id']=str(account['id'])
    for k in ('stop_reason','stop_candle_time','entry_reason','source_entry_id','candles','price_basis','strategy_account','price_tick'):
        if k in snapshot: payload[k]=snapshot[k]
    encoded=json.dumps(payload,allow_nan=False)
    if len(encoded.encode())>1000000: raise ValueError('Execution snapshot too large')
    return db.execute('INSERT IGNORE INTO demo_review_trades (user_id,account_id,broker_position_id,snapshot,created_at) VALUES (%s,%s,%s,%s,%s)',
        (uid,str(account['id']),str(snapshot['broker_position_id']),encoded,int(time.time())))



def classify_demo_outcome(snapshot,state):
    """Only label broker exits that clearly match the frozen TP or SL.

    Manual closes, partial/mixed exits, and missing deal evidence stay unresolved.
    Price tolerance is 0.05% to allow small broker execution differences.
    """
    if not state or state.get('status')!='CLOSED':return 'OPEN' if state and state.get('status')=='OPEN' else 'UNKNOWN'
    closes=state.get('close_deals')
    if not isinstance(closes,list) or not closes:return 'UNKNOWN'
    prices=[]
    for close in closes:
        value=close.get('price') if isinstance(close,dict) else None
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:return 'UNKNOWN'
        prices.append(value)
    def matches(level):
        tick=snapshot.get('price_tick')
        tolerance=float(tick)*1.5 if isinstance(tick,(int,float)) and tick>0 else max(abs(level)*0.0005,1e-8)
        return all(abs(price-level)<=tolerance for price in prices)
    tp=matches(float(snapshot['target']));sl=matches(float(snapshot['stop']))
    if tp and sl:return 'UNKNOWN'
    if tp:return 'TP'
    if sl:return 'SL'
    return 'OTHER'

def register_routes(app,require_user,db):
    router=APIRouter()
    @router.get('/api/demo-review/orders')
    def order_listing(user=Depends(require_user)):
        return execution_orders(db,user['id'])
    def trade(uid,ident):
        rows=db.query('SELECT id,snapshot,created_at FROM demo_review_trades WHERE user_id=%s AND id=%s',(uid,ident))
        if not rows: raise HTTPException(404,'Demo trade not found')
        row=rows[0]
        return {**json.loads(row['snapshot']),'id':row['id'],'recorded_at':row['created_at']}
    @router.get('/api/demo-review/trades')
    def listing(user=Depends(require_user)):
        rows=db.query('SELECT id,snapshot,created_at FROM demo_review_trades WHERE user_id=%s ORDER BY id DESC LIMIT 200',(user['id'],))
        states=db.query('SELECT account_id,broker_position_id,payload FROM demo_account_review_state WHERE user_id=%s',(user['id'],))
        by_position={(str(r['account_id']),str(r['broker_position_id'])):json.loads(r['payload']) for r in states}
        legacy={str(r['broker_position_id']):json.loads(r['payload']) for r in db.query('SELECT broker_position_id,payload FROM demo_review_state WHERE user_id=%s',(user['id'],))}
        settings=db.query("SELECT k,v FROM settings WHERE k IN ('demo_execution_enabled','demo_max_open','risk_pct','kill_switch','demo_strategy_accounts_v1')")
        execution={r['k']:r['v'] for r in settings}
        routes=json.loads(execution.pop('demo_strategy_accounts_v1','{}') or '{}')
        execution['strategy_accounts']={name:{'risk_pct':value['risk_pct'],'max_open':value.get('max_open',1)} for name,value in routes.items()}
        trades=[];summary={}
        for r in rows:
            item=json.loads(r['snapshot']);state=by_position.get((str(item.get('account_id','')),str(item['broker_position_id'])))
            if not item.get('account_id'):state=legacy.get(str(item['broker_position_id']))
            outcome=classify_demo_outcome(item,state);model=str(item.get('strategy_account') or 'legacy')+' / '+str(item.get('model') or 'unknown')
            counts=summary.setdefault(model,{'total':0,'tp':0,'sl':0,'other':0,'open':0,'unknown':0})
            counts['total']+=1;counts[{'TP':'tp','SL':'sl','OTHER':'other','OPEN':'open'}.get(outcome,'unknown')]+=1
            if state:item['latest']=state
            item.update(outcome=outcome,id=r['id'],recorded_at=r['created_at']);trades.append(item)
        return {'execution':execution,'trades':trades,'by_entry_type':summary,
                'notice':'Three strategy demo accounts at 1% risk per trade. TP/SL labels require closed broker deal prices to match the frozen target/stop; manual or unclear exits remain Other/Unknown.'}
    @router.get('/api/demo-review/trades/{ident}')
    def detail(ident:int,user=Depends(require_user)):
        original=trade(user['id'],ident)
        state=db.query('SELECT payload FROM demo_account_review_state WHERE user_id=%s AND account_id=%s AND broker_position_id=%s',(user['id'],str(original.get('account_id','')),str(original['broker_position_id'])))
        if not state and not original.get('account_id'):
            state=db.query('SELECT payload FROM demo_review_state WHERE user_id=%s AND broker_position_id=%s',(user['id'],str(original['broker_position_id'])))
        if state:
            original['latest']=json.loads(state[0]['payload'])
            original['outcome']=classify_demo_outcome(original,original['latest'])
        rows=db.query('SELECT id,payload,created_at FROM demo_trade_reviews WHERE user_id=%s AND trade_id=%s ORDER BY id',(user['id'],ident))
        return {'trade':original,'reviews':[{**json.loads(r['payload']),'id':r['id'],'created_at':r['created_at']} for r in rows]}
    @router.post('/api/demo-review/trades/{ident}/reviews')
    def save(ident:int,body:dict=Body(...),user=Depends(require_user)):
        trade(user['id'],ident)
        values=clean_review(body)
        db.execute('INSERT INTO demo_trade_reviews (user_id,trade_id,payload,created_at) VALUES (%s,%s,%s,%s)',
                   (user['id'],ident,json.dumps(values),int(time.time())))
        return {'saved':True,'broker_order_changed':False}
    app.include_router(router)
