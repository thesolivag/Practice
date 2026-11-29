"""Causal full KK replay. Frozen inputs/config, monthly discovery, M1 execution audit.
No orders, live-state writes, Telegram or production result mutations.
"""
import argparse,csv,gzip,hashlib,json,os,time
from bisect import bisect_left
from pathlib import Path
from collections import Counter,defaultdict
from datetime import timedelta
import pandas as pd

PAIRS=('EURUSD GBPUSD AUDUSD NZDUSD USDJPY USDCAD USDCHF EURGBP EURJPY EURAUD EURCAD EURCHF EURNZD GBPJPY GBPAUD GBPCAD GBPCHF GBPNZD AUDJPY AUDCAD AUDCHF AUDNZD NZDJPY NZDCAD NZDCHF CADJPY CADCHF CHFJPY XAUUSD XAGUSD').split()
START=pd.Timestamp('2026-01-01',tz='UTC');END=pd.Timestamp('2026-11-29',tz='UTC')
def dump(path,obj):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 text=json.dumps(obj,default=str,allow_nan=False)
 if path.suffix=='.gz':path.write_bytes(gzip.compress(text.encode()))
 else:path.write_text(text)
def read(path):
 p=Path(path);return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_text())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,default=str).encode()).hexdigest()
def frame(rows):return pd.DataFrame([r[1:5] for r in rows],index=pd.to_datetime([r[0] for r in rows],unit='s',utc=True),columns=['open','high','low','close'])

def prepare(root,frozen):
 from slk import db,live
 from ctrader.client import CTraderClient
 settings=db.get_settings();settings['demo_execution_enabled']='on'
 cfg,ecfg,vals=live.build_cfg(settings);ecfg['max_stop_pips']=None
 config=dict(cfg=cfg,ecfg=ecfg,stories=vals['stories'],start=str(START),end=str(END),commit=os.environ.get('GITHUB_SHA'),scope='Current KK bias and entry logic, demo structural stop, TP1 and story TP2. Closed-timeframe causal replay. Gross results; no historical spread/commission. Independent setup results, not a one-position portfolio simulation.')
 dump(root/'config.json',config)
 old=read(frozen/'manifest.json');manifest={}
 with CTraderClient(env='demo') as client:
  for pair in PAIRS:
   try:
    existing=[];source=frozen/(pair+'.json.gz')
    if source.exists():
     assert hashlib.sha256(source.read_bytes()).hexdigest()==old['markets'][pair]['sha256']
     d=read(source);tick=float(d['instrument']['tick_size'])
     existing=[[int(pd.Timestamp(b['start']).timestamp())]+[b[k+'_ticks']*tick for k in ('open','high','low','close')] for b in d['bars']]
    lo=pd.Timestamp(existing[-1][0],unit='s',tz='UTC')-timedelta(days=2) if existing else START-timedelta(days=live.HISTORY_DAYS+4)
    fresh=client.trendbar_rows(pair,'H1',lo.to_pydatetime(),END.to_pydatetime())
    merged={int(r[0]):list(r[:5]) for r in existing+fresh if int(r[0])+3600<=END.timestamp()}
    rows=[merged[k] for k in sorted(merged)]
    if not rows or rows[0][0]>(START-timedelta(days=live.HISTORY_DAYS-4)).timestamp():raise ValueError('Insufficient warmup history')
    if rows[-1][0]<(END-timedelta(days=4)).timestamp():raise ValueError('Stale market data')
    path=root/(pair+'.json.gz');dump(path,rows)
    manifest[pair]=dict(status='OK',sha256=hashlib.sha256(path.read_bytes()).hexdigest(),first=rows[0][0],last=rows[-1][0],bars=len(rows),source='ctrader BID',frozen_base_sha256=old['markets'].get(pair,{}).get('sha256'))
    print(pair,len(rows),'bars',flush=True)
   except Exception as e:manifest[pair]=dict(status='UNAVAILABLE',reason=type(e).__name__);print(pair,'UNAVAILABLE',type(e).__name__,flush=True)
 dump(root/'manifest.json',manifest)
 if not any(v['status']=='OK' for v in manifest.values()):raise RuntimeError('No usable inputs')

