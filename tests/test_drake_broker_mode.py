"""cTrader mode emits broker-confirmed trades, never a parallel paper account."""
import json
from datetime import datetime,timezone
from pathlib import Path
import sys
from types import SimpleNamespace

import pandas as pd
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'drake_paper'/'paper'))
import gold_signals as G
import ic_trader as I
from ctrader.tokens import MemorySettings


@pytest.mark.parametrize('family',['read','H-1-entry','H-1-exit','F-entry','F-exit-1:1','S1-1','summary'])
def test_trade_mode_cannot_emit_paper_fills_results_setups_or_summaries(monkeypatch,family):
    monkeypatch.setenv('DRAKE_TRADE','1')
    monkeypatch.setattr(G,'live_trades',lambda *a:pytest.fail('No paper reporting in cTrader mode'))
    monkeypatch.setattr(G,'send',lambda *a:pytest.fail('No paper message'))
    monkeypatch.setattr(G,'send_photo',lambda *a:pytest.fail('No paper photo'))
    assert G.events(None,20817,20817*1440+1100,{})==[]
    assert not G.send_event(None,20817,20817*1440+1100,{},'2026-12-30-'+family,'paper')


def run_one_poll(monkeypatch,ex,state,feed_failure=False):
    monkeypatch.setenv('DRAKE_TRADE','1')
    clock=iter([datetime(2026,12,30,7,4,tzinfo=timezone.utc),
                datetime(2026,12,30,12,25,tzinfo=timezone.utc)])
    class Clock:
        @staticmethod
        def now(tz):return next(clock)
    frame=pd.DataFrame({'time':pd.to_datetime(['2026-12-30T07:03']),'close':[3565.26]})
    nt=int(pd.Timestamp('2026-12-30T07:04').timestamp()//60)+G.OFF
    model=dict(side=1,entry=3565.30,sl=3557.92,tp=3572.68,status='open',r=0.,att=1,t=nt-1)
    saved=[]
    monkeypatch.setattr(G,'datetime',Clock);monkeypatch.setattr(G,'EXEC',ex)
    monkeypatch.setattr(G,'start_exec',lambda:None);monkeypatch.setattr(G,'load_state',lambda:state)
    monkeypatch.setattr(G,'save_state',lambda s,p:saved.append(json.loads(json.dumps(s))))
    monkeypatch.setattr(G,'poll_commands',lambda st:False)
    def refresh():
        if feed_failure:raise ConnectionError('candle outage')
        return frame
    monkeypatch.setattr(G,'LiveFeed',lambda:SimpleNamespace(refresh=refresh,ic=True))
    monkeypatch.setattr(G,'build',lambda df:None);monkeypatch.setattr(G,'now_chart_min',lambda:nt)
    monkeypatch.setattr(G,'live_trades',lambda *a:[model])
    monkeypatch.setattr(G,'events',lambda *a:pytest.fail('Must not evaluate the parallel paper account'))
    monkeypatch.setattr(G.time,'sleep',lambda *a:None)
    G.live('12:25',False)
    return saved


@pytest.mark.parametrize('feed_failure',[False,True])
def test_screenshot_first_fill_produces_one_actual_trade_not_two_accounts(monkeypatch,feed_failure):
    messages=[]
    a=dict(login=123,env='demo',on=True,maxlot=5)
    pos=dict(position_id=715243946,label='DRAKE',side='BUY',volume=1400,price=3565.26,
             stop_loss=3557.92,take_profit=3572.68,open_time=1798614237468)
    broker=SimpleNamespace(get_positions=lambda:[pos],get_orders=lambda:[],close=lambda:None)
    ex=I.Executor(messages.append,settings=MemorySettings({'drake_accounts':json.dumps({'demo1':a})}))
    monkeypatch.setattr(ex,'client',lambda *a:broker)
    monkeypatch.setattr(ex,'_history',lambda *a:{715243946:dict(closed=False,net=-1.5)})
    st={'sent':[]};saved=run_one_poll(monkeypatch,ex,st,feed_failure=feed_failure)
    assert len(messages)==1
    assert 'FILLED BUY 0.14' in messages[0] and '3565.26' in messages[0]
    assert 'cTrader position 715243946' in messages[0] and 'paper' not in messages[0].lower()
    assert saved[-1]['exec_seen']['demo1']['pos']==[715243946]
    assert saved[-1]['reporting_mode']=='ctrader' and saved[-1]['broker_reporting_version']==2
    # A process restart with persisted execution state cannot repeat the broker fill.
    ex.bind(json.loads(json.dumps(st['exec_seen'])))
    ex._step_one('demo1',a,None,20817,20817*1440+485,lambda *a,**kw:[],100,60)
    assert len(messages)==1


def test_executor_failure_never_falls_back_to_paper_trading(monkeypatch):
    st={'sent':[]}
    saved=run_one_poll(monkeypatch,None,st)
    assert not st['sent'] and saved[-1]['reporting_mode']=='ctrader'


def test_broker_mode_feed_outage_never_fetches_deriv_and_reconnects(monkeypatch):
    monkeypatch.setenv('DRAKE_TRADE','1')
    monkeypatch.setattr(G,'EXEC',SimpleNamespace(accounts=lambda:{'demo1':{'on':True}}))
    monkeypatch.setattr(G,'Feed',lambda:pytest.fail('No Deriv fallback in cTrader mode'))
    clock=[0.];monkeypatch.setattr(G.time,'monotonic',lambda:clock[0])
    messages=[];monkeypatch.setattr(G,'send',messages.append)
    def unavailable():raise ConnectionError('unavailable')
    monkeypatch.setattr(G,'ICFeed',unavailable)
    feed=G.LiveFeed()
    with pytest.raises(RuntimeError,match='paper fallback disabled'):feed.refresh()
    assert len(messages)==1 and 'New broker entries are paused' in messages[0]
    frame=pd.DataFrame({'time':pd.to_datetime(['2026-12-30T07:03']),'close':[3565.26]})
    monkeypatch.setattr(G,'ICFeed',lambda:SimpleNamespace(refresh=lambda:frame))
    clock[0]=61
    assert feed.refresh() is frame and feed.ic
    assert 'restored' in messages[-1] and 'paper results' not in messages[-1]


def test_selftest_with_disconnected_executor_cannot_claim_paper_bot_online(monkeypatch):
    monkeypatch.setenv('DRAKE_TRADE','1')
    monkeypatch.setattr(G,'EXEC',None);monkeypatch.setattr(G,'start_exec',lambda:None)
    monkeypatch.setattr(G,'Feed',lambda:pytest.fail('No paper feed'))
    messages=[];monkeypatch.setattr(G,'send',messages.append)
    G.selftest()
    assert len(messages)==1 and 'connection unavailable' in messages[0]
    assert 'No order submitted' in messages[0]


def test_unavailable_executor_reports_block_once_without_paper_fallback(monkeypatch):
    monkeypatch.setenv('DRAKE_TRADE','1');monkeypatch.setattr(G,'EXEC',None)
    monkeypatch.setattr(G,'Feed',lambda:pytest.fail('No simulation fallback'))
    messages=[];monkeypatch.setattr(G,'send',messages.append)
    feed=G.LiveFeed()
    for _ in range(2):
        with pytest.raises(RuntimeError):feed.refresh()
    assert len(messages)==1 and 'No new orders can be submitted' in messages[0]


def test_help_describes_the_actual_trading_mode(monkeypatch):
    monkeypatch.setenv('DRAKE_TRADE','1');monkeypatch.setenv('TELEGRAM_CHAT_ID','123')
    monkeypatch.setattr(G,'EXEC',None)
    messages=[];monkeypatch.setattr(G,'send',messages.append)
    monkeypatch.setattr(G,'tg_api',lambda *a:{'ok':True,'result':[
        {'update_id':1,'message':{'chat':{'id':123},'text':'/help'}}]})
    assert G.poll_commands({})
    assert len(messages)==1 and 'Drake cTrader bot' in messages[0]
    assert 'paper bot' not in messages[0]


def test_candle_outage_still_cancels_stale_pending_without_paper_fallback(monkeypatch):
    messages=[];cancelled=[]
    a=dict(login=123,env='demo',on=True,maxlot=5)
    order=dict(order_id=9,label='DRAKE',type='LIMIT',side='BUY',limit_price=3565.30,
               stop_loss=3557.92,take_profit=3572.68,volume=1400)
    broker=SimpleNamespace(get_positions=lambda:[],get_orders=lambda:[order],
                           cancel_order=lambda oid,**kw:cancelled.append(oid))
    ex=I.Executor(messages.append,settings=MemorySettings({'drake_accounts':json.dumps({'demo1':a})}))
    monkeypatch.setattr(ex,'client',lambda *a:broker);monkeypatch.setattr(ex,'_history',lambda *a:{})
    monkeypatch.setattr(G,'EXEC',ex);monkeypatch.setattr(G,'now_chart_min',lambda:20817*1440+485)
    monkeypatch.setattr(G,'save_state',lambda *a:None)
    G.broker_without_feed({'sent':[]},False)
    assert cancelled==[9] and len(messages)==1 and 'DELETED' in messages[0]
