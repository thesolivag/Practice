"""Paired structural-entry stop experiment, NOT complete Kevin strategy replay."""
import argparse,gzip,json,hashlib,csv
from pathlib import Path
from datetime import timedelta
from bisect import bisect_left
from collections import defaultdict,Counter
from bishop.v2.types import Instrument,Bar,utc
from bishop.v2.aggregation import aggregate,expected_slots
from detector import detect

def evaluate(bars,side,entry,stop,target,active,expiry,deadline):
 filled=False
 for b in bars:
  if b.start<active:continue
  if b.start>=deadline:return {'status':'TIMEOUT_OPEN' if filled else 'UNFILLED'}
  if not filled and b.start>=expiry:return {'status':'UNFILLED'}
  if b.gap:return {'status':'UNKNOWN','reason':'MISSING_H1'}
  if not filled:
   hit=b.low_ticks<=entry if side=='BUY' else b.high_ticks>=entry
   if not hit:continue
   filled=True
   sl=b.low_ticks<=stop if side=='BUY' else b.high_ticks>=stop
   tp=b.high_ticks>=target if side=='BUY' else b.low_ticks<=target
   if sl or tp:return {'status':'UNKNOWN','reason':'FILL_BAR_EXIT_ORDER'}
   continue
  sl=b.low_ticks<=stop if side=='BUY' else b.high_ticks>=stop
  tp=b.high_ticks>=target if side=='BUY' else b.low_ticks<=target
  if sl and tp:return {'status':'UNKNOWN','reason':'BOTH_EXITS_H1'}
  if sl:return {'status':'LOSS','r':-1}
  if tp:return {'status':'WIN','r':abs(target-entry)/abs(stop-entry)}
 return {'status':'OPEN_END' if filled else 'UNFILLED_END'}

def pair_run(root,pair,out):
 from types import SimpleNamespace
 path=root/(pair+'.json.gz');blob=path.read_bytes();sha=hashlib.sha256(blob).hexdigest()
 manifest=json.loads((root/'manifest.json').read_text())
 assert sha==manifest['markets'][pair]['sha256'],'Input hash mismatch'
 data=json.loads(gzip.decompress(blob));inst=Instrument(**data['instrument'])
 assert inst.calendar_id=='fx_ny_v1'
 start=utc('2026-01-01T00:00:00+00:00');end=utc(manifest['end'])
 bars=[Bar(**{k:v for k,v in b.items() if k!='id'}) for b in data['bars'] if utc(b['start'])>=start-timedelta(days=35) and utc(b['available_at'])<=end]
 h=[];previous=None
 for b in bars:
  gap=previous is not None and next(expected_slots(previous,b.start,'H1',inst.calendar_id),None) is not None
  h.append(SimpleNamespace(start=b.start,low_ticks=b.low_ticks,high_ticks=b.high_ticks,gap=gap));previous=b.end
 times=[b.start for b in h];pip=float(inst.distance_unit)/float(inst.tick_size)
 rows=[];excluded=Counter()
 for tf in ('H2','H4'):
  agg=aggregate(bars,tf,inst,as_of=end)['bars']
  bs=[dict(open=b.open_ticks,high=b.high_ticks,low=b.low_ticks,close=b.close_ticks,end=b.end.isoformat(),segment=b.segment_id) for b in agg]
  for side in ('BUY','SELL'):
   for p in detect(bs,side,pip):
    active=utc(p['known_at'])
    if not start<=active<end:continue
    level=p['entry'];j=p['bo'];key='low' if side=='BUY' else 'high'
    eligible=[]
    for k in range(p['c3'],j):
     b=bs[k]
     ok=(b['high']>=level-pip and b['close']<level and b['high']>max(b['open'],b['close'])) if side=='BUY' else (b['low']<=level+pip and b['close']>level and b['low']<min(b['open'],b['close']))
     if ok:eligible.append(k)
    refs={'breakout':p['breakout_wick'],'third':p['rejection_wick'],'last_rejection':bs[eligible[-1]][key],'formation_proxy':p['formation_through_break_extreme']}
    # Same target for all variants: 2x unbuffered formation risk, known at break.
    # This is an explicit experimental benchmark, NOT Kevin's HTF target.
    risk=(level-refs['formation_proxy']) if side=='BUY' else (refs['formation_proxy']-level)
    if risk<=0:excluded['invalid_common_target_risk']+=1;continue
    target=level+(2*risk if side=='BUY' else -2*risk)
    ident=f'{pair}:{tf}:{side}:{p["c1"]}:{j}'
    expiry=active+timedelta(hours=12*int(tf[1:]));deadline=active+timedelta(days=10)
    sample=h[bisect_left(times,active):bisect_left(times,deadline)+1]
    for buf in (0,1):
     for name,ref in refs.items():
      stop=ref+pip*buf*(1 if side=='SELL' else -1)
      valid=stop<level if side=='BUY' else stop>level
      obs=evaluate(sample,side,level,stop,target,active,expiry,deadline) if valid else {'status':'INVALID_STOP'}
      rows.append(dict(id=ident,pair=pair,tf=tf,side=side,month=active.strftime('%Y-%m'),active=active.isoformat(),variant=name,buffer_pips=buf,entry=level,stop=stop,target=target,risk_pips=abs(level-stop)/pip,**obs))
 out.mkdir(parents=True,exist_ok=True)
 (out/(pair+'.json')).write_text(json.dumps(dict(pair=pair,input_sha256=sha,start=start.isoformat(),end=end.isoformat(),excluded=dict(excluded),rows=rows)))
 print(pair,len(rows),'variant rows')