def load_pair(root,pair):
 manifest=read(root/'manifest.json');m=manifest[pair]
 if m['status']!='OK':return None
 p=root/(pair+'.json.gz');assert hashlib.sha256(p.read_bytes()).hexdigest()==m['sha256']
 return read(p)

def discover(root,out,group,month):
 from slk import live,entry,candles
 config=read(root/'config.json');ecfg=config['ecfg'];ecfg['max_stop_pips']=float('inf');ecfg['causal_open_horizon']=True
 lo=pd.Timestamp(month+'-01',tz='UTC');hi=min(lo+pd.offsets.MonthBegin(1),END)
 for pair in PAIRS[group*3:group*3+3]:
  raw=load_pair(root,pair)
  if raw is None:dump(out/(pair+'-'+month+'.json'),dict(pair=pair,month=month,unavailable=True,signals=[]));continue
  h1=frame(raw);clocks=h1.index+pd.Timedelta(hours=1);clocks=clocks[(clocks>=lo)&(clocks<hi)]
  seen=set();signals=[];counts=Counter();memo={};original=entry.resample
  for number,now in enumerate(clocks):
   prefix=h1[(h1.index+pd.Timedelta(hours=1)<=now)&(h1.index>=now-pd.Timedelta(days=live.HISTORY_DAYS))]
   with candles.market(pair):
    biases=live.pair_state(pair,prefix,now,live.state_stories(config['stories'],config['cfg']),config['cfg'],memo)
    eligible=[b for b in biases if b['story'] in config['stories'] and b['status']=='CONFIRMED' and not b.get('no_trade') and b.get('_story')]
    for b in biases:
     if b.get('no_trade'):counts['NO_TRADE:'+str(b.get('no_trade_reason'))]+=1
    # Entry resampling must not treat a partial H2/H4/D candle as closed.
    entry.resample=lambda data,tf:original(live.drop_forming(data,tf,now),tf)
    try:plans=entry.find_entries(pair,prefix,[b['_story'] for b in eligible],cfg=ecfg,story_cfg=config['cfg'],sim=False)
    finally:entry.resample=original
   for plan in plans:
    counts[plan['status']]+=1
    if plan['status']!='PENDING':continue
    key=digest({k:plan.get(k) for k in ('pair','story','side','tap_time','tf','model','entry','stop','created_time')})
    if key in seen:continue
    seen.add(key)
    signals.append(dict(id=key,observed_at=int(now.timestamp()),pair=pair,side=plan['side'],tf=plan['tf'],model=plan.get('model'),entry=float(plan['entry']),stop=float(plan['stop']),tp1=float(plan['tp1']),tp2=float(plan['tp2']),created_time=plan['created_time'],tap_time=str(plan['tap_time']),stop_at=plan.get('stop_at'),story=plan['story']))
   if number%100==0:print(pair,month,number,'/',len(clocks),'signals',len(signals),flush=True)
  dump(out/(pair+'-'+month+'.json'),dict(pair=pair,month=month,signals=signals,decision_counts=dict(counts),config_sha256=digest(config)))

def inspect_bar(bar,plan,target,filled):
 _,op,hi,lo,close=bar[:5];buy=plan['side']=='BUY';e=plan['entry'];s=plan['stop']
 if not filled:
  if not (lo<=e if buy else hi>=e):return 'WAIT'
  # Price gaps through a limit: execution/slippage cannot be inferred from OHLC.
  if (op<e if buy else op>e):return 'AMBIGUOUS_GAP'
  if (lo<=s if buy else hi>=s) or (hi>=target if buy else lo<=target):return 'AMBIGUOUS_FILL'
  return 'FILLED'
 sl=lo<=s if buy else hi>=s;tp=hi>=target if buy else lo<=target
 if sl and tp:return 'AMBIGUOUS_BOTH'
 if sl:return 'LOSS'
 if tp:return 'WIN'
 return 'HOLD'

