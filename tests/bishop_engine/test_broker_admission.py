from copy import deepcopy
from bishop.v2.broker_admission import verified_episode, commission_rate, commission_qualified_volume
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