def report(root,out):
 rows=[];sources=[]
 for p in sorted(root.rglob('*.json')):
  d=json.loads(p.read_text())
  if 'rows' in d and 'input_sha256' in d:rows+=d['rows'];sources.append({k:d[k] for k in ('pair','input_sha256','start','end','excluded')})
 assert len(sources)==28 and len({s['pair'] for s in sources})==28,f'Expected 28 distinct pairs, got {len(sources)}'
 groups=defaultdict(list)
 for r in rows:groups[r['id']].append(r)
 assert all(len(v)==8 for v in groups.values())
 paired={k for k,v in groups.items() if all(r['status'] in ('WIN','LOSS') for r in v)}
 stats=defaultdict(list)
 for r in rows:
  for key in [('ALL','ALL',r['variant'],r['buffer_pips']),(r['pair'],r['month'],r['variant'],r['buffer_pips'])]:stats[key].append(r)
 summary=[]
 for (pair,month,var,buf),v in sorted(stats.items()):
  c=Counter(r['status'] for r in v);closed=[r for r in v if r['status'] in ('WIN','LOSS')]
  summary.append(dict(pair=pair,month=month,variant=var,buffer_pips=buf,enrolled=len(v),wins=c['WIN'],losses=c['LOSS'],unknown=c['UNKNOWN'],invalid=c['INVALID_STOP'],open_end=c['OPEN_END'],timeout_open=c['TIMEOUT_OPEN'],unfilled=c['UNFILLED']+c['UNFILLED_END'],other=len(v)-len(closed)-c['UNKNOWN']-c['INVALID_STOP'],win_rate=c['WIN']/len(closed) if closed else None,gross_r=sum(r['r'] for r in closed),paired_closed_count=sum(r['id'] in paired for r in v),paired_r=sum(r['r'] for r in v if r['id'] in paired)))
 out.mkdir(parents=True,exist_ok=True)
 for name,data in [('trades',rows),('monthly',summary)]:
  with (out/(name+'.csv')).open('w') as f:
   w=csv.DictWriter(f,fieldnames=sorted({k for r in data for k in r}));w.writeheader();w.writerows(data)
 (out/'sources.json').write_text(json.dumps(sources,indent=2))
 note='Structural-entry experiment only: NO Kevin bias filter, QM, portfolio capacity or teacher HTF targets. Common target = 2x formation risk fixed before entry. H2/H4 opportunities may overlap; not independent portfolio trades. 12-bar pending expiry; 10-calendar-day observation horizon. Gross zero-cost results. Unknown H1 ordering is not assigned a win/loss. Last-rejection and formation stop definitions experimental. Jan 1–Nov 7 cutoff, not full 2026. No live changes.'
 (out/'README.txt').write_text(note+'\nSee monthly.csv for pair/month/stop/buffer rows; trades.csv contains every opportunity and unresolved reason. Prices are integer feed ticks, not decimal quotes. Win rate excludes unknown and open outcomes. Paired R uses only opportunities resolved under all eight stop variants.\n')
 (out/'REPORT.json').write_text(json.dumps(dict(scope=note,opportunities=len(groups),pairs=len(sources),fully_paired=len(paired),overall=[r for r in summary if r['pair']=='ALL']),indent=2))
 print(note);print('Pairs',len(sources),'opportunities',len(groups),'fully paired',len(paired))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--pair');p.add_argument('--inputs',default='year-inputs');p.add_argument('--out',default='result');p.add_argument('--report',action='store_true');a=p.parse_args()
 if a.report:report(Path(a.inputs),Path(a.out))
 else:pair_run(Path(a.inputs),a.pair,Path(a.out))
