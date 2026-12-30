"""Causal opportunity admission; these checks do not award teacher matches."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from bishop.v2.opportunities import EpisodeSelection, episode_identity
from bishop.v2.types import Bar, Clock, Setup


def at(hour):
    return datetime(2026, 12, 29, hour, tzinfo=timezone.utc)


def bar(hour, *, high=77300, low=77100, instrument='NZDCAD',
        available=None, tf='H1'):
    opening=(high+low)//2
    return Bar(instrument, tf, at(hour), at(hour+1), opening, high, low,
               opening, available or at(hour+1), 'ctrader:'+instrument, '1')


def setup(*, ident='one', model='oc_break_retest', tf='H1', hour=16,
          instrument='NZDCAD', side='BUY', entry=77200, stop=77100,
          target=77400, pools=('irl-one',), ready=13, story='story-one'):
    episode=episode_identity(instrument, side, 'h4-break', 'h4-reaction', pools)
    details={
        'bishop_episode':{
            'id':episode, 'ready_at':at(ready).isoformat(),
            'sponsor_id':'h4-break', 'reaction_level_id':'h4-reaction',
            'liquidity_ids':pools, 'confirmation_bar_ids':('a','b'),
            'policy':'bishop_episode_v1',
        },
        'confirmation_protection_bar_ids':('a','b'),
        'confirmation_protection_policy':'current_adjacent_engulf_pair_v1',
        'study_stop_policy':'current_confirmation_episode_v1',
        'target_plan':{
            'selected_objective_proofs':({
                'id':'target-proof', 'status':'KNOWN', 'tf':'H4',
                'side':side, 'instrument':instrument, 'sponsor_id':'h4-break',
                'objective_kind':'KL', 'objective_ref_id':'exit-level',
                'objective_price_ticks':target,
                'available_at':at(ready).isoformat(),
                'objective_available_at':at(ready).isoformat(),
            },),
            'selected_domain':'QUALIFIED_KL_OBSTACLE',
        },
    }
    return Setup(id=ident, instrument=instrument, tf=tf, model=model,
                 side=side, story_id=story, clock=Clock(at(hour),at(hour),at(hour)),
                 entry_ticks=entry, stop_ticks=stop, target_ticks=target,
                 risk_profile='context_liquidity', level_id='entry-level',
                 liquidity_ids=pools, evidence_ids=('h4-break','h4-reaction',*pools),
                 expires_at=at(hour)+timedelta(hours=24), details=details)


def safe_bars():
    return tuple(bar(h) for h in (13,14,15))


def test_episode_identity_is_canonical_for_pool_order_and_duplicates():
    assert episode_identity('NZDCAD','BUY','break','reaction',('a','b')) == episode_identity(
        'NZDCAD','BUY','break','reaction',('b','a','a'))


def test_new_inducement_or_reaction_or_direction_is_a_new_episode():
    original=episode_identity('NZDCAD','BUY','break','reaction',('a',))
    assert original != episode_identity('NZDCAD','BUY','break','reaction',('b',))
    assert original != episode_identity('NZDCAD','BUY','break','new-reaction',('a',))
    assert original != episode_identity('NZDCAD','SELL','break','reaction',('a',))


def test_same_economics_across_model_and_story_aliases_are_one_claim():
    first=setup()
    alias=setup(ident='alias', model='confirmation_engulfed_oc', story='story-alias')
    selector=EpisodeSelection(safe_bars())
    selector.prepare((first,alias))
    assert selector.assess(first) is None
    assert selector.assess(alias) is None
    selector.claim(first)
    assert selector.assess(alias) is not None


def test_same_episode_different_timeframes_share_the_claim():
    first=setup()
    later=setup(ident='h3', tf='H3', hour=17, model='confirmation_standing_extreme')
    selector=EpisodeSelection((*safe_bars(),bar(16)))
    selector.prepare((first,later))
    assert selector.assess(first) is None
    selector.claim(first)
    assert selector.assess(later) is not None


def test_simultaneous_competing_stops_are_held_without_model_priority():
    first=setup()
    rival=setup(ident='rival', model='confirmation_engulfed_oc', stop=77090)
    for batch in ((first,rival),(rival,first)):
        selector=EpisodeSelection(safe_bars())
        selector.prepare(batch)
        assert selector.assess(first) is not None
        assert selector.assess(rival) is not None


def test_simultaneous_competing_entries_are_held():
    first=setup()
    rival=setup(ident='rival', entry=77210)
    selector=EpisodeSelection(safe_bars())
    selector.prepare((first,rival))
    assert selector.assess(first) is not None
    assert selector.assess(rival) is not None


def test_new_liquidity_episode_can_follow_an_earlier_claim():
    first=setup()
    fresh=setup(ident='fresh', pools=('irl-new',), hour=17)
    selector=EpisodeSelection((*safe_bars(),bar(16)))
    selector.prepare((first,fresh))
    selector.claim(first)
    assert selector.assess(fresh) is None


def test_nzdcad_objective_taken_after_ready_blocks_late_confirmation():
    candidate=setup(model='confirmation_bo', entry=77229, stop=77128,
                    target=77230)
    bars=(bar(13,high=77251),bar(14,high=77220),bar(15,high=77220))
    selector=EpisodeSelection(bars)
    selector.prepare((candidate,))
    assert selector.assess(candidate) is not None


def test_delivered_target_does_not_retroactively_reject_a_published_plan():
    candidate=setup(hour=14)
    selector=EpisodeSelection((bar(13),bar(14,high=77450),bar(15)))
    selector.prepare((candidate,))
    assert selector.assess(candidate) is None


def test_reaction_bar_ending_at_ready_does_not_impose_intrabar_order():
    candidate=setup()
    selector=EpisodeSelection((bar(12,high=77450),*safe_bars()))
    selector.prepare((candidate,))
    assert selector.assess(candidate) is None


def test_close_beyond_objective_at_reaction_is_positive_delivery_proof():
    candidate=setup()
    source=bar(12,high=77500,low=77350)
    assert source.close_ticks>candidate.target_ticks
    selector=EpisodeSelection((source,*safe_bars()))
    selector.prepare((candidate,))
    assert selector.assess(candidate) is not None


def test_nzdjpy_standing_confirmation_retains_unreached_objective():
    candidate=setup(instrument='NZDJPY', model='confirmation_standing_extreme',
                    entry=87337,stop=87299,target=87517)
    bars=(bar(13,instrument='NZDJPY',high=87441,low=87300),
          bar(14,instrument='NZDJPY',high=87479,low=87300),
          bar(15,instrument='NZDJPY',high=87450,low=87300))
    selector=EpisodeSelection(bars)
    selector.prepare((candidate,))
    assert selector.assess(candidate) is None


def test_missing_episode_proof_fails_closed():
    candidate=setup()
    details=dict(candidate.details)
    details.pop('bishop_episode')
    candidate=replace(candidate,details=details)
    assert EpisodeSelection(safe_bars()).assess(candidate) is not None


def test_missing_selected_objective_proof_fails_closed():
    candidate=setup()
    candidate=replace(candidate,details={**candidate.details,'target_plan':{}})
    assert EpisodeSelection(safe_bars()).assess(candidate) is not None


def test_engulf_label_without_current_confirmation_protection_is_not_proof():
    candidate=setup(model='confirmation_engulfed_oc')
    candidate=replace(candidate,details={**candidate.details,
                                       'confirmation_protection_bar_ids':()})
    assert EpisodeSelection(safe_bars()).assess(candidate) is not None


def test_no_arbitrary_minimum_reward_to_risk_is_added():
    candidate=setup(model='confirmation_bo',hour=14,
                    entry=77229,stop=77128,target=77230)
    selector=EpisodeSelection((bar(13,high=77229),))
    selector.prepare((candidate,))
    assert selector.assess(candidate) is None


def test_sell_objective_delivery_is_directional():
    candidate=setup(side='SELL',entry=77400,stop=77500,target=77200)
    selector=EpisodeSelection((bar(13,high=77450,low=77199),bar(14),bar(15)))
    selector.prepare((candidate,))
    assert selector.assess(candidate) is not None


def test_another_instrument_cannot_consume_this_objective():
    candidate=setup()
    selector=EpisodeSelection((*safe_bars(),bar(14,instrument='OTHER',high=80000)))
    selector.prepare((candidate,))
    assert selector.assess(candidate) is None


def test_unresolved_objective_label_is_not_qualified_source_proof():
    candidate=setup()
    plan=dict(candidate.details['target_plan'])
    proof=dict(plan['selected_objective_proofs'][0])
    proof.update(status='UNRESOLVED',reasons=('context_scope_unresolved',))
    plan['selected_objective_proofs']=(proof,)
    candidate=replace(candidate,details={**candidate.details,'target_plan':plan})
    assert EpisodeSelection(safe_bars()).assess(candidate) is not None


def test_objective_without_a_reference_cannot_qualify_by_price_alone():
    candidate=setup()
    plan=dict(candidate.details['target_plan'])
    proof=dict(plan['selected_objective_proofs'][0])
    proof.pop('objective_ref_id')
    plan['selected_objective_proofs']=(proof,)
    candidate=replace(candidate,details={**candidate.details,'target_plan':plan})
    assert EpisodeSelection(safe_bars()).assess(candidate) is not None


def test_late_received_target_take_cannot_reject_an_earlier_confirmation():
    candidate=setup(hour=14)
    bars=(bar(13),bar(14,high=77450,available=at(17)))
    selector=EpisodeSelection(bars)
    selector.prepare((candidate,))
    assert selector.assess(candidate) is None


def test_another_instruments_objective_proof_cannot_be_reused():
    candidate=setup()
    plan=dict(candidate.details['target_plan'])
    proof=dict(plan['selected_objective_proofs'][0])
    proof['instrument']='OTHER'
    plan['selected_objective_proofs']=(proof,)
    candidate=replace(candidate,details={**candidate.details,'target_plan':plan})
    assert EpisodeSelection(safe_bars()).assess(candidate) is not None


def test_opposite_direction_objective_proof_cannot_be_reused():
    candidate=setup()
    plan=dict(candidate.details['target_plan'])
    proof=dict(plan['selected_objective_proofs'][0])
    proof['side']='SELL'
    plan['selected_objective_proofs']=(proof,)
    candidate=replace(candidate,details={**candidate.details,'target_plan':plan})
    assert EpisodeSelection(safe_bars()).assess(candidate) is not None


def test_unqualified_samebatch_alternative_cannot_poison_valid_plan():
    valid=setup()
    invalid=setup(ident='invalid',stop=77000,target=77500)
    plan=dict(invalid.details['target_plan'])
    proof=dict(plan['selected_objective_proofs'][0])
    proof.update(status='UNRESOLVED',reasons=('context_scope_unresolved',))
    plan['selected_objective_proofs']=(proof,)
    invalid=replace(invalid,details={**invalid.details,'target_plan':plan})
    for batch in ((invalid,valid),(valid,invalid)):
        selector=EpisodeSelection(safe_bars())
        selector.prepare(batch)
        assert selector.assess(invalid) is not None
        assert selector.assess(valid) is None


def test_real_detector_emits_proved_episode_with_frozen_h4_exit():
    """Exercise emit, role lookup and objective resolution, not a mock detector."""
    from bishop.v2.entries import detect_setups
    from bishop.v2.structure import StructureResult
    from bishop.v2.types import Event, Instrument, Level, Liquidity, Story, StrategyPolicy

    h1=[]
    for hour in range(8,16):
        o,h,l,c=(110,112,105,106)
        if hour==13:o,h,l,c=106,107,89,101
        if hour==14:o,h,l,c=101,115,100,110
        h1.append(Bar('X','H1',at(hour),at(hour+1),o,h,l,c,source_id='test',segment_id='1'))
    h4=(Bar('X','H4',at(8),at(12),110,120,95,106,source_id='test',segment_id='1'),
        Bar('X','H4',at(12),at(16),106,115,89,110,source_id='test',segment_id='1'))
    sponsor=Event(id='h4-break',kind='BOS',instrument='X',tf='H4',
                  clock=Clock(at(8),at(8),at(8)),side='BUY')
    reaction=Level(id='reaction',instrument='X',tf='H4',kind='V',price_ticks=100,
                   side='BUY',formed_at=at(8),available_at=at(8))
    exit_level=Level(id='exit',instrument='X',tf='H4',kind='A',price_ticks=130,
                     side='SELL',formed_at=at(8),available_at=at(8))
    entry_level=Level(id='entry',instrument='X',tf='H1',kind='OC',price_ticks=106,
                      side='SELL',formed_at=at(12),available_at=at(13))
    role=Event(id='entry-role',kind='LEVEL_ROLE_CHANGE',instrument='X',tf='H1',
               clock=Clock(at(15),at(15),at(15)),side='BUY',reference_id='entry')
    pool=Liquidity(id='single-candle-irl',instrument='X',tf='H4',kind='LOW',
                   price_ticks=90,formed_at=at(8),available_at=at(8),form='BAR',
                   details={'role':'IRL','parent_break_id':'h4-break'})
    structures={
        'H4':StructureResult((),(reaction,exit_level),(pool,),(sponsor,),()),
        'H1':StructureResult((),(entry_level,),(),(role,),()),
    }
    story=Story(id='story',instrument='X',side='BUY',origin_tf='H4',level_tf='H4',
                confirmation_tf='H1',route='KL_REJECTION',source_profile='bishop_remodel',
                clock=Clock(at(8),at(8),at(8)),origin_id='reaction',
                confirmation_id='h4-break')
    policy=StrategyPolicy(source_profile='bishop_remodel',entry_tfs=('H1',),
                          origin_tfs=('H4',),risk_profile='context_liquidity')
    result=detect_setups({'H1':tuple(h1),'H4':h4},structures,(story,),
                         Instrument('X','1','1'),policy)
    proved=[s for s in result.setups if s.status=='ELIGIBLE'
            and s.model=='oc_break_retest']
    assert proved, 'Real emitter must not starve all valid remodel confirmations'
    selected=proved[0]
    assert selected.details['bishop_episode']['sponsor_id']=='h4-break'
    assert selected.details['bishop_episode']['reaction_level_id']=='reaction'
    assert 'single-candle-irl' in selected.details['bishop_episode']['liquidity_ids']
    assert selected.target_ticks==130
    assert selected.details['confirmation_protection_bar_ids']
    admission=EpisodeSelection(tuple(h1))
    admission.prepare(result.setups)
    assert admission.assess(selected) is None
