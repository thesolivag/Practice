from slk.bishop_rr_recovery_cron import CachedMinutes,retry_delay,fingerprint
from test_bishop_unknown_jobs import fixture
from slk import bishop_year_replay as Y
import time

def test_cached_minutes_revalidate_and_resume_without_broker(tmp_path):
    row,feed,end,minute=fixture([(102,111,101,110)])
    h=feed['bars'][0]
    Y.dump(tmp_path/(h.start.strftime('%Y%m%dT%H%M')+'.json.gz'),{'validation':'60_MINUTES_EXACT_H1_ROLLUP','m1_rows':[(int(b.start.timestamp()),b.open_ticks,b.high_ticks,b.low_ticks,b.close_ticks) for b in minute]})
    loader=CachedMinutes('TEST',feed['instrument'],tmp_path,time.monotonic()+10)
    assert loader(h)==minute

def test_time_budget_retries_hourly_and_unknown_data_daily():
    assert retry_delay([{'reason':'JOB_TIME_BUDGET'}])==3600
    assert retry_delay([{'reason':'MISSING_OR_DUPLICATE_MINUTES'}])==86400

def test_fingerprint_ignores_scan_clock_but_tracks_unknown_observations():
    a={'variants':{'1':{'observation':{'outcome':'CENSORED','censor_reason':'x'}}},'history_to':'old'}
    assert fingerprint(a)==fingerprint({**a,'history_to':'new'})
    assert fingerprint(a)!=fingerprint({'variants':{}})
