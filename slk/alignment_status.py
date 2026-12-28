"""Shared text for alignment worker and lightweight Telegram webhook menus."""
from datetime import datetime, timezone

def reading_label(reading):
    text=reading.get('status','pending')
    observed=reading.get('data_as_of')
    if reading.get('fresh') is False:
        text+=' · last known'+(' '+observed if observed else '')+' · waiting for current broker candles'
    elif reading.get('market_closed'):
        text+=' · market closed'+(' · data through '+observed if observed else '')
    return text


def _candle_time(value):
    try:
        return datetime.strptime(value, '%d %b %Y %H:%M UTC').replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def scan_summary(state, now=None):
    """A direction-only snapshot of this watchlist, separate from breakout details."""
    now = now or datetime.now(timezone.utc)
    groups = {'UP': [], 'DOWN': [], 'MIXED': []}
    waiting, unavailable, current = [], [], []
    for pair in sorted(state['pairs']):
        reading = state.get('last', {}).get(pair, {})
        frames = state['pairs'][pair] or state['mode']
        line = pair + ' · ' + frames
        status = reading.get('status')
        if status not in groups:
            unavailable.append(pair)
        elif reading.get('fresh') is False:
            stamp = reading.get('data_as_of')
            waiting.append(line + ' · last known ' + status + (' · ' + stamp if stamp else ''))
        else:
            groups[status].append(line)
            current.append(reading)

    rows = ['KK Alignment • Closed candles']
    stamps = sorted({_candle_time(r.get('data_as_of')) for r in current}
                    - {None})
    if stamps:
        if stamps[0] == stamps[-1]:
            rows.append(stamps[0].strftime('%d %b %Y · %H:%M UTC'))
        else:
            rows.append(stamps[0].strftime('%d %b %Y %H:%M') + ' – '
                        + stamps[-1].strftime('%d %b %Y %H:%M UTC'))
            rows.append('Candle cutoffs vary by market.')
        if all(r.get('market_closed') for r in current):
            if stamps[0].weekday() == 4 and stamps[-1].weekday() == 4:
                rows.append('Friday close · weekend snapshot')
            else:
                rows.append('Market closed · last closed-candle snapshot')
    elif current:
        # Legacy readings lack a candle cutoff: label the check time explicitly.
        rows.append('Checked ' + now.strftime('%d %b %Y · %H:%M UTC'))
    else:
        rows.append('No current closed-candle snapshot available.')

    for status, title in (('UP', '🟢 Bullish'), ('DOWN', '🔴 Bearish')):
        rows.extend(['', title + ' (' + str(len(groups[status])) + ')'])
        rows.extend(groups[status] or ['None'])
    if groups['MIXED']:
        rows.extend(['', 'Not aligned: ' + str(len(groups['MIXED']))])
    if unavailable:
        rows.extend(['', 'Unavailable / pending (' + str(len(unavailable)) + ')',
                     ' · '.join(unavailable)])
    if waiting:
        rows.extend(['', '🕒 Awaiting fresh candles (' + str(len(waiting)) + ')', *waiting])
    if state.get('paused'):
        rows.extend(['', 'Automatic alerts paused · requested snapshot'])
    rows.extend(['', 'Direction only · /pairs for details'])
    return '\n'.join(rows)
