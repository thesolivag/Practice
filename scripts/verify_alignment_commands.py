"""Verify the deployed alignment handler and menu; apply the owner's requested SOLUSD addition."""
import json,os,sys,time,urllib.request
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from slk import db,tenancy,alignment_web as web
from slk.alignment_commands import COMMANDS,command
from ctrader.client import CTraderClient


def main():
    origin=os.environ.get('ALIGNMENT_PUBLIC_ORIGIN','https://slk-backtest-viewer.onrender.com').rstrip('/')
    ready=False
    for _ in range(60):
        try:
            with urllib.request.urlopen(origin+'/telegram/alignment/ready',timeout=10) as r:state=json.load(r)
            ready=state.get('commands_revision')=='catalog-input-v2' and state.get('callback_ack_ready')
        except Exception:pass
        if ready:break
        print('Waiting for the live command-handler deployment',flush=True);time.sleep(10)
    if not ready:raise RuntimeError('Updated live command handler is not ready')
    rows=db.query('SELECT bot_token FROM kk_alignment_hook_v1 WHERE id=1')
    stored=(rows[0].get('bot_token') if rows else None) or ''
    token=os.environ.get('ALIGNMENT_BOT_TOKEN','').strip() or stored
    if not token or (stored and token!=stored):raise RuntimeError('Live alignment bot identity does not match')
    os.environ['ALIGNMENT_BOT_TOKEN']=token
    hook=web.telegram('getWebhookInfo')
    if hook.get('url')!=origin+'/telegram/alignment':raise RuntimeError('Unexpected alignment webhook target')
    uid=tenancy.owner_id()
    # Symbol and real closed candle evidence, read-only. No orders are submitted.
    now=datetime.now(timezone.utc)
    with CTraderClient(env='demo',account_id=os.environ.get('CTRADER_ACCOUNT_ID')) as client:
        info=client.symbol('SOLUSD')
        bars=client.trendbar_rows('SOLUSD','H1',now-timedelta(days=3),now)
        closed=[r for r in bars if r[0]+3600<=now.timestamp() and r[5]>0]
        if not closed:raise RuntimeError('SOLUSD has no recent usable closed broker candles')
        print(json.dumps({'symbol':'SOLUSD','symbol_id':info['symbol_id'],'closed_h1_bars':len(closed),
                         'latest_closed_at':datetime.fromtimestamp(max(r[0] for r in closed)+3600,timezone.utc).isoformat()}),flush=True)
    commands=[{'command':k,'description':v} for k,v in COMMANDS.items()]
    for scope in ({'type':'all_private_chats'},{'type':'chat','chat_id':uid}):
        web.telegram('setMyCommands',scope=scope,commands=commands)
        registered=web.telegram('getMyCommands',scope=scope)
        if {x['command'] for x in registered}!=set(COMMANDS):raise RuntimeError('Telegram command menu verification failed')
    with web.locked(uid) as (users,meta):
        current=users.get(str(uid))
        if current is None:raise RuntimeError('Owner alignment subscription is missing')
        before=set(current['pairs'])
        command(current,'/add SOLUSD')
        if set(current['pairs'])!=before|{'SOLUSD'}:raise RuntimeError('SOLUSD watchlist update failed')
        current['refresh']=True
        print(json.dumps({'owner_watchlist_count':len(current['pairs']),'requested_symbol_added':'SOLUSD',
                         'previous_pairs_preserved':True,'paused':current['paused'],'registered_commands':list(COMMANDS),
                         'orders_submitted':0,'live_handler_verified':True}),flush=True)


if __name__=='__main__':
    try:main()
    except Exception as exc:
        # Exception messages can contain credential-bearing URLs. Print only the type.
        print('Alignment command verification failed: '+type(exc).__name__,flush=True)
        raise SystemExit(1)
