"""First-objective completion retires unfilled episodes, not filled positions."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from bishop.v2.opportunities import POLICY, first_objective_cancellation
from bishop.v2.simulation import Costs, simulate
from bishop.v2.types import Bar, Clock, Instrument, Order


T=datetime(2026,12,29,tzinfo=timezone.utc)
INST=Instrument('X','1','1',calendar_id='24x7_utc_v1',anchor_id='utc_epoch_v1')


def at(hour):
    return T+timedelta(hours=hour)


def order(*, side='BUY', published=0):
    return Order(id='order',setup_id='setup',instrument='X',tf='H1',
                 model='confirmation_bo',side=side,kind='LIMIT',
                 clock=Clock(at(published),at(published),at(published)),
                 entry_ticks=100,stop_ticks=90 if side=='BUY' else 110,
                 target_ticks=120 if side=='BUY' else 80,
                 expires_at=at(6),details={'selection_policy':POLICY,
                    'bishop_episode':{'id':'episode'},
                    'first_objective_ticks':120 if side=='BUY' else 80})


def bar(hour=0, *, o=110,h=125,l=105,c=115,available=None,complete=True,
        instrument='X'):
    return Bar(instrument,'H1',at(hour),at(hour+1),o,h,l,c,
               available_at=available or at(hour+1),complete=complete)


def cancel(o,bars,now,actions=()):
    return first_objective_cancellation(o,bars,INST,Costs(),at(now),actions=actions)


def action_time(action):
    from bishop.v2.types import utc
    return utc(action.get('available_at',action.get('at')))


def test_first_objective_completion_cancels_an_unfilled_limit():
    o=order();action=cancel(o,(bar(),),1)
    assert action is not None
    assert action['kind']=='CANCEL' and action['order_id']==o.id
    assert action_time(action)==at(1)


def test_objective_cancellation_prevents_a_later_retrace_fill():
    o=order();bars=(bar(),bar(1,o=115,h=119,l=99,c=110))
    assert simulate((o,),bars,INST,Costs(),at(2))['observations'][0]['fill_ticks'] is not None
    action=cancel(o,bars,2)
    result=simulate((o,),bars,INST,Costs(),at(2),actions=(action,))
    assert result['observations'][0]['status']=='CANCELLED'
    assert result['observations'][0]['fill_ticks'] is None


def test_cancellation_does_not_rewrite_geometry():
    o=order();before=(o.entry_ticks,o.stop_ticks,o.target_ticks,o.clock,o.expires_at,o.details)
    action=cancel(o,(bar(),),1)
    assert action is not None
    assert before==(o.entry_ticks,o.stop_ticks,o.target_ticks,o.clock,o.expires_at,o.details)


def test_already_filled_trade_is_not_cancelled_at_its_target():
    o=order();bars=(bar(o=105,h=110,l=99,c=105),bar(1))
    assert cancel(o,bars,2) is None


def test_target_and_entry_in_one_ambiguous_candle_do_not_imply_unfilled():
    assert cancel(order(),(bar(l=95),),1) is None


def test_target_before_order_publication_is_not_a_new_cancellation():
    bars=(bar(),bar(1,o=110,h=115,l=105,c=110))
    assert cancel(order(published=1),bars,2) is None


def test_future_target_bar_cannot_leak_into_an_earlier_decision():
    bars=(bar(o=110,h=115,l=105,c=110),bar(1))
    assert cancel(order(),bars,1) is None


def test_target_not_published_yet_cannot_cancel():
    assert cancel(order(),(bar(available=at(3)),),1) is None


def test_late_target_publication_uses_receipt_clock_for_cancellation():
    action=cancel(order(),(bar(available=at(3)),),3)
    # A late receipt may make execution status unresolvable; it must never
    # backdate cancellation to a time before the evidence was available.
    assert action is None or action_time(action)==at(3)


def test_legacy_order_is_preserved_by_this_specific_management_rule():
    assert cancel(replace(order(),details={}), (bar(),),1) is None


def test_existing_cancellation_does_not_produce_another_action():
    old={'kind':'CANCEL','order_id':'order','available_at':at(1)}
    bars=(bar(o=110,h=115,l=105,c=110),bar(1))
    assert cancel(order(),bars,2,actions=(old,)) is None


def test_expired_limit_is_not_reclassified_as_objective_cancellation():
    o=replace(order(),expires_at=at(1))
    bars=(bar(o=110,h=115,l=105,c=110),bar(1))
    assert cancel(o,bars,2) is None


def test_sell_objective_completion_is_symmetric():
    o=order(side='SELL')
    action=cancel(o,(bar(o=90,h=95,l=75,c=85),),1)
    assert action is not None and action['kind']=='CANCEL'
    assert action_time(action)==at(1)


def test_incomplete_candle_cannot_retire_an_unfilled_episode():
    assert cancel(order(),(bar(complete=False),),1) is None


def test_unrelated_market_cannot_retire_this_order():
    assert cancel(order(),(bar(instrument='OTHER'),),1) is None


def test_unobserved_execution_gap_cannot_be_treated_as_proven_pending():
    # The limit could have filled in the missing first hour. A later target
    # observation cannot establish that there is only an unfilled limit.
    assert cancel(order(),(bar(1),),2) is None
