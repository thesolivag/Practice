"""Archive owner paper tracking and start a fresh, broker-reconciled session."""
import hashlib,json,os,sys,time
from pathlib import Path
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from slk import db,tenancy,demo_execution as execution
from slk.jobs import feed_lock
from ctrader.client import CTraderClient
from ctrader.framing import oa

TABLES=('entries','bishop_app_entries','bishop_app_state','bishop_app_outbox',
        'bishop_rr_studies','bishop_flow_state','demo_execution_orders','demo_review_trades',
        'demo_account_review_state')


def main():
    if not list(Path('backup-output').glob('*.dump.gpg')):
        raise RuntimeError('A verified encrypted backup must exist before reset')
    if db.get_setting('recovery_pending','off')!='off':raise RuntimeError('Database recovery is active')
    if db.get_setting('trading_session_reset_release')=='sync-pwa-v1':
        print('This synchronized session has already been initialized; preserving it',flush=True)
        return
    uid=tenancy.owner_id();routes=execution.account_routes()
    if set(routes)!=set(execution.ROUTES):raise RuntimeError('All three demo routes must be configured')
    stamp=int(time.time());now=datetime.fromtimestamp(stamp,timezone.utc)
    reset_id=now.strftime('broker-sync-%Y%m%dT%H%M%SZ')
    with feed_lock(db,240) as acquired:
        if not acquired:raise RuntimeError('A scanner is still using the market feed')
        with feed_lock(db,60,name='slk-owner-demo-execution') as acquired:
            if not acquired:raise RuntimeError('Broker reconciliation is still active')
            registry=db.query('SELECT * FROM demo_execution_orders')
            absent=[]
            for route,config in routes.items():
                with CTraderClient(env='demo',account_id=config['account_id']) as c:
                    if c.account_is_live is not False or c.permission_scope!='SCOPE_TRADE':
                        raise RuntimeError('Verified demo trading permission required')
                    if c.get_positions() or c.get_orders():
                        raise RuntimeError('Broker exposure exists; preserve and reconcile it before resetting')
                    history=c.request(oa.ProtoOAOrderListReq(ctidTraderAccountId=c.account_id,
                        fromTimestamp=int((now-timedelta(days=7)).timestamp()*1000),toTimestamp=stamp*1000))
                    if getattr(history,'hasMore',False):raise RuntimeError('Broker history is incomplete')
                    for row in registry:
                        plan=json.loads(row['plan'])
                        if str(plan.get('account_id'))!=str(c.account_id) or row['state']!='SUBMITTING':continue
                        if not stamp-7*86400<=int(row['updated_at'])<=stamp-300:
                            raise RuntimeError('Uncertain submission is outside the verified history window')
                        if any(row['client_id'] in (o.clientOrderId,o.tradeData.comment) for o in history.order):
                            raise RuntimeError('Uncertain submission has broker evidence; reconcile it instead')
                        absent.append(row['client_id'])
                    print(json.dumps({'route':route,'demo_verified':True,'positions':0,'pending':0,'history_complete':True}),flush=True)
            conn=db.connect()
            counts={}
            try:
                conn.begin()
                with conn.cursor() as cur:
                    cur.execute('''CREATE TABLE IF NOT EXISTS trading_session_archives (
                        reset_id VARCHAR(64) NOT NULL,user_id BIGINT NOT NULL,source_table VARCHAR(64) NOT NULL,
                        payload LONGTEXT NOT NULL,sha256 VARCHAR(64) NOT NULL,created_at BIGINT NOT NULL,
                        PRIMARY KEY(reset_id,user_id,source_table))''')
                    existing=set(r['table_name'] for r in db.query("SELECT table_name FROM information_schema.tables WHERE table_schema='public'"))
                    for table in TABLES:
                        if table not in existing:continue
                        owned=table not in ('entries','demo_execution_orders')
                        cur.execute('SELECT * FROM '+table+(' WHERE user_id=%s' if owned else ''),(uid,) if owned else ())
                        rows=cur.fetchall();payload=json.dumps(rows,default=str,allow_nan=False)
                        counts[table]=len(rows)
                        cur.execute('INSERT INTO trading_session_archives(reset_id,user_id,source_table,payload,sha256,created_at) VALUES(%s,%s,%s,%s,%s,%s)',
                            (reset_id,uid,table,payload,hashlib.sha256(payload.encode()).hexdigest(),stamp))
                    # Preserve original rows/IDs to prevent historical setups being reissued.
                    cur.execute("UPDATE entries SET status='CANCELLED' WHERE status IN ('PENDING','TRIGGERED','TP1_HIT')")
                    cur.execute('DELETE FROM bishop_app_outbox WHERE user_id=%s AND sent_at IS NULL',(uid,))
                    cur.execute('UPDATE bishop_app_state SET activated_at=%s,checked_at=0,note=%s WHERE user_id=%s',
                        (stamp,'New broker-synchronized session; waiting for a completed setup',uid))
                    if 'bishop_flow_state' in existing:
                        cur.execute('UPDATE bishop_flow_state SET activated_at=%s,checked_at=0,payload=%s WHERE user_id=%s',
                            (stamp,json.dumps({'flows':[],'note':'New broker-synchronized session'}),uid))
                    for row in registry:
                        if row['client_id'] not in absent:continue
                        plan=json.loads(row['plan']);plan.update(session_reset_at=stamp,rejection='NO_BROKER_ORDER_IN_COMPLETE_HISTORY')
                        cur.execute('UPDATE demo_execution_orders SET state=%s,plan=%s,updated_at=%s WHERE client_id=%s',
                            ('NOT_SUBMITTED',json.dumps(plan),stamp,row['client_id']))
                    for value in routes.values():value['enabled_at']=now.isoformat()
                    values={'trading_session_started_at':str(stamp),'demo_activation_at':now.isoformat(),
                        'trading_session_reset_release':'sync-pwa-v1',
                        execution.ROUTE_KEY:json.dumps(routes),'bishop_web_bias_v1_since':str(stamp),
                        'bishop_standalone_v1_since':str(stamp),'trading_session_archive_id':reset_id}
                    for key,value in values.items():
                        cur.execute('INSERT INTO settings(k,v) VALUES(%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)',(key,value))
                conn.commit()
            except Exception:conn.rollback();raise
            finally:conn.close()
    print(json.dumps({'reset_id':reset_id,'started_at':now.isoformat(),'archived_rows':counts,
        'verified_unsubmitted_claims':len(absent),'accounts_or_preferences_deleted':0,'orders_submitted':0}),flush=True)


if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('Session reset stopped: '+type(exc).__name__,flush=True)
        raise SystemExit(1)
