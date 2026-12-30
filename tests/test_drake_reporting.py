"""Regression checks for paper-vs-broker reporting, chart delivery and feed recovery."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

PAPER = Path(__file__).resolve().parents[1] / 'drake_paper' / 'paper'
sys.path.insert(0, str(PAPER))
import gold_signals as G
import ic_trader as I
from ctrader.client import CTraderClient, CTraderError, TradingRefused
from ctrader.tokens import MemorySettings
from ctrader.framing import oa, model


def data():
    frame=pd.DataFrame({'time':pd.date_range('2026-12-28T04:00', periods=240, freq='min')})
    frame['open']=3600+np.sin(np.arange(len(frame))*.11)*2
    frame['close']=frame.open+.2
    frame['high']=frame.close+.5
    frame['low']=frame.open-.5
    return G.build(frame)


def test_view_scope_reads_accounts_but_refuses_order_before_io():
    c=CTraderClient(env='demo',client_id='x',client_secret='y',settings=MemorySettings({'ctrader_access_token':'private'}))
    response=oa.ProtoOAGetAccountListByAccessTokenRes(permissionScope=model.SCOPE_VIEW)
    c.request=lambda req: response
    assert c.get_accounts()==[] and c.permission_scope=='SCOPE_VIEW'
    with pytest.raises(TradingRefused, match='scope=trading'):
        c.place_limit_order('XAUUSD','BUY',100,3000,client_order_id='test')
    # A local kill switch still permits broker-side protection/exit management.
    c.permission_scope='SCOPE_TRADE'
    c.settings.set('kill_switch','on')
    c.check_can_trade(opening=False)


def test_trade_scope_can_pass_normal_safety_checks():
    c=CTraderClient(env='demo',client_id='x',client_secret='y',settings=MemorySettings({'ctrader_access_token':'private'}))
    c.request=lambda req:oa.ProtoOAGetAccountListByAccessTokenRes(permissionScope=model.SCOPE_TRADE)
    c.get_accounts();c.check_can_trade()
    assert c.permission_scope=='SCOPE_TRADE'


def test_permission_failure_is_reported_once_without_claiming_a_fill(monkeypatch):
    sent=[]
    ex=I.Executor(sent.append,settings=MemorySettings({'drake_accounts':json.dumps({'demo1':{'env':'demo'}})}))
    def denied(*a,**k): raise CTraderError('UNKNOWN_ERROR','TRADE permission required')
    monkeypatch.setattr(ex,'_step_one',denied)
    ex.step(None,0,0,None,100,60);ex.step(None,0,0,None,100,60)
    assert len(sent)==1
    assert 'TRADE_PERMISSION_REQUIRED' in sent[0] and 'scope=trading' in sent[0]
    assert 'No broker trade confirmed' in sent[0] and 'WIN' not in sent[0]


def test_paper_win_text_cannot_be_confused_with_broker_win(monkeypatch):
    tr=dict(side=-1,entry=3601.89,sl=3606.06,tp=3597.73,t=29974094,t_exit=29974114,
            att=1,status='closed',why='tp',r=.94)
    monkeypatch.setattr(G,'live_trades',lambda D,d,p,n:[] if p is G.FILT else [tr])
    d=tr['t']//1440
    D=SimpleNamespace(D=SimpleNamespace(index=[]))
    messages=G.events(D,d,tr['t_exit'])
    assert any('(PAPER) | WIN' in text for _,text in messages)


@pytest.mark.parametrize('kind',['setup','entry','exit'])
def test_paper_images_send_even_when_no_broker_order_exists(monkeypatch,kind):
    D=data();n=int(D.t[-1])+1;d=n//1440;ds=G.RP.tstr(d*1440)[:10]
    tr=dict(side=-1,entry=3601.89,sl=3606.06,tp=3597.73,t=n-20,t_exit=n-1,att=1,status='closed',why='tp')
    monkeypatch.setattr(G,'live_trades',lambda *a:[tr])
    photos=[]
    monkeypatch.setattr(G,'send_photo',lambda png,text:photos.append((png,text)) or True)
    monkeypatch.setattr(G,'send',lambda text:pytest.fail('Expected a chart'))
    event=ds+'-S-1-1' if kind=='setup' else ds+'-H-1-'+kind
    assert G.send_event(D,d,n,{ds:{'-1':tr}},event,'PAPER test')
    assert photos[0][0].startswith(b'\x89PNG\r\n\x1a\n')
    assert len(photos[0][0])>10000
    assert 'not a confirmed cTrader order' in photos[0][1]


def test_failed_image_upload_falls_back_to_labelled_paper_text(monkeypatch):
    D=data();n=int(D.t[-1])+1;d=n//1440;ds=G.RP.tstr(d*1440)[:10]
    row=dict(side=-1,entry=3601.89,sl=3606.06,tp=3597.73,t=n)
    monkeypatch.setattr(G,'send_photo',lambda *a:False)
    texts=[];monkeypatch.setattr(G,'send',lambda t:texts.append(t) or True)
    assert G.send_event(D,d,n,{ds:{'-1':row}},ds+'-S-1-1','SETUP (paper)')
    assert len(texts)==1 and 'PAPER simulation' in texts[0]


def test_broker_charts_cover_pending_filled_and_closed_with_real_ids(monkeypatch):
    D=data();now=int(D.t[-1])+1;d=now//1440
    a=dict(login=123,env='demo',on=True,risk=None,maxlot=5,daylimit=None)
    positions=[];history={};calls=[];photos=[]
    class Broker:
        account_id=7
        def get_positions(self):return positions
        def get_orders(self):return []
        def place_limit_order(self,symbol,side,volume,price,stop_loss=None,take_profit=None,client_order_id=None,
                              label='SLK',allow_live=False,max_volume=None,expiry=None):
            calls.append((symbol,side,volume,expiry,max_volume));return {'order_id':800,'status':'PENDING'}
    broker=Broker()
    ex=I.Executor(lambda t:True,settings=MemorySettings({'drake_accounts':json.dumps({'demo1':a})}),
                  photo=lambda p,t:photos.append((p,t)) or True)
    monkeypatch.setattr(ex,'client',lambda *a:broker)
    monkeypatch.setattr(ex,'_history',lambda *a:history)
    plans=lambda *a,**k:[dict(side=-1,entry=3602.10,sl=3606.06,tp=3598.14)]
    ex.step(D,d,now,plans,100,60)
    assert len(calls)==1 and calls[0][2]==2600 and calls[0][4]==50000
    assert 'cTrader order 800' in photos[0][1]
    position=dict(position_id=900,label='DRAKE',side='SELL',volume=2600,price=3602.10,
                  stop_loss=3606.06,take_profit=3598.14,open_time=(now-60-5)*60000)
    positions.append(position)
    history[900]=dict(closed=False,net=-.91,side='SELL',entry=3602.10,open_t=position['open_time'],close_t=None)
    ex.step(D,d,now+1,plans,100,60)
    positions.clear();history[900].update(closed=True,net=100,close_t=(now-60+1)*60000,exit=3598.14)
    ex.step(D,d,now+2,plans,100,60)
    assert len(calls)==1 and len(photos)==3
    assert 'FILLED' in photos[1][1] and 'cTrader position 900' in photos[1][1]
    assert 'CLOSED' in photos[2][1] and 'WIN $+100.00' in photos[2][1]
    assert all(p.startswith(b'\x89PNG') for p,_ in photos)


def test_deriv_or_stale_feed_cannot_open_broker_orders(monkeypatch):
    a=dict(login=123,env='demo',on=True,maxlot=5)
    ex=I.Executor(lambda t:True,settings=MemorySettings({'drake_accounts':json.dumps({'demo1':a})}))
    broker=SimpleNamespace(get_positions=lambda:[],get_orders=lambda:[])
    monkeypatch.setattr(ex,'client',lambda *a:broker);monkeypatch.setattr(ex,'_history',lambda *a:{})
    def forbidden(*a,**k):pytest.fail('Never evaluate entries on a secondary/stale feed')
    ex.step(None,0,500,forbidden,100,60,entries_allowed=False)


def test_temporary_ic_failure_recovers_in_same_session(monkeypatch):
    frame=pd.DataFrame({'time':pd.to_datetime(['2026-12-28T08:00']), 'close':[3600.]})
    clock=[0.];attempts=[];messages=[]
    monkeypatch.setattr(G.time,'monotonic',lambda:clock[0])
    monkeypatch.setattr(G,'EXEC',SimpleNamespace(accounts=lambda:{'demo1':{'on':True}}))
    monkeypatch.setattr(G,'send',messages.append)
    def primary():
        attempts.append(1)
        if len(attempts)==1:raise ConnectionError('transient')
        return SimpleNamespace(refresh=lambda:frame)
    monkeypatch.setattr(G,'ICFeed',primary)
    monkeypatch.setattr(G,'Feed',lambda:SimpleNamespace(refresh=lambda:frame))
    feed=G.LiveFeed();feed.refresh()
    assert not feed.ic
    clock[0]=20;feed.refresh();assert len(attempts)==1
    clock[0]=61;feed.refresh();assert feed.ic and len(attempts)==2
    assert any('restored' in x for x in messages)


def test_trade_closed_between_polls_recovers_chart_levels_from_broker_orders(monkeypatch):
    ex=I.Executor(lambda t:True,settings=MemorySettings())
    order=model.ProtoOAOrder(orderId=1,orderType=model.LIMIT,orderStatus=model.ORDER_STATUS_FILLED,
                             tradeData=model.ProtoOATradeData(symbolId=1,volume=2600,tradeSide=model.SELL,label='DRAKE'),
                             positionId=900,stopLoss=3606.06,takeProfit=3598.14,executedVolume=2600)
    opened=model.ProtoOADeal(dealId=1,orderId=1,positionId=900,volume=2600,filledVolume=2600,
                             symbolId=1,createTimestamp=1000,executionTimestamp=1000,executionPrice=3602.1,
                             tradeSide=model.SELL,dealStatus=model.FILLED,commission=-91,moneyDigits=2)
    closed=model.ProtoOADeal(dealId=2,orderId=2,positionId=900,volume=2600,filledVolume=2600,
                             symbolId=1,createTimestamp=2000,executionTimestamp=2000,executionPrice=3598.14,
                             tradeSide=model.BUY,dealStatus=model.FILLED,commission=-91,moneyDigits=2)
    closed.closePositionDetail.CopyFrom(model.ProtoOAClosePositionDetail(entryPrice=3602.1,grossProfit=10296,
        swap=0,commission=-91,balance=10000000,quoteToDepositConversionRate=1,closedVolume=2600,moneyDigits=2))
    def request(req):
        return SimpleNamespace(order=[order]) if isinstance(req,oa.ProtoOAOrderListReq) else SimpleNamespace(deal=[opened,closed])
    broker=SimpleNamespace(account_id=7,request=request)
    h=ex._history(broker,0,3000)[900]
    assert h['sl']==3606.06 and h['tp']==3598.14 and h['closed']
    assert h['net']==pytest.approx(101.14)


def test_broker_execution_does_not_wait_for_paper_chart_upload(monkeypatch):
    from datetime import datetime,timezone
    calls=[];clock=iter([datetime(2026,12,28,8,0,tzinfo=timezone.utc),datetime(2026,12,28,12,25,tzinfo=timezone.utc)])
    class Clock:
        @staticmethod
        def now(tz):return next(clock)
    frame=pd.DataFrame({'time':pd.to_datetime(['2026-12-28T07:59']), 'close':[3600.]})
    ex=SimpleNamespace(bind=lambda s:None,step=lambda *a,**k:calls.append(('broker',k['entries_allowed'])),close_all=lambda:None)
    monkeypatch.setattr(G,'EXEC',ex);monkeypatch.setattr(G,'datetime',Clock)
    monkeypatch.setattr(G,'start_exec',lambda:None);monkeypatch.setattr(G,'load_state',lambda:{'sent':[]})
    monkeypatch.setattr(G,'save_state',lambda *a:None);monkeypatch.setattr(G,'poll_commands',lambda st:False)
    monkeypatch.setattr(G,'LiveFeed',lambda:SimpleNamespace(refresh=lambda:frame,ic=True))
    monkeypatch.setattr(G,'build',lambda df:object());monkeypatch.setattr(G,'now_chart_min',lambda:29974140)
    monkeypatch.setattr(G,'live_trades',lambda *a:[])
    monkeypatch.setattr(G,'events',lambda *a:[('paper-event','text')])
    monkeypatch.setattr(G,'send_event',lambda *a:calls.append(('paper',True)) or True)
    monkeypatch.setattr(G.time,'sleep',lambda s:None)
    G.live('12:25',False)
    assert calls==[('broker',True),('paper',True)]
