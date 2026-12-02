"""Genuine M1 replay source; no interpolation from hourly candles.

All clients share a bounded ephemeral disk cache. A request covers at most 12
hours (720 source candles); retained gaps are deliberately not filled.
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

MAX_SPAN = 12 * 3600
MAX_ROWS = MAX_SPAN // 60
CACHE_DIR = Path('/tmp/slk-replay-minutes')
MAX_BYTES = 16 * 1024 * 1024
MAX_PAYLOAD = 256 * 1024
RETENTION = 30 * 86400
_LOCK = threading.Lock()
_ATTEMPTS = deque()


def _validate(rows, lo, hi):
    if not isinstance(rows, (list, tuple)) or len(rows) > 1000:
        raise ValueError('Minute response exceeds request budget')
    out = {}
    for row in rows:
        if len(row) < 5:
            raise ValueError('Invalid minute candle')
        stamp = float(row[0])
        if not math.isfinite(stamp) or stamp != int(stamp) or int(stamp) % 60:
            raise ValueError('Minute candle must be aligned')
        t = int(stamp)
        if t < lo or t + 60 > hi:
            continue
        o, h, l, c = map(float, row[1:5])
        if not all(math.isfinite(x) and x > 0 for x in (o,h,l,c)) or l > min(o,c) or h < max(o,c):
            raise ValueError('Invalid minute OHLC')
        bar = [t,o,h,l,c]
        if t in out and out[t] != bar:
            raise ValueError('Conflicting minute candles')
        out[t] = bar
    if len(out) > MAX_ROWS:
        raise ValueError('Minute source window too large')
    return [out[t] for t in sorted(out)]


def _fetch(db, pair, lo, hi, provider):
    from slk import jobs, alert_data
    deadline = time.monotonic() + 25
    with ExitStack() as stack:
        if not stack.enter_context(jobs.feed_lock(db, 0, name='slk_personal_feed')):
            raise TimeoutError('Broker feed busy')
        if provider == 'deriv':
            from slk.deriv import Feed
            feed = stack.enter_context(Feed(deadline=deadline))
            feed.prefetch([pair])
            response = feed.request({'ticks_history':feed.info(pair)['symbol'], 'start':lo,
                                     'end':str(hi-1), 'style':'candles', 'granularity':60,
                                     'count':min(1000,(hi-lo)//60)})
            values = response.get('candles')
            if not isinstance(values,list) or len(values)>1000:
                raise ValueError('Invalid minute response')
            raw = [[r['epoch'],r['open'],r['high'],r['low'],r['close']] for r in values]
        else:
            client = alert_data._open_ctrader()
            stack.callback(client.close)
            client.timeout = 8
            client.get_symbols([pair])
            if hasattr(client,'_hist_request'):
                original = client._hist_request
                calls = 0
                def bounded(message):
                    nonlocal calls
                    calls += 1
                    if calls > 3 or time.monotonic() >= deadline:
                        raise TimeoutError('Minute history budget elapsed')
                    return original(message)
                client._hist_request = bounded
            raw = client.trendbar_rows(pair,'M1',lo,hi)
        return _validate(raw,lo,hi)


def _read(path, now):
    try:
        stat = path.stat()
        if now-stat.st_mtime > RETENTION or stat.st_size > MAX_PAYLOAD:
            return None
        obj = zlib.decompressobj()
        raw = obj.decompress(path.read_bytes(),MAX_PAYLOAD+1)
        if len(raw)>MAX_PAYLOAD or obj.unconsumed_tail or not obj.eof:
            return None
        return json.loads(raw)
    except (OSError, ValueError, zlib.error):
        return None


def _save(path, rows, now):
    raw = json.dumps(rows,separators=(',',':'),allow_nan=False).encode()
    if len(raw)>MAX_PAYLOAD:return
    payload = zlib.compress(raw)
    if len(payload)>min(MAX_BYTES,MAX_PAYLOAD):return
    CACHE_DIR.mkdir(mode=0o700,parents=True,exist_ok=True)
    files = []
    for item in CACHE_DIR.glob('*.z'):
        try:
            stat = item.stat()
            if now-stat.st_mtime>RETENTION:item.unlink()
            elif item!=path:files.append((stat.st_mtime,stat.st_size,item))
        except OSError:pass
    total = sum(item[1] for item in files)
    for _,size,item in sorted(files):
        if total+len(payload)<=MAX_BYTES:break
        item.unlink(missing_ok=True);total-=size
    tmp = path.with_suffix('.tmp')
    fd = os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'wb') as stream:stream.write(payload)
    os.replace(tmp,path);os.utime(path,(now,now))


def load(db, pair, lo, hi, now=None, refresh=False):
    """Completed M1 rows in a bounded window, or None when unavailable/busy.

    Historical future relative to the replay clock may be transported to the
    aggregator, but no source candle after real now is returned. The caller must
    filter at its signed replay clock before calculating displayed OHLC.
    """
    now = int(time.time() if now is None else now)
    if not all(isinstance(x,int) and not isinstance(x,bool) for x in (lo,hi)) or lo<0 or hi<=lo or hi-lo>MAX_SPAN:
        raise ValueError('Minute replay requests must cover at most 12 hours')
    lo = (lo+59)//60*60
    hi = min(hi//60*60,now//60*60)
    if hi<=lo:return None
    provider = 'deriv' if instruments.is_deriv(pair) else 'ctrader'
    key = hashlib.sha256(f'v1:{pair}:{provider}:{lo}:{hi}'.encode()).hexdigest()
    path = CACHE_DIR/(key+'.z')
    cached = None if refresh else _read(path,now)
    if cached is not None:
        try:
            rows = _validate(cached,lo,hi)
            if rows:return {'rows':rows,'provider':provider}
        except (ValueError,TypeError,OverflowError):pass
    if not _LOCK.acquire(blocking=False):return None
    try:
        # Recheck after acquiring the publication lock.
        cached = None if refresh else _read(path,now)
        if cached is not None:
            try:
                rows = _validate(cached,lo,hi)
                if rows:return {'rows':rows,'provider':provider}
            except (ValueError,TypeError,OverflowError):pass
        while _ATTEMPTS and _ATTEMPTS[0]<=time.monotonic()-60:_ATTEMPTS.popleft()
        if len(_ATTEMPTS)>=4:return None
        _ATTEMPTS.append(time.monotonic())
        rows = _validate(_fetch(db,pair,lo,hi,provider),lo,hi)
        if not rows:return None
        try:_save(path,rows,now)
        except OSError:pass
        return {'rows':rows,'provider':provider}
    except Exception:
        return None
    finally:
        _LOCK.release()
