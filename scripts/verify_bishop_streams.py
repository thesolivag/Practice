"""Verify restored Bishop streams on current IC Markets candles, without publishing signals or orders."""
import json
import os
import subprocess
import sys
import time
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from slk import db,tenancy,settings,store,bishop_paper as B
from slk.jobs import feed_lock


STAGE='database'

def main():
    global STAGE
    now=datetime.now(timezone.utc);stamp=int(now.timestamp());uid=tenancy.owner_id()
    repo=B.Repository(db);repo.apply_schema()
    with tenancy.scope(uid):
        values=db.get_settings();vals=settings.load(values)
        # Only a genuinely new stream gets a new activation cursor. Re-runs preserve it.
        db.execute('INSERT IGNORE INTO settings(k,v) VALUES(%s,%s)',('bishop_standalone_v1_since',str(stamp)))
        start=int(db.get_setting('bishop_standalone_v1_since'))
        selected=vals['pairs'] or settings.PAIRS
    counts={'standalone':0,'aligned':0}
    for row in repo.rows(uid):counts[B.notification_mode(row)]+=1
    print(json.dumps({'stage':'database','paper_entries_enabled':vals['bishop_paper_entries'],
        'stored_signal_counts':counts,'standalone_alerts_enabled':vals['alert_bishop_standalone'],
        'aligned_alerts_enabled':vals['alert_bishop_aligned'],'activation_cursor_present':True}),flush=True)
    pairs=[p for p in selected if p in settings.PAIRS and len(p)==6 and p[:3] in ('EUR','GBP','AUD','NZD','USD','CAD','CHF')][:3]
    if not pairs:raise RuntimeError('No selected primary FX markets to verify')
    with feed_lock(db,wait=30) as acquired:
        if not acquired:raise RuntimeError('Broker feed is busy; retry verification')
        try:
            STAGE='primary_broker_auth'
            feed=store.get_feed()
            for pair in pairs:
                STAGE='primary_history_'+pair
                store.update(pair,now,days=40,source='ctrader',feed=feed)
                import pandas as pd
                frame=store.Pair(pair).frame()
                known=frame[frame.index+pd.Timedelta(hours=1)<=pd.Timestamp(now)]
                if known.empty:raise RuntimeError('No completed primary candles available')
                latest=(known.index[-1]+pd.Timedelta(hours=1)).to_pydatetime()
                from bishop.v2.aggregation import expected_slots
                live_ready=next(expected_slots(latest,now.replace(minute=0,second=0,microsecond=0),'H1','fx_ny_v1'),None) is None
                # Historical validation is never published or offered as a current signal.
                clock=now if live_ready else latest
                since=min(datetime.fromtimestamp(start,timezone.utc),clock-timedelta(hours=24))
                if not live_ready:
                    print(json.dumps({'stage':'broker_data_hold','pair':pair,'latest_observed_closed_hour':latest.isoformat(),
                                      'requested_as_of':now.isoformat(),'new_live_signals_deferred':True}),flush=True)
                payload={'pair':pair,'now':clock.isoformat(),'since':since.isoformat(),
                         'standalone_since':since.isoformat(),
                         'existing':[],'confirmed_biases':[],'new_entries':True}
                STAGE='bishop_engine_'+pair
                before=time.monotonic()
                proc=subprocess.run([sys.executable,'-m','slk.bishop_paper','--compute'],input=json.dumps(payload),
                                    text=True,capture_output=True,timeout=60,check=True)
                result=json.loads(proc.stdout)
                if 'error' in result:
                    # Compute is offline and returns controlled ValueError messages only.
                    print(json.dumps({'stage':STAGE,'engine_error':str(result['error'])[:180]}),flush=True)
                    raise RuntimeError('Primary candle/engine validation failed for '+pair)
                if 'standalone:' not in result['note'] or 'aligned:' not in result['note']:
                    raise RuntimeError('Both streams were not evaluated')
                if any(B.notification_mode(r)=='aligned' for r in result['entries']):
                    raise RuntimeError('Aligned entry bypassed the KK bias gate')
                print(json.dumps({'stage':'primary_feed_engine','pair':pair,
                    'standalone_stream_evaluated':True,'aligned_gate_checked':True,
                    'validation_scope':'current_closed_data' if live_ready else 'historical_closed_data',
                    'current_candles_ready':live_ready,
                    'offline_standalone_candidates':sum(B.notification_mode(r)=='standalone' for r in result['entries']),
                    'seconds':round(time.monotonic()-before,2),'note':result['note'],
                    'signals_published_by_verification':0,'orders_submitted':0}),flush=True)
        finally:store.close_feed()

if __name__=='__main__':
    try:main()
    except Exception as exc:
        reason='CONFIGURED_ACCOUNT_NOT_AUTHORIZED' if 'not among the token' in str(exc) else 'TOKEN_REJECTED' if 'ACCESS_TOKEN_INVALID' in str(exc) else type(exc).__name__
        print(json.dumps({'stage':STAGE,'result':'failed','reason':reason}),flush=True)
        raise SystemExit(1)
