"""Authenticated IC Markets chart snapshots, reusing bounded history caches."""
from collections import OrderedDict
from datetime import datetime, timezone
import threading
import time
from fastapi import Depends, HTTPException
from slk import instruments
import journal_replay
import live_history
import alert_quotes

_LOCK = threading.Lock()
_CACHE = OrderedDict()
_INFLIGHT = set()
_MAX_CACHE = 64
_TTL = 60


def _clock_meta(now, tf, pair):
    try:
        if tf == 'MN':
            from webapp.replay_monthly import bounds
            candle_open, candle_close = bounds(now, pair)
        else:
            candle_open, candle_close = journal_replay._bucket(now, tf, pair)
        return dict(server_time=now, candle_open=candle_open, candle_close=candle_close,
                    market_open=journal_replay._expected_hour(now//3600*3600, pair))
    except ValueError:
        # A broker DST edge may be ambiguous. Do not display a false close time.
        return dict(server_time=now, candle_open=None, candle_close=None, market_open=False)


def latest(db, uid, pair, timeframe):
    tf = journal_replay.replay_timeframe(timeframe)
    now = int(time.time())
    src = journal_replay.price_source({'pair': pair, 'start': now//3600*3600}, now=now)
    if instruments.is_deriv(src['pair']):
        raise HTTPException(422, 'This chart workspace uses IC Markets instruments only.')
    # Keep the replay source valid for later history requests. The live clock
    # may advance within this hour without changing the source anchor.
    live_clock = {'revealed': now//60*60, 'timeframe': tf}
    key = (uid, src['pair'], tf)  # Signed replay cursors must never cross users.
    # Only cache bookkeeping is serialized. A slow daily/monthly request must
    # not block an unrelated chart or a cached snapshot for this user.
    with _LOCK:
        cached = _CACHE.get(key)
        if cached and now-cached[0] < _TTL:
            _CACHE.move_to_end(key)
            return {**cached[1], **_clock_meta(now, tf, src['pair'])}
        if key in _INFLIGHT:
            return {'available': False, 'status': 'loading', 'retry_after': 3,
                    'message': 'This chart is already loading. It will retry automatically.'}
        _INFLIGHT.add(key)
    try:
        # Daily and weekly charts can start from the same recent IC Markets H1
        # snapshot as intraday charts. Requiring a separate 21-day replay cache
        # window here makes them look broken when that history is not published.
        snapshot = live_history.load(db, src['pair'], now) if tf.startswith('H') or tf in ('D', 'W') else None
        if (tf.startswith('H') or tf in ('D', 'W')) and snapshot is None:
            return {'available': False, 'status': 'loading', 'retry_after': 3,
                    'message': 'Fetching recent IC Markets candles. This chart will retry automatically.'}
        options = {'snapshot': snapshot} if snapshot is not None else {}
        view = journal_replay.replay_view(db, uid, src, cursor=live_clock, timeframe=tf, **options)
        if view.get('available') and view.get('provider') != 'ctrader':
            raise HTTPException(503, 'IC Markets history unavailable. No substitute feed will be used.')
        failure_message = view.get('message')
        view = {**view, 'snapshot_at': now, 'refresh_after': _TTL,
                'message': 'IC Markets completed candles and partial higher-timeframe candles from available closed source bars. Quote samples are separate; this is not a tick stream.'}
        view.update(_clock_meta(now, tf, src['pair']))
        if view.get('refresh_pending'):
            view['message'] = 'Showing available IC Markets candles while newer history refreshes.'
        if not view.get('available'):
            view['message'] = failure_message or 'IC Markets returned no usable candles. Retry or choose another market.'
        if view.get('available') and not view.get('refresh_pending'):
            with _LOCK:
                _CACHE[key] = (now, view)
                _CACHE.move_to_end(key)
                while len(_CACHE) > _MAX_CACHE:
                    _CACHE.popitem(last=False)
        return view
    finally:
        with _LOCK:
            _INFLIGHT.discard(key)


def register_routes(app, require_user, db):
    @app.get('/api/charts/latest')
    def latest_chart(pair: str, timeframe: str = 'H1', user=Depends(require_user)):
        return latest(db, user['id'], pair, timeframe)

    @app.get('/api/charts/quote')
    def chart_quote(pair: str, user=Depends(require_user)):
        try:
            return alert_quotes.preview(pair, interval=alert_quotes.CHART_TTL)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
