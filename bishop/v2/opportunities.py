"""Executable Bishop episodes, distinct from alternative pattern detections.

The selection convention is first unambiguous confirmation per witnessed H4
inducement/reaction episode. It is explicit engineering policy, not a claim
that every discretionary teacher choice has been recovered.
"""
from collections import defaultdict
from .types import stable_id, utc

POLICY = 'bishop_episode_v1'


def episode_identity(instrument, side, sponsor_id, reaction_level_id, pool_ids):
    return stable_id('bishop_episode', instrument, side, sponsor_id,
                     reaction_level_id, tuple(sorted(set(pool_ids))))


class EpisodeSelection:
    def __init__(self, bars):
        self.bars = tuple(bars)
        self.claimed = set()
        self.retired = set()
        self.conflicts = set()
        self.objectives = {}

    def prepare(self, candidates):
        groups = defaultdict(list)
        for s in candidates:
            episode = s.details.get('bishop_episode', {})
            # An unproved crossing or already-completed target cannot make a
            # valid confirmation in the same batch look ambiguous.
            if (s.status == 'ELIGIBLE' and episode.get('id')
                    and EpisodeSelection(self.bars).assess(s) is None):
                groups[(episode['id'], s.available_at)].append(s)
        for key, rows in groups.items():
            # Different model names do not make different economic plans.
            plans = {(s.entry_ticks, s.stop_ticks, s.target_ticks,
                      s.order_type, s.expires_at) for s in rows}
            if len(plans) > 1:
                self.conflicts.add(key)

    def assess(self, setup):
        e = setup.details.get('bishop_episode', {})
        if (e.get('policy') != POLICY or not e.get('id') or not e.get('ready_at')
                or not e.get('sponsor_id') or not e.get('reaction_level_id')
                or not e.get('liquidity_ids') or not e.get('confirmation_bar_ids')):
            return 'BISHOP_EPISODE_PROOF_UNRESOLVED'
        ident = e['id']
        if ident != episode_identity(setup.instrument, setup.side, e['sponsor_id'],
                                     e['reaction_level_id'], e['liquidity_ids']):
            return 'BISHOP_EPISODE_IDENTITY_MISMATCH'
        ready = utc(e['ready_at'])
        if ready > setup.available_at:
            return 'BISHOP_EPISODE_NOT_YET_KNOWN'
        if ident in self.claimed:
            return 'BISHOP_EPISODE_ALREADY_SELECTED'
        if ident in self.retired:
            return 'BISHOP_FIRST_OBJECTIVE_ALREADY_DELIVERED'
        if (setup.model in ('confirmation_engulfed_oc', 'oc_break_retest',
                            'engulf_av_retest', 'engulf_irl_retest')
                and not setup.details.get('confirmation_protection_bar_ids')):
            return 'BISHOP_CONFIRMATION_PROTECTION_UNRESOLVED'
        proofs = setup.details.get('target_plan', {}).get('selected_objective_proofs', ())
        if not proofs or setup.target_ticks is None:
            return 'BISHOP_FIRST_OBJECTIVE_UNRESOLVED'
        for proof in proofs:
            if (proof.get('status') != 'KNOWN' or proof.get('reasons')
                    or proof.get('objective_kind') not in ('ERL','KL')
                    or not proof.get('objective_ref_id')
                    or proof.get('instrument') != setup.instrument
                    or proof.get('side') != setup.side):
                return 'BISHOP_FIRST_OBJECTIVE_UNRESOLVED'
            if (proof.get('objective_price_ticks') != setup.target_ticks
                    or proof.get('objective_available_at') is None
                    or utc(proof['objective_available_at']) > ready
                    or proof.get('available_at') is None
                    or utc(proof['available_at']) > ready):
                return 'BISHOP_OBJECTIVE_NOT_FROZEN_AT_REACTION'
        original = self.objectives.setdefault(ident, setup.target_ticks)
        if original != setup.target_ticks:
            return 'BISHOP_EPISODE_OBJECTIVE_CHANGED'
        # Only closed evidence known by this confirmation can retire it. The
        # reaction candle itself may visit the target before taking liquidity;
        # its OHLC does not establish an intrabar order, so do not guess one.
        for bar in self.bars:
            if (bar.instrument != setup.instrument or not bar.complete
                    or bar.available_at > setup.available_at):
                continue
            if bar.end == ready and (bar.close_ticks >= original if setup.side == 'BUY' else bar.close_ticks <= original):
                self.retired.add(ident)
                return 'BISHOP_FIRST_OBJECTIVE_ALREADY_DELIVERED'
            if bar.start < ready:
                continue
            hit = (bar.high_ticks >= original if setup.side == 'BUY'
                   else bar.low_ticks <= original)
            if hit:
                self.retired.add(ident)
                return 'BISHOP_FIRST_OBJECTIVE_ALREADY_DELIVERED'
        if (ident, setup.available_at) in self.conflicts:
            return 'BISHOP_SIMULTANEOUS_CONFIRMATION_CONFLICT'
        return None

    def claim(self, setup):
        self.claimed.add(setup.details['bishop_episode']['id'])

    def details(self, setup):
        return {'bishop_episode': dict(setup.details['bishop_episode']),
                'selection_policy': POLICY,
                'first_objective_ticks': setup.target_ticks}


def first_objective_cancellation(order, bars, instrument, costs, as_of,
                                 actions=(), calendar='24x7_utc_v1', **kwargs):
    """Append causal cancellation when the first objective precedes a fill.

    Filled or OHLC-ambiguous exposure is never retrospectively called unfilled.
    The order's published geometry remains unchanged.
    """
    if order.details.get('selection_policy') != POLICY:
        return None
    from .simulation import simulate
    known = tuple(b for b in bars if b.complete and b.available_at <= utc(as_of))
    for bar in sorted(known, key=lambda b:(b.available_at,b.start)):
        if bar.instrument != order.instrument or bar.start < order.available_at:
            continue
        hit = bar.high_ticks >= order.target_ticks if order.side == 'BUY' else bar.low_ticks <= order.target_ticks
        if not hit:
            continue
        prefix = tuple(b for b in known if b.available_at <= bar.available_at)
        result = simulate((order,), prefix, instrument, costs, bar.available_at,
                          actions, calendar=calendar, **kwargs)
        observation = result['observations'][0]
        if observation['status'] == 'PENDING':
            return dict(order_id=order.id,kind='CANCEL',available_at=bar.available_at,
                        reason='BISHOP_FIRST_OBJECTIVE_DELIVERED_BEFORE_FILL')
        return None
    return None
