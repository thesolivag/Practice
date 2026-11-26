"""Research candidate: third-candle rejection followed by opposite-side body break.

Input must contain only completed, chronological, contiguous candles in each
segment. Caller owns bias, session aggregation, order placement and costs.
No fixed pip cap, inferred stop choice, or broker execution is implemented here.
"""
def detect(bars, side, tolerance=0.0):
    if side not in ('BUY', 'SELL') or tolerance < 0:
        raise ValueError('Invalid side/tolerance')
    out=[]
    for i in range(len(bars)-3):
        a,b,r=bars[i:i+3]
        segment=a.get('segment',0)
        if any(x.get('segment',0)!=segment for x in (b,r)):
            continue
        level=a['close']
        if side=='BUY':
            shape=a['close']>a['open'] and b['close']<b['open']
            rejection=(r['high']>=level-tolerance and r['close']<level
                       and r['high']>max(r['open'],r['close']))
        else:
            shape=a['close']<a['open'] and b['close']>b['open']
            rejection=(r['low']<=level+tolerance and r['close']>level
                       and r['low']<min(r['open'],r['close']))
        if not(shape and rejection):
            continue
        for j in range(i+3,len(bars)):
            x=bars[j]
            if x.get('segment',0)!=segment:
                break
            broken=x['close']>level if side=='BUY' else x['close']<level
            if not broken:
                continue
            extreme='low' if side=='BUY' else 'high'
            values=[z[extreme] for z in bars[i:j+1]]
            zone=min(values) if side=='BUY' else max(values)
            # Evidence only: do not silently select one of these stops.
            out.append(dict(side=side,c1=i,c3=i+2,bo=j,entry=level,
                known_at=x['end'],entry_not_before=x['end'],
                rejection_wick=r[extreme],breakout_wick=x[extreme],
                formation_through_break_extreme=zone,
                stop_selection='UNVALIDATED',route='broken_A' if side=='BUY' else 'broken_V'))
            break
    return out
