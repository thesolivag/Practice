"""Apply the owner's 1%-per-trade policy without changing existing orders or signal clocks."""
import copy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from slk import db,demo_execution as execution
from slk.jobs import feed_lock
from ctrader.client import CTraderClient


def main():
    with feed_lock(db,60,name='slk-owner-demo-execution') as acquired:
        if not acquired:raise RuntimeError('Demo execution worker is busy')
        before=execution.account_routes()
        if set(before)!=set(execution.ROUTES):raise RuntimeError('Complete demo account registry required')
        after=copy.deepcopy(before)
        for route,config in before.items():
            with CTraderClient(env='demo',account_id=config['account_id']) as client:
                if client.account_is_live is not False or client.permission_scope!='SCOPE_TRADE':
                    raise RuntimeError('Authenticated demo trading permission required')
                print(json.dumps({'route':route,'demo_verified':True,'existing_positions':len(client.get_positions()),
                     'existing_pending_orders':len(client.get_orders()),'previous_max_open':config.get('max_open',1),
                     'new_max_open':None,'risk_pct_per_trade':config['risk_pct']}),flush=True)
            after[route]['max_open']=None
        conn=db.connect()
        try:
            conn.begin()
            with conn.cursor() as cur:
                cur.execute('SELECT v FROM settings WHERE k=%s FOR UPDATE',(execution.ROUTE_KEY,))
                if json.loads(cur.fetchone()['v'])!=before:raise RuntimeError('Demo configuration changed during verification')
                cur.execute('INSERT INTO settings(k,v) VALUES(%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)',
                            (execution.ROUTE_KEY,json.dumps(after)))
            conn.commit()
        except Exception:conn.rollback();raise
        finally:conn.close()
        print(json.dumps({'policy':'1_percent_per_trade_no_account_order_cap','routes':list(after),
             'activation_times_preserved':True,'existing_orders_changed':0,'orders_submitted_by_policy_update':0}),flush=True)


if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('Demo concurrency update failed: '+type(exc).__name__,flush=True)
        raise SystemExit(1)
