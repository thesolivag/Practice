"""Small live H1 snapshots, independent of replay's complete monthly windows."""
from collections import OrderedDict
import logging
import threading
import time
from slk import replay_cache

_LOCK = threading.Lock()
_CACHE = OrderedDict()
_PENDING = set()
_LAST = {}
_MAX = 32
_LOG = logging.getLogger(__name__)


def _seed(db, pair, now):
    """Missing older months or a closed session do not erase real broker bars."""
    hi = now//3600*3600
    lo = hi-14*86400
    rows = []
    updated = 0
    for name, _, _ in reversed(replay_cache.months(lo, hi)):
        chunks = db.query('SELECT payload,provider,updated_at FROM replay_candles WHERE pair=%s AND month=%s', (pair, name))
        for chunk in chunks:
            if chunk.get('provider') != 'ctrader':
                continue
            rows.extend(r for r in replay_cache.decode(chunk['payload']) if lo <= r[0] and r[0]+3600 <= hi)
            updated = max(updated, int(chunk.get('updated_at') or 0))
    if not rows:
        return None
    return {'rows': sorted({r[0]: r for r in rows}.values()), 'provider': 'ctrader', 'checked_at': updated}


def _fetch(db, pair, now):
    from contextlib import ExitStack
    from slk import jobs, alert_data
    hi = now//3600*3600
    lo = hi-14*86400
    with ExitStack() as stack:
        if not stack.enter_context(jobs.feed_lock(db, 0, name='slk_personal_feed')):
            raise TimeoutError('Broker busy')
        client = alert_data._open_ctrader()
        stack.callback(client.close)
        client.timeout = 8
        client.get_symbols([pair])
        # Bound optional coverage-repair attempts; never walk full months here.
        deadline = time.monotonic()+16
        if hasattr(client, '_hist_request'):
            original = client._hist_request
            calls = 0
            def bounded(message):
                nonlocal calls
                calls += 1
                if calls > 2 or time.monotonic() >= deadline:
                    raise TimeoutError('Live history budget elapsed')
                return original(message)
            client._hist_request = bounded
        raw = client.trendbar_rows(pair, 'H1', lo, hi)
        rows = sorted({int(r[0]): list(r[:5]) for r in raw if lo <= int(r[0]) and int(r[0])+3600 <= hi}.values())
        if not rows:
            raise ValueError('No broker candles')
        replay_cache.encode(rows)  # Validate finite OHLC and timestamp alignment.
        return {'rows': rows, 'provider': 'ctrader', 'checked_at': int(time.time())}


def _refresh(db, pair, now):
    started = time.monotonic()
    try:
        result = _fetch(db, pair, now)
        with _LOCK:
            _CACHE[pair] = result
            _CACHE.move_to_end(pair)
            while len(_CACHE) > _MAX:
                _CACHE.popitem(last=False)
        _LOG.info('live_history pair=%s outcome=ready bars=%d elapsed_ms=%d', pair, len(result['rows']), (time.monotonic()-started)*1000)
    except Exception as error:
        # Log exception class, never broker credentials or request bodies.
        _LOG.warning('live_history pair=%s outcome=%s elapsed_ms=%d', pair, type(error).__name__, (time.monotonic()-started)*1000)
    finally:
        with _LOCK:
            _PENDING.discard(pair)


def load(db, pair, now=None):
    now = int(time.time() if now is None else now)
    with _LOCK:
        cached = _CACHE.get(pair)
    if cached and (not cached['rows'] or cached['rows'][-1][0] < now-14*86400):
        cached = None
    if cached is None:
        cached = _seed(db, pair, now)
        if cached:
            with _LOCK:
                _CACHE.setdefault(pair, cached)
                while len(_CACHE) > _MAX:
                    _CACHE.popitem(last=False)
    fresh = cached is not None and now-cached['checked_at'] < 60
    if not fresh:
        with _LOCK:
            if pair not in _PENDING and len(_PENDING) < 1 and now-_LAST.get(pair, 0) >= 15:
                _PENDING.add(pair)
                _LAST[pair] = now
                if len(_LAST) > 256:
                    for old in list(_LAST):
                        if old not in _PENDING and now-_LAST[old] > 60:
                            _LAST.pop(old, None)
                threading.Thread(target=_refresh, args=(db, pair, now), daemon=True).start()
    return {**cached, 'refresh_pending': not fresh} if cached else None
