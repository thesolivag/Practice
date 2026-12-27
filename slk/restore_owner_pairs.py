"""One-time, owner-requested union of the historical FX/metals preset into both watchlists."""
import json
from .backtest import PAIRS
from . import db,tenancy
from .alignment_bot import initial

PRESET=tuple(PAIRS)+('XAUUSD','XAGUSD')


def merge_bias(raw):
    existing=[p.strip().upper() for p in (raw or '').split(',') if p.strip()]
    return list(dict.fromkeys([*PRESET,*existing]))


def merge_alignment(state):
    # Preserve pause state, timeframe overrides, readings and Telegram update cursors.
    state=json.loads(json.dumps(state))
    pairs=state.setdefault('pairs',{})
    for pair in PRESET:pairs.setdefault(pair,None)
    state['watchlist_defaults_v2']=True
    state['owner_preset_restored_v1']=True
    state['refresh']=not state.get('paused',False)
    return state


def restore():
    uid=tenancy.owner_id()
    with tenancy.scope(None):
        # Reuse the canonical webhook schema. Does not contact Telegram.
        from webapp.alignment_routes import init_db
        init_db()
        conn=db.connect()
        try:
            conn.begin()
            with conn.cursor() as cur:
                cur.execute("SELECT v FROM settings WHERE k=%s FOR UPDATE",('pairs',))
                old=cur.fetchone()
                selected=merge_bias(old['v'] if old else None)
                cur.execute('SELECT prefs,last_update FROM kk_alignment_subscribers_v1 WHERE uid=%s FOR UPDATE',(uid,))
                subscription=cur.fetchone()
                state=merge_alignment(json.loads(subscription['prefs']) if subscription else initial())
                cur.execute('INSERT INTO settings(k,v) VALUES(%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)',('pairs',','.join(selected)))
                cur.execute('INSERT INTO kk_alignment_subscribers_v1(uid,prefs,last_update) VALUES(%s,%s,%s) ON DUPLICATE KEY UPDATE prefs=VALUES(prefs),last_update=VALUES(last_update)',(uid,json.dumps(state),subscription['last_update'] if subscription else -1))
            conn.commit()
        except Exception:conn.rollback();raise
        finally:conn.close()
        # Read back through the same stores that the Mini App and Telegram bot use.
        actual=db.get_setting('pairs','').split(',')
        rows=db.query('SELECT prefs FROM kk_alignment_subscribers_v1 WHERE uid=%s',(uid,))
        saved=json.loads(rows[0]['prefs'])
        if not set(PRESET).issubset(actual) or not set(PRESET).issubset(saved['pairs']):
            raise RuntimeError('Watchlist read-back did not contain the full preset')
        print(json.dumps({'forex_pairs_added':len(PAIRS),'metals':['XAUUSD','XAGUSD'],
                          'bias_watchlist':actual,'alignment_watchlist':list(saved['pairs']),
                          'alignment_paused':saved['paused'],'alignment_refresh_queued':saved['refresh'],
                          'existing_extras_preserved':True,'orders_submitted':0}),flush=True)

if __name__=='__main__':restore()
