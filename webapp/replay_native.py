"""Bounded native D/W replay pages, separate from the H1 forming-candle source.

Ephemeral disk caching adds no database capacity or schema requirements. All
native timestamps must agree with the replay broker calendar before merging.
"""
from collections import deque
from contextlib import ExitStack
import hashlib
import json
import math
import os
from pathlib import Path
import threading
import time
import zlib
from slk import instruments

CACHE_DIR = Path('/tmp/slk-replay-native')
MAX_BYTES = 16 * 1024 * 1024
MAX_PAYLOAD = 256 * 1024
RETENTION = 30 * 86400
_LOCK = threading.Lock()
_ATTEMPTS = deque()


def _calendar():
    from webapp.journal_replay import _bucket, _expected_hour
    return _bucket, _expected_hour


def _validate(rows, tf, pair, lo, hi):
    bucket, _ = _calendar()
    out = {}
    for row in rows:
        t = int(row[0])
        if not lo <= t < hi:
            continue
        if tf=='MN':
            from webapp.replay_monthly import bounds
            a,b=bounds(t,pair)
        else:a,b=bucket(t,tf,pair)
        if a != t:
            raise ValueError('Native broker candle calendar differs from replay calendar')
        o, h, l, c = map(float, row[1:5])
        if not all(math.isfinite(x) and x > 0 for x in (o, h, l, c)) or l > min(o, c) or h < max(o, c):
            raise ValueError('Invalid native candle')
        if b <= hi:
            out[t] = dict(time=t, end=b, open=o, high=h, low=l, close=c)
    if len(out) > 1100:
        raise ValueError('Native response too large')
    return [out[t] for t in sorted(out)]


def _weekly(daily, pair, lo, hi):
    bucket, expected_hour = _calendar()
    groups = {}
    for bar in daily:
        a, b = bucket(bar['time'], 'W', pair)
        if lo <= a and b <= hi:
            groups.setdefault((a, b), []).append(bar)
    out = []
    for (a, b), group in sorted(groups.items()):
        # Only aggregate complete daily prefixes across the full week.
        expected = {bucket(t, 'D', pair)[0] for t in range(a, b, 3600) if expected_hour(t, pair)}
        if {bar['time'] for bar in group} != expected:
            continue
        out.append(dict(time=a, end=b, open=group[0]['open'], high=max(x['high'] for x in group),
                        low=min(x['low'] for x in group), close=group[-1]['close']))
    return out


def _fetch(db, pair, tf, lo, hi, provider):
    from slk import jobs, alert_data
    deadline = time.monotonic() + 25
    with ExitStack() as stack:
        if not stack.enter_context(jobs.feed_lock(db, 0, name='slk_personal_feed')):
            raise TimeoutError('Broker feed busy')
        if provider == 'deriv':
            from slk.deriv import Feed
            feed = stack.enter_context(Feed(deadline=deadline))
            feed.prefetch([pair])
            response = feed.request({'ticks_history': feed.info(pair)['symbol'], 'start': lo,
                                     'end': str(hi - 1), 'style': 'candles', 'granularity': 86400, 'count': 400})
            values = response.get('candles')
            if not isinstance(values, list) or len(values) > 400:
                raise ValueError('Invalid native history response')
            raw = [[x['epoch'], x['open'], x['high'], x['low'], x['close']] for x in values]
            daily = _validate(raw, 'D', pair, lo, hi)
            return _weekly(daily, pair, lo, hi) if tf == 'W' else daily
        client = alert_data._open_ctrader()
        stack.callback(client.close)
        client.timeout = 8
        client.get_symbols([pair])
        # trendbar_rows can request coverage repairs; never allow an unbounded
        # historical walk in the web request. Normal native pages take one call.
        if hasattr(client, '_hist_request'):
            original = client._hist_request
            calls = 0
            def bounded(message):
                nonlocal calls
                calls += 1
                if calls > 3 or time.monotonic() >= deadline:
                    raise TimeoutError('Native history budget elapsed')
                return original(message)
            client._hist_request = bounded
        return _validate(client.trendbar_rows(pair, {'D':'D1','W':'W1','MN':'MN1'}[tf], lo, hi), tf, pair, lo, hi)


