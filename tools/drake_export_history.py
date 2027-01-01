#!/usr/bin/env python3
"""Read-only export of DRAKE-labelled broker positions from configured cTrader accounts.

Uses the deployed bot's existing account registry and history decoder. Calls no order
creation, cancellation or position-closing methods. Account identifiers are hashed.
"""
from __future__ import annotations
import argparse
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import sys
import time
import pandas as pd
import ic_trader

def millis(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()*1000)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--from',dest='start',required=True)
    ap.add_argument('--to',dest='end',required=True,help='exclusive UTC date')
    ap.add_argument('--out',required=True)
    a=ap.parse_args()
    start,end=pd.Timestamp(a.start),pd.Timestamp(a.end)
    if not start<end:raise SystemExit('empty history window')
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    ex=ic_trader.Executor(send=lambda *_:None)
    registry=ex.accounts()
    if not registry:raise SystemExit('No configured Drake accounts in token store')
    trades=[];errors=[]
    try:
        for name,account in registry.items():
            alias=hashlib.sha256(f"{account['env']}:{account['login']}".encode()).hexdigest()[:12]
            try:
                client=ex.client(name,account)
                for period in pd.period_range(start=start,end=end-pd.Timedelta(days=1),freq='M'):
                    lo=max(start,period.start_time)
                    hi=min(end,(period+1).start_time)
                    for retry in range(4):
                        try:
                            hist=ex._history(client,millis(lo.isoformat()),millis(hi.isoformat()))
                            break
                        except Exception as exc:
                            if 'rate limit' not in str(exc).lower() and 'BLOCKED_PAYLOAD_TYPE' not in str(exc):
                                raise
                            if retry==3:raise
                            pause=20*(retry+1)
                            print(f'{alias} broker history throttled; waiting {pause}s',flush=True)
                            time.sleep(pause)
                    for pid,p in hist.items():
                        if not p['closed']:continue
                        open_utc=pd.to_datetime(p['open_t'],unit='ms',utc=True)
                        close_utc=pd.to_datetime(p['close_t'],unit='ms',utc=True)
                        trades.append(dict(account=alias,environment=account['env'],
                            position=hashlib.sha256(f"{account['login']}:{pid}".encode()).hexdigest()[:12],
                            chart_day=(open_utc+pd.Timedelta(hours=1)).strftime('%Y-%m-%d'),
                            open_utc=open_utc.isoformat(),close_utc=close_utc.isoformat(),
                            side=p['side'],entry=p['entry'],exit=p.get('exit'),
                            stop=p.get('sl'),target=p.get('tp'),net_usd=p['net']))
                    time.sleep(2)
                print(f"{alias} {account['env']}: history retrieved",flush=True)
            except Exception as exc:
                errors.append(f"{alias} {account['env']}: {type(exc).__name__}: {str(exc)[:160]}")
            finally:
                ex.drop(name)
    finally:
        ex.close_all()
    if errors:
        for error in errors:print('INCOMPLETE '+error,file=sys.stderr)
        raise SystemExit('Broker history incomplete; no complete result will be published')
    t=pd.DataFrame(trades)
    if t.empty:raise SystemExit('No closed DRAKE-labelled positions in requested history')
    if t.position.duplicated().any():raise SystemExit('Duplicate positions across query windows')
    t=t.sort_values(['account','open_utc'])
    t.to_csv(out/'broker_trades.csv',index=False)
    d=t.groupby(['account','environment','chart_day'],as_index=False).agg(
        trades=('position','count'),net_usd=('net_usd','sum'),
        wins=('net_usd',lambda x:int((x>0).sum())))
    d['red']=d.net_usd<0
    d['all_loss']=d.wins==0
    d.to_csv(out/'broker_days.csv',index=False)
    print('closed positions',len(t),'accounts',t.account.nunique(),
          'account-days',len(d),'red account-days',int(d.red.sum()),
          'all-loss account-days',int(d.all_loss.sum()),flush=True)

if __name__=='__main__':main()
