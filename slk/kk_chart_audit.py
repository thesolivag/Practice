import os,json
from pathlib import Path
from slk import db,settings,tenancy
with tenancy.scope(int(os.environ['TELEGRAM_CHAT_ID'])):
 v=settings.load(db.get_settings())
 out={'settings':{k:val for k,val in v.items() if k in ('stories','pairs','avoid_pairs','entry_models','entry_tfs','entry_alignment','max_stop_pips','skip_first','impulse_mult','qmr_entry','min_rr_tp2','retest_bars')},'pairs':{}}
 for p in ('EURNZD','AUDNZD','GBPAUD','CADJPY'):
  out['pairs'][p]={'biases':db.query("SELECT * FROM bias WHERE pair=%s AND tap_time>='2026-10-01' ORDER BY tap_time",(p,)),
  'entries':db.query("SELECT id,bias_id,pair,tf,side,model,entry,stop,tp1,tp2,status,created_at,filled_at FROM entries WHERE pair=%s AND created_at>='2026-11-01' ORDER BY created_at",(p,))}
 dest=Path('reports/kk-chart-audit');dest.mkdir(parents=True,exist_ok=True)
 (dest/'audit.json').write_text(json.dumps(out,default=str,indent=2))
 print('Read-only KK chart record audit complete')