def outcome(rows,p,target,minute_loader):
 from slk.store import fx_closed
 active=p['observed_at'];expiry=active+7200;filled=False;fill_at=None;previous=None;used=0
 for bar in rows:
  t=int(bar[0])
  if t<active:continue
  if not filled and t>=expiry:return dict(status='UNFILLED',minute_hours=used)
  if previous is not None and t>previous+3600:
   missing=range(previous+3600,t,3600)
   if any(not fx_closed(pd.Timestamp(v,unit='s',tz='UTC')) for v in missing):return dict(status='UNKNOWN',reason='MISSING_H1',fill_at=fill_at,minute_hours=used)
  elif previous is None and t>active and not fx_closed(pd.Timestamp(active,unit='s',tz='UTC')):return dict(status='UNKNOWN',reason='MISSING_FIRST_H1',minute_hours=used)
  previous=t;result=inspect_bar(bar,p,target,filled)
  if result.startswith('AMBIGUOUS'):
   used+=1
   minutes=minute_loader(t)
   # Require complete minute coverage; sparse/missing feed cannot prove ordering.
   if [int(r[0]) for r in minutes]!=list(range(t,t+3600,60)):return dict(status='UNKNOWN',reason='MISSING_M1',fill_at=fill_at,minute_hours=used)
   for minute in minutes:
    result=inspect_bar(minute,p,target,filled)
    if result.startswith('AMBIGUOUS'):return dict(status='UNKNOWN',reason=result+'_M1',fill_at=fill_at,minute_hours=used)
    if result=='FILLED':filled=True;fill_at=minute[0]
    if result in ('WIN','LOSS'):return dict(status=result,r=abs(target-p['entry'])/abs(p['entry']-p['stop']) if result=='WIN' else -1,fill_at=fill_at,exit_at=minute[0],minute_hours=used)
   continue
  if result=='FILLED':filled=True;fill_at=t
  if result in ('WIN','LOSS'):return dict(status=result,r=abs(target-p['entry'])/abs(p['entry']-p['stop']) if result=='WIN' else -1,fill_at=fill_at,exit_at=t,minute_hours=used)
 return dict(status='OPEN' if filled else 'UNFILLED_END',fill_at=fill_at,minute_hours=used)

def resolve(root,signals,out,pair):
 from ctrader.client import CTraderClient
 raw=load_pair(root,pair)
 if raw is None:dump(out/(pair+'.json'),dict(pair=pair,unavailable=True,results=[]));return
 unique={}
 for path in sorted(signals.rglob(pair+'-*.json')):
  for p in read(path)['signals']:
   if p['id'] not in unique or p['observed_at']<unique[p['id']]['observed_at']:unique[p['id']]=p
 cache={};results=[];times=[r[0] for r in raw]
 with CTraderClient(env='demo') as c:
  def minute_loader(t):
   if t not in cache:
    try:cache[t]=[list(r[:5]) for r in c.trendbar_rows(pair,'M1',pd.Timestamp(t,unit='s',tz='UTC').to_pydatetime(),pd.Timestamp(t+3600,unit='s',tz='UTC').to_pydatetime()) if t<=r[0]<t+3600]
    except Exception:cache[t]=[]
   return cache[t]
  for i,p in enumerate(sorted(unique.values(),key=lambda x:x['observed_at'])):
   for target in ('tp1','tp2'):
    obs=outcome(raw[bisect_left(times,p['observed_at']):],p,p[target],minute_loader)
    results.append({**p,'target_variant':target,'month':pd.Timestamp(p['observed_at'],unit='s',tz='UTC').strftime('%Y-%m'),**obs})
   if i%25==0:print(pair,i,'/',len(unique),'M1 hours',len(cache),flush=True)
 dump(out/(pair+'.json'),dict(pair=pair,results=results,minute_hours=len(cache)))
 dump(out/(pair+'-minute-evidence.json.gz'),cache)

