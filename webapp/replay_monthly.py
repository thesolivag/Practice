"""Calendar-month replay built from verified native daily candles and as-of H1."""
from datetime import datetime, timedelta, timezone
from webapp import replay_native

def _j():
    from webapp import journal_replay
    return journal_replay

def bounds(t,pair):
    J=_j();wall=datetime.fromtimestamp(t,timezone.utc)
    utc=J.instruments.is_deriv(pair)
    wall=wall.replace(tzinfo=None) if utc else wall.astimezone(J.NY).replace(tzinfo=None)+timedelta(hours=7)
    start=wall.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    end=(start.replace(day=28)+timedelta(days=4)).replace(day=1)
    def epoch(d):return int(d.replace(tzinfo=timezone.utc).timestamp()) if utc else int((d-timedelta(hours=7)).replace(tzinfo=J.NY).timestamp())
    return epoch(start),epoch(end)

def aggregate(days,pair,clock,forming=False):
    J=_j();groups={}
    for bar in days:
        if bar['end']>clock:continue
        a,b=bounds(bar['time'],pair)
        groups.setdefault((a,b),{})[bar['time']]=bar
    out=[]
    for (a,b),items in sorted(groups.items()):
        if b>clock and not forming:continue
        expected={J._bucket(t,'D',pair)[0] for t in range(a,min(b,int(clock)),3600) if J._expected_hour(t,pair)}
        # Only completed daily buckets count here; the current daily prefix is
        # supplied separately by view and checked against expected below.
        if set(items)!=expected:continue
        bars=[items[t] for t in sorted(items)]
        if not bars:continue
        out.append(dict(time=a,end=b,open=bars[0]['open'],high=max(x['high'] for x in bars),low=min(x['low'] for x in bars),close=bars[-1]['close']))
    return out

def history(db,pair,before,clock,now):
    if not _j().instruments.is_deriv(pair):return replay_native.history(db,pair,'MN',before,clock,now)
    page=replay_native.history(db,pair,'D',before,clock,now)
    if not page['available']:return page
    bars=aggregate(page['bars'],pair,min(before,clock))
    boundary=bars[0]['time'] if bars else page['before']
    return {**page,'bars':bars,'before':boundary,'timeframe':'MN','has_more':boundary>1515974400}

def view(db,uid,src,cursor=None,count=0):
    J=_j();now=int(J.time.time());clock=src['anchor'] if cursor is None else int(cursor['revealed'])
    end=min(now,clock+100*86400) if count else clock
    page=replay_native.history(db,src['pair'],'D',end,end,now)
    base=dict(mode=src.get('mode','alert'),pair=src['pair'],anchor=src['anchor'],clock=clock,timeframe='MN',timeframes=list(J.REPLAY_TIMEFRAMES),event=src.get('event'),markers=src.get('markers',[]))
    if not page['available']:return {**page,**base,'available':False}
    completed=aggregate(page['bars'],src['pair'],end)
    if not J.instruments.is_deriv(src['pair']):
        native=replay_native.history(db,src['pair'],'MN',end,end,now)
        if native.get('available'):completed=native['bars']

    future=[b['end'] for b in completed if b['end']>clock]
    if count and future:clock=future[min(count,len(future))-1]
    visible=[b for b in completed if b['end']<=clock]
    partial=None
    # Add only the current day as it stood at clock, never its final OHLC.
    day=J.replay_view(db,uid,src,{**(cursor or {}),'revealed':clock,'timeframe':'D'},0,'D')
    if day.get('available') and day.get('provider')==page['provider']:
        known=[b for b in page['bars'] if b['end']<=clock]
        prefix=day.get('forming_bar')
        if prefix:known.append({**prefix,'end':prefix['as_of']})
        candidates=aggregate(known,src['pair'],clock,True)
        if candidates and candidates[-1]['end']>clock:
            partial={**candidates[-1],'forming':True,'as_of':prefix['as_of'] if prefix else max((b['end'] for b in known),default=clock)}
    payload=dict(version=2,user=uid,mode=base['mode'],pair=src['pair'],anchor=src['anchor'],revealed=clock,timeframe='MN',expires=now+3600)
    if base['mode']=='alert':payload.update(kind=src['kind'],id=src['id'])
    return {**base,'available':True,'clock':clock,'cursor':J._token(payload),'bars':visible,'forming_bar':partial,'provider':page['provider'],'finished':clock>=bounds(now,src['pair'])[0],'feed':page['provider']+' · native Daily / as-of H1','message':'Monthly replay uses complete daily history and the known current-day prefix. Future prices remain hidden.'}
