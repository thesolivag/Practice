"""Frozen teacher-example stop comparison; research only, no trading access."""
import json,hashlib
from pathlib import Path
ROOT=Path(__file__).parent

def outcome(bars,side,entry,stop,target,active):
 filled=False
 for b in bars:
  if b['start']<active:continue
  # Frozen input gaps cannot be interpreted as absence of a touch.
  if b.get('gap_before'):return dict(status='UNKNOWN',reason='MISSING_H1_DATA')
  hit=b['low']<=entry if side=='BUY' else b['high']>=entry
  if not filled and not hit:continue
  sl=b['low']<=stop if side=='BUY' else b['high']>=stop
  tp=b['high']>=target if side=='BUY' else b['low']<=target
  if not filled:
   filled=True
   # Entry/exit ordering inside the fill bar is deliberately not guessed.
   if sl or tp:return dict(status='UNKNOWN',reason='FILL_BAR_EXIT_ORDER',bar=b['start'])
  elif sl and tp:return dict(status='UNKNOWN',reason='BOTH_EXITS_SAME_H1',bar=b['start'])
  elif sl:return dict(status='LOSS',r=-1,bar=b['start'])
  elif tp:return dict(status='WIN',r=abs(target-entry)/abs(stop-entry),bar=b['start'])
 return dict(status='OPEN' if filled else 'UNFILLED')

def main():
 raw=(ROOT/'inputs.json').read_bytes();data=json.loads(raw);rows=[]
 for case in data['cases']:
  p=case['pattern'];side=p['side'];level=p['entry'];bars=case['pattern_bars'];j=p['bo']
  # Research definition, not yet teacher-validated: latest prebreak candle
  # that wicks to the level and closes on its original rejection side.
  eligible=[]
  for k in range(p['c3'],j):
   b=bars[k]
   ok=(b['high']>=level-.0001 and b['close']<level and b['high']>max(b['open'],b['close'])) if side=='BUY' else (b['low']<=level+.0001 and b['close']>level and b['low']<min(b['open'],b['close']))
   if ok:eligible.append(k)
  if not eligible:raise ValueError('Missing qualifying rejection')
  key='low' if side=='BUY' else 'high'
  refs={'breakout_wick':bars[j][key],'third_rejection_wick':bars[p['c3']][key],
        'last_rejection_wick':bars[eligible[-1]][key],
        'formation_range_proxy':min(b[key] for b in bars[p['c1']:j+1]) if side=='BUY' else max(b[key] for b in bars[p['c1']:j+1])}
  for buffer_pips in (0,1):
   for name,ref in refs.items():
    stop=ref+(.0001*buffer_pips if side=='SELL' else -.0001*buffer_pips)
    risk=abs(level-stop)
    valid=stop<level if side=='BUY' else stop>level
    obs=outcome(case['h1'],side,level,stop,case['target'],p['known_at']) if valid else dict(status='INVALID_STOP')
    rows.append(dict(pair=case['pair'],variant=name,buffer_pips=buffer_pips,entry=level,stop=stop,target=case['target'],active=p['known_at'],risk_pips=risk/.0001,**obs))
 assert len(rows)==16
 result=dict(input_sha256=hashlib.sha256(raw).hexdigest(),scope=data['scope'],rows=rows,
  limitations=['Two selected teacher examples only; no profitability inference','Entry patterns already selected; not full bias/order-capacity replay','H1 ambiguities unresolved; no M1 or tick ordering assumed','Zero spread/commission/slippage: gross geometric comparison','Last rejection qualification and formation-range proxy experimental','1 pip buffer is a comparison assumption, not verified teacher rule'])
 out=Path('reports/kk-stop-pilot');out.mkdir(parents=True,exist_ok=True)
 (out/'results.json').write_text(json.dumps(result,indent=2))
 lines=['# Kevin teacher-example stop pilot','',result['scope'],'','|Pair|Stop variant|Buffer pips|Stop|Outcome|Gross R|','|---|---|---:|---:|---|---:|']
 for r in rows:lines.append(f"|{r['pair']}|{r['variant']}|{r['buffer_pips']}|{r['stop']:.5f}|{r['status']}|{r.get('r','—')}|")
 lines+=['','Limitations:']+['- '+x for x in result['limitations']]
 (out/'REPORT.md').write_text('\n'.join(lines))
 print('\n'.join(lines))
if __name__=='__main__':main()
