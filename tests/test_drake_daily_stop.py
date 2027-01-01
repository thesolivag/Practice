"""Model eligibility and broker money must stay distinct across polls and restarts."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'drake_paper'/'paper'))
import gold_signals as G
import ic_trader as I
from ctrader.framing import oa
from ctrader.tokens import MemorySettings

DAY=20816
NOW=DAY*1440+9*60
PLAN=dict(side=1,entry=3600.,sl=3595.,tp=3605.,leg=10.)


def trade(status='closed',r=-1.,att=1):
    return dict(PLAN,status=status,r=r,att=att,t=NOW-10,t_exit=NOW-1 if status=='closed' else None)


def test_model_loss_allows_reentry_even_if_broker_has_no_fill(monkeypatch):
    monkeypatch.setattr(G,'armed_legs',lambda *a:[PLAN])
    monkeypatch.setattr(G,'first_ok',lambda *a:False)
    D=SimpleNamespace(c=[3602.])
    assert G.setups_now(D,DAY,NOW,first=True,model_trades=[])==[]
    assert G.setups_now(D,DAY,NOW,first=True,model_trades=[trade()])==[PLAN]


@pytest.mark.parametrize('trades',[[trade(r=.9)],[trade(status='open',r=.5)],
                                  [trade(att=a) for a in range(1,5)]])
def test_finished_or_open_model_never_generates_late_catchup_order(monkeypatch,trades):
    monkeypatch.setattr(G,'armed_legs',lambda *a:pytest.fail('Model already blocks new entries'))
    assert G.setups_now(None,DAY,NOW,first=False,model_trades=trades)==[]


def test_model_stop_persists_restart_and_stale_feed_but_not_next_day():
    st={}
    assert G.model_day_stop(st,DAY,[trade(status='open',r=.5)]) is None
    assert G.model_day_stop(st,DAY,[trade(r=.9,att=2)])=='model first win'
    restored=json.loads(json.dumps(st))
    assert G.model_day_stop(restored,DAY,[],authoritative=False)=='model first win'
    assert G.model_day_stop(restored,DAY,[])=='model first win'
    assert G.model_day_stop(restored,DAY+1,[]) is None
    assert next(iter(st['model_day_stops'].values()))['attempt']==2


def test_secondary_feed_cannot_create_ic_session_stop():
    st={}
    assert G.model_day_stop(st,DAY,[trade(r=1.)],authoritative=False) is None
    assert not st['model_day_stops']


def test_model_attempt_limit_latches_after_four_closed_losses():
    assert G.model_day_stop({},DAY,[trade(att=a) for a in range(1,5)])=='model attempts used'


class Broker:
    account_id=7
    def __init__(self,orders=None,positions=None):
        self.orders=list(orders or []);self.positions=list(positions or [])
        self.placed=[];self.cancelled=[];self.closed=[]
    def get_positions(self):return self.positions
    def get_orders(self):return self.orders
    def place_limit_order(self,*a,**kw):
        self.placed.append((a,kw));return dict(order_id=100,status='PENDING')
    def cancel_order(self,oid,**kw):self.cancelled.append(oid)
    def close_position(self,pid,**kw):self.closed.append(pid)


def pending(oid=1,side='BUY',entry=3600.,label='DRAKE'):
    return dict(order_id=oid,label=label,type='LIMIT',side=side,limit_price=entry,
                stop_loss=3595.,take_profit=3605.,volume=2000)


def executor(monkeypatch,broker,history=None):
    a=dict(login=123,env='demo',on=True,maxlot=5)
    ex=I.Executor(lambda t:True,settings=MemorySettings({'drake_accounts':json.dumps({'demo1':a})}))
    monkeypatch.setattr(ex,'client',lambda *a:broker)
    monkeypatch.setattr(ex,'_history',lambda *a:history or {})
    return ex


def forbidden(*a,**kw):pytest.fail('Daily stop must not evaluate new entries')


def test_model_win_cancels_only_owned_pending_before_failed_history(monkeypatch):
    b=Broker([pending(),pending(2,label='ANOTHER_BOT')])
    ex=executor(monkeypatch,b)
    def broken(*a):raise RuntimeError('history unavailable')
    monkeypatch.setattr(ex,'_history',broken)
    ex.step(None,DAY,NOW,forbidden,100,60,model_stop='model first win')
    assert b.cancelled==[1] and not b.placed and not b.closed


@pytest.mark.parametrize('have_matching',[True,False])
def test_open_paper_trade_keeps_only_preexisting_exact_order_and_never_backfills(monkeypatch,have_matching):
    orders=[pending(2,entry=3601.)]
    if have_matching:orders.insert(0,pending())
    b=Broker(orders);ex=executor(monkeypatch,b)
    ex.step(None,DAY,NOW,forbidden,100,60,model_open=trade(status='open'))
    assert b.cancelled==[2] and not b.placed


def test_broker_win_is_latched_and_next_day_still_can_trade(monkeypatch):
    b=Broker();history={9:dict(closed=True,net=97.13,close_t=1000,side='SELL',entry=3600.,
                             open_t=500,exit=3595.)}
    ex=executor(monkeypatch,b,history)
    ex.step(None,DAY,NOW,forbidden,100,60)
    restored=json.loads(json.dumps(ex.seen))
    ex.bind(restored);history.clear()
    b.orders=[pending()]
    ex.step(None,DAY,NOW+1,forbidden,100,60)
    assert not b.placed and b.cancelled==[1]
    b.orders=[]
    ex.step(None,DAY+1,NOW+1440,lambda *a,**kw:[PLAN],100,60)
    assert len(b.placed)==1


def test_model_reentry_does_not_recover_losses_never_taken_at_broker(monkeypatch):
    b=Broker();ex=executor(monkeypatch,b)
    ex.step(None,DAY,NOW,lambda *a,**kw:[PLAN],100,60,model_attempt=2)
    assert b.placed[0][0][2]==round(I.lots_for(0,100,5,5)[0]*10000)


def test_model_stop_does_not_close_existing_protected_broker_position(monkeypatch):
    pos=dict(position_id=8,label='DRAKE',side='BUY',volume=2000,price=3600.,
             stop_loss=3595.,take_profit=3605.,open_time=1000)
    b=Broker([pending()],positions=[pos]);ex=executor(monkeypatch,b)
    ex.step(None,DAY,NOW,forbidden,100,60,model_stop='model first win')
    assert b.cancelled==[1] and not b.closed and not b.placed


@pytest.mark.parametrize('which',['orders','deals'])
def test_incomplete_history_is_never_interpreted_as_no_win(which):
    ex=I.Executor(lambda t:True,settings=MemorySettings())
    order=SimpleNamespace(positionId=9,tradeData=SimpleNamespace(label='DRAKE'),
                          HasField=lambda field:False)
    def request(req):
        if isinstance(req,oa.ProtoOAOrderListReq):
            return SimpleNamespace(order=[order],hasMore=which=='orders')
        return SimpleNamespace(deal=[],hasMore=True)
    with pytest.raises(RuntimeError,match='Incomplete broker'):
        ex._history(SimpleNamespace(account_id=7,request=request),0,2000)


@pytest.mark.parametrize('model_error',[False,True])
def test_live_session_checks_and_saves_stop_before_paper_delivery(monkeypatch,model_error):
    from datetime import datetime,timezone
    import pandas as pd
    calls=[];st={'sent':[]}
    clock=iter([datetime(2026,12,29,8,0,tzinfo=timezone.utc),
                datetime(2026,12,29,12,25,tzinfo=timezone.utc)])
    class Clock:
        @staticmethod
        def now(tz):return next(clock)
    def step(*a,**kw):
        calls.append('broker')
        assert kw['entries_allowed'] is (not model_error)
        assert kw['model_stop']==(None if model_error else 'model first win')
    ex=SimpleNamespace(bind=lambda s:None,step=step,close_all=lambda:None)
    def trades(*a):
        if model_error:raise ValueError('incomplete model data')
        return [trade(r=.9,att=2)]
    frame=pd.DataFrame({'time':pd.to_datetime(['2026-12-29T07:59']),'close':[3600.]})
    monkeypatch.setattr(G,'EXEC',ex);monkeypatch.setattr(G,'datetime',Clock)
    monkeypatch.setattr(G,'start_exec',lambda:None);monkeypatch.setattr(G,'load_state',lambda:st)
    monkeypatch.setattr(G,'save_state',lambda *a:calls.append('save'))
    monkeypatch.setattr(G,'poll_commands',lambda st:False)
    monkeypatch.setattr(G,'LiveFeed',lambda:SimpleNamespace(refresh=lambda:frame,ic=True))
    monkeypatch.setattr(G,'build',lambda df:None);monkeypatch.setattr(G,'now_chart_min',lambda:NOW)
    monkeypatch.setattr(G,'live_trades',trades)
    monkeypatch.setattr(G,'events',lambda *a:[('paper-event','text')])
    monkeypatch.setattr(G,'send_event',lambda *a:calls.append('paper') or True)
    monkeypatch.setattr(G.time,'sleep',lambda s:None)
    G.live('12:25',False)
    if not model_error:
        assert calls[:3]==['broker','save','paper']
        assert G.model_day_stop(st,DAY,[],authoritative=False)=='model first win'
    else:assert calls[:2]==['broker','paper']
