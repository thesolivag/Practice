"""Historical fills must not be replayed as new live entry signals."""
from datetime import datetime
import pandas as pd
import pytest
from slk import live, db
from tests.test_paper_results import buy, bars, pre, FLAT
from tests.test_efficiency import _fake_db

NOW = pd.Timestamp('2026-10-12 08:05Z')

@pytest.mark.parametrize('fill,expected', [
    ('2026-10-12 07:00', True), ('2026-10-12 08:00+01:00', True),
    ('2026-10-12 06:00Z', False), ('2026-10-12 08:00Z', False),
    ('2026-10-13 00:00Z', False), (None, False), ('broken', False), ('NaT', False),
])
def test_closed_hour_freshness(fill, expected):
    assert live.fresh_entry_fill(buy(filled_at=fill), NOW) is expected


def test_progressed_fresh_entry_is_result_only():
    e = buy(filled_at='2026-10-12 07:00Z')
    tracked = [(e, {'status': 'TP1_HIT', 'closed_at': None}, ['TP1'])]
    current, quiet, completed = live.entry_notification_plan([('ENTRY_TRIGGERED', e)], tracked, NOW)
    assert not current and not quiet and completed == {live._entry_key(e)}


def test_stale_pending_fill_is_not_fresh_entry():
    e = buy(bias_id=1)
    _, alerts = live.reconcile_entries([e], [{**e, 'status': 'PENDING'}])
    current, quiet, _ = live.entry_notification_plan(alerts, [], NOW)
    assert not current and quiet == {live._entry_key(e)}


def test_message_provenance_in_user_timezone():
    e = buy(story='D', bias_id=42)
    text = live.format_entry_alert('ENTRY_TRIGGERED', e, tz='Africa/Lagos')
    assert 'Origin: D story · bias #42' in text
    assert 'Fill H1 candle opened: 2026-10-12 03:00 WAT' in text
    assert 'Paper simulation only' in text and 'cTrader order ID' in text
    result = live.format_result_alert('SL', e, {'closed_at': '2026-10-12 03:00Z'}, tz='Africa/Lagos')
    assert 'Exit H1 candle opened: 2026-10-12 04:00 WAT' in result


@pytest.mark.parametrize('fill_hour,stop,expected', [(2, True, 'quiet'), (2, False, 'quiet'),
    (7, False, 'entry'), (7, True, 'result')])
def test_main_checks_outcome_before_announcing(monkeypatch, tmp_path, fill_hour, stop, expected):
    _, runs, sent = _fake_db(monkeypatch, {'pairs': 'EURUSD', 'daily_summary': 'off'})
    monkeypatch.setattr(live,'WEEKEND_MARKETS',())  # this fixture supplies only the EURUSD calculation
    e = buy(bias_id=None, filled_at=datetime(2026, 10, 12, fill_hour))
    entries = {}
    monkeypatch.setattr(db, 'get_entries', lambda p: [dict(x) for x in entries.values()])
    monkeypatch.setattr(db, 'upsert_entry', lambda row: entries.__setitem__(5, {**row, 'id': 5}) or 5)
    def update(eid, status, fields):
        if entries[eid]['status'] != status or entries[eid].get('closed_at') is not None:
            return 0
        entries[eid].update(fields)
        return 1
    monkeypatch.setattr(db, 'update_entry_result', update)
    monkeypatch.setattr(live, 'prepare_candles', lambda *a: {})
    monkeypatch.setattr(live.candles_store, 'DIR', str(tmp_path))
    data = [FLAT] * 8
    if stop: data[fill_hour] = (1, 2, -11, -9)
    monkeypatch.setattr(live, 'recent', lambda *a: bars(data))
    monkeypatch.setattr(live, 'compute_all', lambda jobs: [{'pair': 'EURUSD', 'rows': [], 'entries': [dict(e)]}])
    monkeypatch.setattr(live, 'datetime', type('Clock', (datetime,), {'now': classmethod(lambda cls,tz=None: NOW.to_pydatetime())}))
    assert live.main([]) == 0 and runs[1]['ok']
    paper = [x for x in sent if 'KK · PAPER' in x]
    if expected == 'quiet': assert not paper
    elif expected == 'entry': assert len(paper) == 1 and 'ENTRY TRIGGERED' in paper[0]
    else: assert len(paper) == 1 and 'PAPER UPDATE' in paper[0] and 'ENTRY TRIGGERED' not in paper[0]
    # a fill first seen after its hour has passed is BACKDATED: stored, never scored (2026-12-11 paper audit)
    assert entries[5]['status'] == ('BACKDATED' if expected == 'quiet' else 'SL_HIT' if stop else 'TRIGGERED')
    sent.clear()
    assert live.main([]) == 0
    assert not [x for x in sent if 'KK · PAPER' in x]
