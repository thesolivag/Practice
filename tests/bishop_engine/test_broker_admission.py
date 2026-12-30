from copy import deepcopy
from bishop.v2.broker_admission import verified_episode, commission_rate, commission_qualified_volume, objective_still_pending, objective_with_tick_tail
from bishop.v2.opportunities import episode_identity


def raw():
    ep=dict(id=episode_identity('NZDCAD','BUY','sponsor','reaction',('pool',)),
            sponsor_id='sponsor',reaction_level_id='reaction',liquidity_ids=['pool'],
            ready_at='2026-12-29T13:00:00+00:00',confirmation_bar_ids=['a','b'],policy='bishop_episode_v1')
    geometry=dict(instrument='NZDCAD',side='BUY',entry_ticks=77200,stop_ticks=77100,target_ticks=77400)
    return dict(order={**geometry,'details':{'bishop_episode':ep,'selection_policy':'bishop_episode_v1'}},
                setup={**geometry,'risk_profile':'confirmation_wick',
                       'details':{'bishop_episode':deepcopy(ep),'source_profile':'bishop_remodel'}})


def test_legacy_unverified_crossing_cannot_reach_standalone_broker():
    assert verified_episode({'order':{},'setup':{}}) is None
    good=raw()
    assert verified_episode(good)['id']==good['order']['details']['bishop_episode']['id']
    good['order']['target_ticks']+=1
    assert verified_episode(good) is None


def test_episode_identity_cannot_be_relabelled_to_bypass_broker_claim():
    value=raw();value['order']['details']['bishop_episode']['id']='new-model-id'
    assert verified_episode(value) is None


def closed(now=1000):
    return dict(status='CLOSED',closed_at=now,
                close_deals=[{'id':2}],deals=[{'id':1,'volume':141700000,'commission':-22.82},
                                            {'id':2,'volume':141700000,'commission':-22.81}])


def test_actual_nzdcad_tick_target_is_rejected_after_recorded_commission():
    rate=commission_rate([closed()],1001)
    assert abs(rate*141700000-45.63)<1e-8
    volume=commission_qualified_volume(100000,1,.77229,.77128,.77230,.6944,
                                       141700000,100000,100000,rate)
    assert volume==0


def test_fee_evidence_unknown_or_stale_is_not_free():
    assert commission_rate([],1000) is None
    assert commission_rate([closed()],1000+8*86400) is None
    assert commission_qualified_volume(100000,1,1.1,1.,1.2,1,10000000,100000,100000,None)==0


def test_volume_includes_roundtrip_fee_in_risk_budget():
    fee=.000001
    v=commission_qualified_volume(100000,1,1.1,1.09,1.12,1,10000000,100000,100000,fee)
    assert v>0
    assert v*((1.1-1.09)/100+fee)<=1000
    assert (v+100000)*((1.1-1.09)/100+fee)>1000


def test_broker_target_touch_and_return_still_rejects_placement():
    rows=[[0,110,125,105,110],[60,110,115,105,110]]
    assert not objective_still_pending(rows,'BUY',120,0,90)


def test_broker_history_must_cover_actual_admission_not_just_publication():
    safe=[[0,110,115,105,110],[60,110,115,105,110]]
    assert objective_still_pending(safe,'BUY',120,0,90)
    assert not objective_still_pending(safe[:1],'BUY',120,0,90)
    assert not objective_still_pending([safe[1]],'BUY',120,0,90)
    assert not objective_still_pending([],'BUY',120,0,90)


def test_broker_sell_objective_and_future_rows():
    assert not objective_still_pending([[0,100,110,89,100]],'SELL',90,0,30)
    assert objective_still_pending([[0,100,110,95,100],[60,100,110,85,100]],'SELL',90,0,30)


def test_complete_tick_tail_covers_missing_current_candle_without_guessing():
    rows=[[0,1.1,1.11,1.09,1.1]]
    assert objective_with_tick_tail(rows,[(89000,110000),(-1000,100)],False,'BUY',1.2,0,90)
    assert not objective_with_tick_tail(rows,[(89000,110000),(-1000,100)],True,'BUY',1.2,0,90)
    assert not objective_with_tick_tail([],[(89000,110000)],False,'BUY',1.2,0,90)


def test_tick_deltas_reveal_target_touch_then_return():
    rows=[[0,1.1,1.11,1.09,1.1]]
    assert not objective_with_tick_tail(rows,[(89000,110000),(-1000,10000)],False,'BUY',1.2,0,90)
    assert not objective_with_tick_tail(rows,[(89000,100000),(-1000,-10000)],False,'SELL',.9,0,90)


def test_tick_timestamps_and_missing_coverage_fail_closed():
    rows=[[0,1.1,1.11,1.09,1.1]]
    assert not objective_with_tick_tail(rows,[(91000,110000)],False,'BUY',1.2,0,90)
    assert not objective_with_tick_tail(rows,[(89000,110000),(1000,100)],False,'BUY',1.2,0,90)
    assert not objective_with_tick_tail(rows,[(59000,110000)],False,'BUY',1.2,0,90)


def test_actual_broker_delta_format_for_nzdcad_and_nzdjpy():
    for price,target in ((77193,.78),(8724500,88)):
        assert objective_with_tick_tail([],[(1798568214313,price),(-1206,2),(-400,-4)],
                                       False,'BUY',target,1798568160,1798568218.115)
