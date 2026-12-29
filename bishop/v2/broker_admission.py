"""Source proof and recorded commission checks for Bishop demo admission."""
import math
from .opportunities import POLICY, episode_identity


def verified_episode(raw):
    order = raw.get('order', {})
    setup = raw.get('setup', {})
    episode = order.get('details', {}).get('bishop_episode', {})
    if (order.get('details', {}).get('selection_policy') != POLICY
            or setup.get('details', {}).get('source_profile') != 'bishop_remodel'
            or setup.get('risk_profile') != 'confirmation_wick'
            or episode != setup.get('details', {}).get('bishop_episode')
            or episode.get('policy') != POLICY
            or not episode.get('liquidity_ids') or not episode.get('confirmation_bar_ids')):
        return None
    required = ('instrument', 'side', 'entry_ticks', 'stop_ticks', 'target_ticks')
    if any(order.get(k) != setup.get(k) or order.get(k) is None for k in required):
        return None
    if not all(episode.get(k) for k in ('id','ready_at','sponsor_id','reaction_level_id')):
        return None
    expected = episode_identity(order['instrument'], order['side'], episode['sponsor_id'],
                                episode['reaction_level_id'], episode['liquidity_ids'])
    return dict(episode) if episode['id'] == expected else None


def commission_rate(rows, now):
    """Conservative observed round-trip fee per cTrader volume unit.

    Caller supplies account- and symbol-matched closed broker deal states.
    No fee evidence means unknown, never a free-cost assumption.
    """
    rates = []
    for state in rows:
        closed = state.get('closed_at')
        if state.get('status') != 'CLOSED' or closed is None or not 0 <= now-float(closed) <= 7*86400:
            continue
        closes = {str(d.get('id')) for d in state.get('close_deals', ())}
        deals = state.get('deals', ())
        opening = [d for d in deals if str(d.get('id')) not in closes]
        volume = sum(float(d.get('volume', 0)) for d in opening)
        if not opening or not closes or volume <= 0 or any(d.get('commission') is None for d in deals):
            continue
        fees = sum(abs(float(d['commission'])) for d in deals)
        if math.isfinite(fees):
            rates.append(fees/volume)
    return max(rates) if rates else None


def commission_qualified_volume(balance, risk_pct, entry, stop, target, conversion,
                                volume, min_volume, step_volume, fee_rate):
    """Keep total estimated price risk + commission within the risk budget."""
    numbers = (balance,risk_pct,entry,stop,target,conversion,volume,min_volume,step_volume)
    if (not all(math.isfinite(float(n)) and float(n)>0 for n in numbers)
            or fee_rate is None or not math.isfinite(fee_rate) or fee_rate < 0):
        return 0
    risk_per_unit = abs(entry-stop)*conversion/100 + fee_rate
    reward_per_unit = abs(target-entry)*conversion/100 - fee_rate
    if risk_per_unit <= 0 or reward_per_unit <= 0:
        return 0
    cap = min(volume, balance*risk_pct/100/risk_per_unit)
    if cap < min_volume:
        return 0
    return int(min_volume + math.floor((cap-min_volume)/step_volume)*step_volume)
