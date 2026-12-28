import copy
import importlib.util
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from slk import alignment_bot as bot
from slk.alignment_status import scan_summary


def state_with_readings(readings):
    state = bot.initial()
    for pair, status in readings.items():
        state['pairs'][pair] = None
        state['last'][pair] = dict(status=status, confirmed=status,
            details='W UP 0.6001 2026-12-18 22:00 UTC', at='12-20 12:00 UTC',
            data_as_of='18 Dec 2026 22:00 UTC', fresh=True, market_closed=True)
    return state


def test_scan_matches_grouped_weekend_example_without_level_details():
    bullish = 'CADCHF CADJPY NZDCHF USDCHF USDJPY'.split()
    bearish = 'AUDUSD CHFJPY EURCAD EURGBP EURJPY EURNZD EURUSD GBPCAD GBPJPY GBPNZD GBPUSD NZDCAD NZDUSD XAUUSD'.split()
    state = state_with_readings({**dict.fromkeys(bullish, 'UP'), **dict.fromkeys(bearish, 'DOWN')})
    before = copy.deepcopy(state)
    text = scan_summary(state, datetime(2026, 12, 20, 12, tzinfo=timezone.utc))
    assert text.startswith('KK Alignment • Closed candles\n18 Dec 2026 · 22:00 UTC\nFriday close · weekend snapshot')
    assert '\n🟢 Bullish (5)\n' in text and '\n🔴 Bearish (14)\n' in text
    for pair in bullish + bearish:
        assert text.count(pair + ' · W D H4') == 1
    assert '0.6001' not in text and 'Alignment lost' not in text
    assert text.endswith('Direction only · /pairs for details')
    assert state == before


def test_summary_counts_mixed_missing_and_stale_readings_honestly():
    state = state_with_readings({'EURUSD': 'UP', 'GBPUSD': 'DOWN', 'CADJPY': 'MIXED', 'USDJPY': 'UNKNOWN'})
    state['pairs']['BTCUSD'] = None
    state['last']['GBPUSD']['fresh'] = False
    text = scan_summary(state)
    assert 'Bullish (1)' in text and 'Bearish (0)' in text
    assert 'Not aligned: 1' in text
    assert 'Unavailable / pending (2)\nBTCUSD · USDJPY' in text
    assert 'Awaiting fresh candles (1)' in text
    assert 'GBPUSD · W D H4 · last known DOWN · 18 Dec 2026 22:00 UTC' in text


def test_continuous_market_and_mixed_cutoffs_do_not_claim_friday_snapshot():
    state = state_with_readings({'EURUSD': 'UP', 'BTCUSD': 'DOWN'})
    state['last']['BTCUSD'].update(market_closed=False, data_as_of='20 Dec 2026 12:00 UTC')
    text = scan_summary(state)
    assert '18 Dec 2026 22:00 – 20 Dec 2026 12:00 UTC' in text
    assert 'Candle cutoffs vary by market.' in text
    assert 'weekend snapshot' not in text


def test_all_stale_or_unavailable_does_not_present_a_current_snapshot():
    state = state_with_readings({'EURUSD': 'DOWN', 'GBPUSD': 'UNAVAILABLE'})
    state['last']['EURUSD']['fresh'] = False
    text = scan_summary(state)
    assert 'No current closed-candle snapshot available.' in text
    assert 'Bullish (0)' in text and 'Bearish (0)' in text
    assert 'Awaiting fresh candles (1)' in text
    assert 'Unavailable / pending (1)' in text


def test_legacy_readings_use_checked_time_not_an_invented_candle_cutoff():
    state = state_with_readings({'GBPUSD': 'DOWN'})
    state['last']['GBPUSD'].pop('data_as_of')
    assert 'Checked 28 Dec 2026 · 11:05 UTC' in scan_summary(
        state, datetime(2026, 12, 28, 11, 5, tzinfo=timezone.utc))


def test_manual_scan_delivers_summary_with_pair_specific_frames_while_paused():
    state = state_with_readings({'GBPUSD': 'UP'})
    state['pairs']['GBPUSD'] = 'D H4'
    state['paused'] = True
    users = {'7': state}
    messages = []
    result = ('DOWN', 'D DOWN 1.2\nH4 DOWN 1.1',
              dict(fresh=True, data_as_of='28 Dec 2026 11:00 UTC', market_closed=False))
    bot.deliver(users, {'7': (state, {'GBPUSD': 'D H4'}, True)},
                {('GBPUSD', 'D H4'): result}, lambda uid, text: messages.append((uid, text)))
    assert len(messages) == 1 and messages[0][0] == 7
    assert 'Bearish (1)\nGBPUSD · D H4' in messages[0][1]
    assert 'Automatic alerts paused' in messages[0][1]
    assert state['paused'] and state['last']['GBPUSD']['confirmed'] == 'UP'
    assert 'D DOWN 1.2' in bot.command(state, '/check GBPUSD')


def test_automatic_changes_keep_detailed_alert_format():
    state = state_with_readings({'GBPUSD': 'UP'})
    sent = []
    bot.deliver({'7': state}, {'7': (state, {'GBPUSD': 'W D H4'}, False)},
        {('GBPUSD', 'W D H4'): ('DOWN', 'W DOWN\nD DOWN\nH4 DOWN', {'fresh': True})},
        lambda uid, text: sent.append(text))
    assert sent == ['GBPUSD | Alignment DOWN | W D H4\nW DOWN\nD DOWN\nH4 DOWN']


def test_full_preset_summary_fits_one_telegram_message():
    state = state_with_readings(dict.fromkeys(bot.LEGACY_DEFAULT_PAIRS | {'BTCUSD'}, 'DOWN'))
    for row in state['last'].values():
        row['fresh'] = False
    assert len(scan_summary(state)) < 3900


def test_scan_refresh_preserves_custom_watchlist_and_pause(monkeypatch):
    path = Path(__file__).resolve().parents[1] / 'scripts' / 'repair_alignment_report.py'
    spec = importlib.util.spec_from_file_location('summary_refresh', path)
    repair = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(repair)
    state = state_with_readings({'GBPUSD': 'UP'})
    state['pairs']['GBPUSD'] = 'D H4'
    state['paused'] = True
    original = copy.deepcopy(state['pairs'])
    monkeypatch.setenv('ALIGNMENT_BOT_TOKEN', 'test-token')
    monkeypatch.setattr(repair.web, 'initialize', lambda: None)
    def query(sql, args=None):
        return [{'bot_token': 'test-token'}] if 'bot_token' in sql else [{'prefs': json.dumps(state)}]
    monkeypatch.setattr(repair.db, 'query', query)
    @contextmanager
    def locked(uid):
        yield {str(uid): state}, {}
    monkeypatch.setattr(repair.web, 'locked', locked)
    monkeypatch.setattr(repair.web, 'tick', lambda uid: state.update(refresh=False))
    repair.main()
    assert state['pairs'] == original and state['paused'] is True