def report(root,inputs,out):
 rows=[];unavailable=[];files=list(root.rglob('*.json'))
 sources=[read(p) for p in files if p.name in [pair+'.json' for pair in PAIRS]]
 assert len(sources)==len(PAIRS) and {d['pair'] for d in sources}==set(PAIRS),'Missing or duplicate pair result artifact'
 for d in sources:
  if d.get('unavailable'):unavailable.append(d['pair'])
  rows.extend(d['results'])
 groups=defaultdict(list)
 for pair in PAIRS:
  if pair in unavailable:continue
  for month in range(1,12):
   for model in ('continuation','qmr'):
    for target in ('tp1','tp2'):groups[(pair,f'2026-{month:02d}',model,target)]
 for r in rows:
  for k in [(r['pair'],r['month'],r['model'],r['target_variant']),('ALL',r['month'],'ALL',r['target_variant']),('ALL','ALL',r['model'],r['target_variant']),('ALL','ALL','ALL',r['target_variant']),(r['pair'],'ALL',r['model'],r['target_variant']),(r['pair'],r['month'],'ALL',r['target_variant'])]:groups[k].append(r)
 summary=[]
 for (pair,month,model,target),v in sorted(groups.items()):
  counts=Counter(x['status'] for x in v);closed=[x for x in v if x['status'] in ('WIN','LOSS')]
  equity=peak=drawdown=0.0
  for trade in sorted(closed,key=lambda x:x['exit_at']):
   equity+=trade['r'];peak=max(peak,equity);drawdown=max(drawdown,peak-equity)
  summary.append(dict(closed_drawdown_r=drawdown,pair=pair,month=month,model=model,target=target,enrolled=len(v),wins=counts['WIN'],losses=counts['LOSS'],unknown=counts['UNKNOWN'],open=counts['OPEN'],unfilled=counts['UNFILLED']+counts['UNFILLED_END'],win_rate=counts['WIN']/len(closed) if closed else None,gross_r=sum(x['r'] for x in closed)))
 out.mkdir(parents=True,exist_ok=True)
 for name,data in [('trades',rows),('monthly',summary)]:
  with (out/(name+'.csv')).open('w') as f:
   w=csv.DictWriter(f,fieldnames=sorted({k for r in data for k in r}));w.writeheader();w.writerows(data)
 config=read(inputs/'config.json');dump(out/'config.json',config);dump(out/'coverage.json',read(inputs/'manifest.json'))
 dump(out/'summary.json',dict(unavailable=unavailable,complete_coverage=not unavailable,signals=len(rows)//2,unknown_reasons=dict(Counter(r.get('reason') for r in rows if r['status']=='UNKNOWN')),overall=[r for r in summary if r['pair']=='ALL' and r['month']=='ALL'],scope=config['scope']))
 (out/'README.txt').write_text(config['scope']+'\n2026 Jan1 through Nov28 UTC cutoff. Decision month grouping. Two-hour limit expiry. Both exit variants use identical discovered entries, independently simulated full exits. No partial exits. Unknowns are not wins/losses. Win rates and R exclude unknown/open trades. No global one-position cap or compounding; overlapping setups mean totals are NOT demo-account returns. Research uses the current unvalidated QM/continuation semantics, and blocks incomplete higher-timeframe candles. Missing pairs are unavailable, not zero performance. M1 evidence is in pair artifacts.\n')
 print('Signals',len(rows)//2,'unavailable',unavailable,flush=True)
 if not rows:raise RuntimeError('No discovered trades: report is not a validated backtest result')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','discover','resolve','report']);p.add_argument('--inputs',type=Path,default=Path('inputs'));p.add_argument('--frozen',type=Path,default=Path('year-inputs'));p.add_argument('--signals',type=Path,default=Path('signals'));p.add_argument('--out',type=Path,default=Path('result'));p.add_argument('--group',type=int);p.add_argument('--month');p.add_argument('--pair');a=p.parse_args()
 if a.stage=='prepare':prepare(a.out,a.frozen)
 elif a.stage=='discover':discover(a.inputs,a.out,a.group,a.month)
 elif a.stage=='resolve':resolve(a.inputs,a.signals,a.out,a.pair)
 else:report(a.signals,a.inputs,a.out)
