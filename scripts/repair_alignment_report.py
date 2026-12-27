"""Process the owner's explicitly requested alignment refresh and verify delivery."""
import hmac,json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from slk import db,tenancy,alignment_web as web,restore_owner_pairs


def main():
    uid=tenancy.owner_id();web.initialize()
    token=os.environ.get('ALIGNMENT_BOT_TOKEN','').strip()
    rows=db.query('SELECT bot_token FROM kk_alignment_hook_v1 WHERE id=1')
    stored=(rows[0].get('bot_token') if rows else None) or ''
    if token and stored and not hmac.compare_digest(token,stored):
        raise RuntimeError('Configured alignment token does not match the live bot')
    token=token or stored
    if not token:raise RuntimeError('Alignment bot token is missing')
    os.environ['ALIGNMENT_BOT_TOKEN']=token
    rows=db.query('SELECT prefs FROM kk_alignment_subscribers_v1 WHERE uid=%s',(uid,))
    if not rows:raise RuntimeError('Owner alignment subscription missing')
    state=json.loads(rows[0]['prefs'])
    print(json.dumps({'stage':'saved_watchlist','pair_count':len(state['pairs']),
        'pairs':list(state['pairs']),'refresh_queued':bool(state.get('refresh')),
        'paused':state.get('paused',False)}),flush=True)
    # The owner asked to restore the usual preset; keep extras and overrides.
    if not set(restore_owner_pairs.PRESET).issubset(state['pairs']):restore_owner_pairs.restore()
    with web.locked(uid) as (users,meta):users[str(uid)]['refresh']=True
    web.tick(uid=uid)
    saved=json.loads(db.query('SELECT prefs FROM kk_alignment_subscribers_v1 WHERE uid=%s',(uid,))[0]['prefs'])
    print(json.dumps({'stage':'completed_refresh','pair_count':len(saved['pairs']),
        'readings':len(saved.get('last',{})),'refresh_queued':bool(saved.get('refresh')),
        'last_known_readings':sum(r.get('fresh') is False for r in saved.get('last',{}).values()),
        'unavailable':sum(r.get('status')=='UNAVAILABLE' for r in saved.get('last',{}).values()),
        'orders_submitted':0}),flush=True)
    if saved.get('refresh'):raise RuntimeError('Refresh remains queued; a delivery or concurrent preference change needs attention')
    print('Requested alignment report delivered to owner',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('Alignment report repair failed: '+type(exc).__name__,flush=True)
        raise SystemExit(1)