def _read(path, now):
    try:
        if now - path.stat().st_mtime > RETENTION or path.stat().st_size > MAX_PAYLOAD:
            return None
        decoder = zlib.decompressobj()
        raw = decoder.decompress(path.read_bytes(), MAX_PAYLOAD + 1)
        if len(raw) > MAX_PAYLOAD or decoder.unconsumed_tail or not decoder.eof:
            return None
        return json.loads(raw)
    except (OSError, ValueError, zlib.error):
        return None


def _save(path, bars, now):
    payload = zlib.compress(json.dumps(bars, separators=(',', ':'), allow_nan=False).encode())
    if len(payload) > MAX_PAYLOAD:
        return
    CACHE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    files = []
    for item in CACHE_DIR.glob('*.z'):
        try:
            stat = item.stat()
            if now - stat.st_mtime > RETENTION:
                item.unlink()
            elif item != path:
                files.append((stat.st_mtime, stat.st_size, item))
        except OSError:
            pass
    size = sum(item[1] for item in files)
    for _, count, item in sorted(files):
        if size + len(payload) <= MAX_BYTES:
            break
        item.unlink(missing_ok=True)
        size -= count
    if len(payload) > MAX_BYTES:
        return
    temporary = path.with_suffix('.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(payload)
    os.replace(temporary, path)
    os.utime(path, (now, now))


def history(db, pair, tf, before, clock, now=None, minimum=1515974400):
    """One year D or three years W (Deriv W uses one year of native daily).

    On missing/misaligned history the caller may retain the H1 fallback; never
    merge an unverified native calendar into the replay.
    """
    now = int(time.time() if now is None else now)
    if tf not in ('D', 'W', 'MN') or not isinstance(before, int) or isinstance(before, bool) or before > clock or before < minimum:
        raise ValueError('Invalid native history boundary')
    provider = 'deriv' if instruments.is_deriv(pair) else 'ctrader'
    hi = min(before, int(clock), now)
    days = 365 if tf == 'D' or provider == 'deriv' else 365 * 3
    lo = max(minimum, hi - days * 86400)
    envelope = dict(clock=clock, timeframe=tf, pair=pair, provider=provider, before=before,
                    has_more=before > minimum, page_days=(hi-lo)/86400, bars=[], available=False)
    digest = hashlib.sha256(f'v1:{pair}:{tf}:{lo}:{hi}:{provider}'.encode()).hexdigest()
    path = CACHE_DIR / (digest + '.z')
    if not _LOCK.acquire(blocking=False):
        return {**envelope, 'status': 'busy', 'message': 'Historical feed is busy. Your current chart is kept; retry shortly.'}
    try:
        bars = _read(path, now)
        if bars is not None:
            bars = _validate([[x['time'],x['open'],x['high'],x['low'],x['close']] for x in bars], tf, pair, lo, hi)
        else:
            while _ATTEMPTS and _ATTEMPTS[0] <= time.monotonic()-60:
                _ATTEMPTS.popleft()
            if len(_ATTEMPTS) >= 4:
                return {**envelope, 'status': 'busy', 'message': 'Historical feed request limit reached. Retry shortly.'}
            _ATTEMPTS.append(time.monotonic())
            bars = _fetch(db, pair, tf, lo, hi, provider)
            if bars:
                try:_save(path, bars, now)
                except OSError:pass  # a cache write must not discard valid broker data
        if not bars:
            return {**envelope, 'status': 'unavailable', 'message': 'Native history is unavailable for this page.'}
        boundary = bars[0]['time']
        return {**envelope, 'available': True, 'bars': bars, 'before': boundary, 'has_more': boundary > minimum,
                'status': 'ready', 'message': 'Earlier native broker candles; replay time is unchanged.'}
    except Exception:
        return {**envelope, 'status': 'unavailable', 'message': 'Native history could not be verified against the replay broker calendar.'}
    finally:
        _LOCK.release()
