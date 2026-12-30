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


def objective_still_pending(rows, side, target, since, now):
    """Fresh broker M1 observations, including the current partial minute.

    A hit followed by a return is still a delivered objective. Missing history
    cannot be replaced by the current quote alone. Rows were received from the
    broker at admission; this is not an offline use of a future minute close.
    """
    cursor=float(since)
    if cursor > now or cursor%60:
        return False
    for row in sorted(rows,key=lambda r:r[0]):
        if len(row)<5:
            return False
        t,_,high,low,_=map(float,row[:5])
        if not all(math.isfinite(v) for v in (t,high,low)) or low<=0 or high<low:
            return False
        if t<since or t>now:
            continue
        if t>cursor:
            return False
        if high>=target if side=='BUY' else low<=target:
            return False
        cursor=max(cursor,min(t+60,float(now)))
    return cursor>=now


def objective_with_tick_tail(rows, ticks, has_more, side, target, since, now):
    """Complete closed M1 coverage plus a complete current-minute BID tick reply.

    cTrader GetTickData returns newest-first deltas: the first timestamp/price
    is absolute, subsequent values are signed deltas, and price uses 1e5.
    Protocol reference: https://help.ctrader.com/open-api/messages/
    """
    tail=max(float(since),float(int(now//60)*60))
    closed=[r for r in rows if r[0]<tail]
    if has_more is not False or not objective_still_pending(closed,side,target,since,tail):
        return False
    stamp=price=0
    for i,row in enumerate(ticks):
        delta_time,delta_price=row
        if not all(math.isfinite(float(v)) for v in row) or (i and delta_time>0):
            return False
        stamp=delta_time if not i else stamp+delta_time
        price=delta_price if not i else price+delta_price
        if not tail*1000<=stamp<=now*1000 or price<=0:
            return False
        value=price/100000
        if (value>=target if side=='BUY' else value<=target):
            return False
    # An explicitly complete empty reply proves no quote updates in this
    # interval; the completed preceding candles supplied its starting context.
    return True
