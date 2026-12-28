"""Exercise the actual command and inline-button paths used by both deployments."""
import copy
from contextlib import contextmanager
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slk import alignment_commands as C, alignment_bot as B
from webapp import alignment_routes as R


def message(users,text,uid=7):
    return C.handle(users,{'message':{'from':{'id':uid},'chat':{'id':uid,'type':'private'},'text':text}})


def tap(users,data,uid=7):
    return C.handle(users,{'callback_query':{'from':{'id':uid},'data':data,
        'message':{'chat':{'id':uid,'type':'private'}}}})


def test_worker_and_live_webhook_use_identical_lightweight_handlers():
    assert B.handle is R.handle is C.handle
    assert B.command is R.command is C.command
    assert B.panel is R.panel is C.panel
    assert {'add','remove','available','check','mode','scan','cancel'}<=C.COMMANDS.keys()
    assert {'SOLUSD','ETHUSD','BTCUSD','DVR75','DVR25'}<=set(C.AVAILABLE)


def test_all_advertised_commands_and_typed_symbol_flow_preserve_other_subscribers():
    users={}
    message(users,'/start',8);other=copy.deepcopy(users['8'])
    assert 'Started' in message(users,'/start')[1]
    state=users['7'];state['refresh']=False
    assert 'Choose a market' in message(users,'/add')[1]
    assert 'Type a symbol' in tap(users,'custom')[1]
    assert 'Added SOLUSD' in message(users,'sol')[1]
    assert 'SOLUSD' in state['pairs'] and state['refresh']
    assert 'Added ETHUSD' in message(users,'/add@AlignmentBot ETH')[1]
    assert 'Added BTCUSD' in message(users,'BTCUSD')[1]
    assert 'Scan pending' in message(users,'/check SOL')[1]
    state['last']['SOLUSD']={'status':'UP','at':'12-28 22:00 UTC','details':'W UP\nD UP\nH4 UP'}
    assert 'H4 UP' in message(users,'/check SOL/USD')[1]
    message(users,'/mode SOL W D');assert C.mode(state,'SOLUSD')=='W D'
    message(users,'/mode D 4H');assert C.mode(state,'ETHUSD')=='D H4'
    message(users,'/mode SOL RESET');assert C.mode(state,'SOLUSD')=='D H4'
    assert 'Default timeframes' in message(users,'/mode')[1]
    assert 'Active' in message(users,'/status')[1]
    assert 'Watching' in message(users,'/settings')[1]
    assert '/add SOLUSD' in message(users,'/help')[1]
    message(users,'/pause');assert state['paused'] and not state['refresh']
    assert message(users,'/scan')[1]=='Refresh queued.' and state['refresh']
    message(users,'/resume');assert not state['paused']
    assert 'Watching' in message(users,'/menu')[1]
    assert 'SOLUSD' in message(users,'/pairs')[1]
    assert 'Added XRPUSD' in message(users,'/add XRP')[1]
    assert 'Removed XRPUSD' in message(users,'/remove XRP')[1]
    assert 'XRPUSD' not in state['pairs']
    assert 'Page' in message(users,'/remove')[1]
    assert 'Page' in message(users,'/check')[1]
    assert 'Search: GBP' in message(users,'/available GBP')[1]
    message(users,'/cancel');assert not state.get('awaiting_symbol')
    message(users,'/stop');assert '7' not in users and users['8']==other


def test_search_rejects_unknown_symbols_without_silent_or_partial_changes():
    users={};message(users,'/start');state=users['7']
    before=copy.deepcopy(state['pairs'])
    reply=message(users,'/add SOLUSD MADEUP')[1]
    assert 'not found in the broker catalog' in reply and state['pairs']==before
    message(users,'/add SOLUSD')
    assert 'Added SOLUSD' in message(users,'/add SOLUSD')[1]
    assert list(state['pairs']).count('SOLUSD')==1
    assert 'SOLUSD' in message(users,'/available SOL')[1] or 'No matching markets left' in message(users,'/available SOL')[1]
    _,text,markup=message(users,'GBP')
    assert 'Search: GBP' in text
    assert any(b['callback_data']=='add GBPCAD' for row in markup['inline_keyboard'] for b in row)
    assert state['pairs']=={**before,'SOLUSD':None}


def test_catalog_and_large_watchlist_pages_stay_within_telegram_limits():
    state=C.initial();seen=set();action='catalog'
    while action:
        text,markup,_=C.panel(state,action)
        assert len(text.encode('utf-16-le'))//2<4096
        buttons=[b for row in markup['inline_keyboard'] for b in row]
        assert len(buttons)<=16 and all(len(b['callback_data'].encode())<=64 for b in buttons)
        seen.update(b['callback_data'][4:] for b in buttons if b['callback_data'].startswith('add '))
        action=next((b['callback_data'] for b in buttons if b['text']=='Next ›'),None)
    assert seen==set(C.AVAILABLE)
    state['pairs']=dict.fromkeys(C.AVAILABLE);state['last']={p:{'status':'UP','fresh':False,'data_as_of':'28 Dec 2026 22:00 UTC'} for p in C.AVAILABLE}
    for page in range((len(C.AVAILABLE)+C.PAGE_SIZE-1)//C.PAGE_SIZE):
        text,markup,_=C.panel(state,'pairs '+str(page))
        assert len(text)<3900 and 'last known' in text
    users={'7':state}
    for cmd in ('/mode W D','/pause','/resume','/status'):
        assert len(message(users,cmd)[1])<3900


def test_live_webhook_accepts_typed_reply_and_commits_before_refresh(monkeypatch):
    users={};message(users,'/start');users['7']['refresh']=False
    meta={'update':10};events=[]
    @contextmanager
    def locked(uid):
        yield users,meta
        events.append('committed')
    monkeypatch.setattr(R,'authenticate',lambda value:None)
    monkeypatch.setattr(R,'locked',locked)
    monkeypatch.setattr(R,'answer_callback',lambda *args:True)
    from webapp import alignment_refresh
    monkeypatch.setattr(alignment_refresh,'queue_refresh',lambda:events.append('refresh'))
    app=FastAPI();app.include_router(R.router)
    with TestClient(app) as client:
        callback={'update_id':11,'callback_query':{'from':{'id':7},'id':'cb','data':'custom',
            'message':{'chat':{'id':7,'type':'private'},'message_id':1}}}
        result=client.post('/telegram/alignment',json=callback).json()
        assert result['method']=='editMessageText' and 'Type a symbol' in result['text']
        events.clear()
        update={'update_id':12,'message':{'from':{'id':7},'chat':{'id':7,'type':'private'},'text':'SOLUSD'}}
        result=client.post('/telegram/alignment',json=update).json()
        assert result['method']=='sendMessage' and 'Added SOLUSD' in result['text']
        assert events==['committed','refresh'] and 'SOLUSD' in users['7']['pairs']
        assert client.post('/telegram/alignment',json=update).json()=={}
        assert meta['update']==12
