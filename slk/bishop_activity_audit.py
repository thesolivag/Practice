"""Read-only owner pair activity and duplicate-opportunity audit."""
import os,json,time
from collections import Counter,defaultdict
from pathlib import Path
from slk import db,settings,tenancy
from slk.bishop_paper import confirmed_web_biases
from datetime import datetime,timezone

def main():
    uid=int(os.environ['TELEGRAM_CHAT_ID']);now=int(time.time())
    with tenancy.scope(uid):
        vals=settings.load(db.get_settings())
        pairs=vals['pairs'] or settings.PAIRS
        biases={p:confirmed_web_biases(db.query('SELECT * FROM bias WHERE pair=%s ORDER BY COALESCE(confirm_time,tap_time) DESC,id DESC',(p,)),vals,datetime.now(timezone.utc)) for p in pairs}
    states=db.query('SELECT pair,checked_at,note FROM bishop_app_state WHERE user_id=%s',(uid,))
    rows=db.query('SELECT pair,status,created_at,payload FROM bishop_app_entries WHERE user_id=%s AND created_at>=%s ORDER BY created_at DESC',(uid,now-7*86400))
    recent=[];groups=defaultdict(list)
    for row in rows:
        p=json.loads(row['payload']);o=p['order'];obs=p.get('observation',{})
        r=dict(pair=row['pair'],tf=o['tf'],side=o['side'],model=o['model'],created=o['clock']['available_at'],entry_ticks=o['entry_ticks'],status=row['status'],outcome=obs.get('outcome'),fill_window=obs.get('fill_window'),web_bias=bool(p.get('web_bias')))
        recent.append(r);groups[(r['pair'],r['side'],r['created'],r['entry_ticks'])].append(r)
    overlap=[g for g in groups.values() if len({r['tf'] for r in g})>1]
    result=dict(selected_pairs=pairs,avoid_pairs=vals['avoid_pairs'],preferences={k:vals[k] for k in ['bishop_paper_entries','alert_bishop_aligned','alert_bishop_standalone']},
        scan_states=states,confirmed_bias_counts={p:len(v) for p,v in biases.items()},
        last7days_counts=dict(Counter(r['pair'] for r in recent)),last7days_by_timeframe=dict(Counter(r['tf'] for r in recent)),
        latest=recent[:20],same_clock_price_cross_timeframe_groups=overlap,scope='Saved paper entries only; no broker/demo positions queried. Does not prove different-timeframe setups at different clocks are distinct.')
    out=Path('reports/bishop-activity-audit');out.mkdir(parents=True,exist_ok=True)
    (out/'audit.json').write_text(json.dumps(result,indent=2,default=str))
    print('Owner activity audit saved; no changes made')

if __name__=='__main__':main()
