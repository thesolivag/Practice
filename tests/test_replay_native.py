from pathlib import Path
from types import SimpleNamespace
from contextlib import contextmanager
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from webapp import replay_native as N
from webapp import journal_replay as J


@pytest.fixture
def native(monkeypatch,tmp_path):
    monkeypatch.setattr(N,'CACHE_DIR',tmp_path)
    N._ATTEMPTS.clear()
    return J.epoch('2026-11-23T00:00:00Z')


def rows_at(start,n,step=86400):
    return [[start+i*step,10,12,8,11] for i in range(n)]


def test_native_page_cached_and_bounded(native,monkeypatch):
    calls=[]
    def fetch(db,pair,tf,lo,hi,provider):
        calls.append((lo,hi,provider))
        return N._validate(rows_at(hi-300*86400,300),'D',pair,lo,hi)
    monkeypatch.setattr(N,'_fetch',fetch)
    a=N.history(None,'DVR25','D',native,native,native)
    b=N.history(None,'DVR25','D',native,native,native)
    assert a['available'] and len(a['bars'])==300
    assert b['bars']==a['bars'] and len(calls)==1
    assert calls[0][1]-calls[0][0]==365*86400
    assert sum(p.stat().st_size for p in N.CACHE_DIR.glob('*.z'))<=N.MAX_BYTES


def test_future_and_unfinished_native_candles_omitted(native):
    before=native+14*3600
    bars=N._validate(rows_at(native-86400,4),'D','DVR25',native-86400,before)
    assert len(bars)==1
    assert bars[0]['end']==native
    assert all(b['end']<=before for b in bars)


def test_native_calendar_must_match_replay(native):
    with pytest.raises(ValueError,match='calendar'):
        N._validate(rows_at(native+3600,1),'D','DVR25',native,native+2*86400)


def test_weekly_daily_aggregation_requires_full_week(native):
    raw=rows_at(native,14)
    days=N._validate(raw,'D','DVR25',native,native+14*86400)
    weeks=N._weekly(days,'DVR25',native,native+14*86400)
    assert len(weeks)==2
    assert weeks[0]['end']==native+7*86400
    assert len(N._weekly(days[1:],'DVR25',native,native+14*86400))==1


def test_ctrader_calls_native_period_once(native,monkeypatch):
    from slk import jobs,alert_data
    calls=[]
    @contextmanager
    def lock(*a,**kw):yield True
    a,b=J._bucket(native,'W','EURUSD')
    client=SimpleNamespace(close=lambda: calls.append('close'),get_symbols=lambda pairs:None,
        trendbar_rows=lambda pair,period,lo,hi: calls.append(period) or [[a,10,12,8,11,100]])
    monkeypatch.setattr(jobs,'feed_lock',lock)
    monkeypatch.setattr(alert_data,'_open_ctrader',lambda:client)
    result=N._fetch(None,'EURUSD','W',a,b,'ctrader')
    assert calls==['W1','close'] and result[0]['end']==b


def test_rate_limit_invalid_boundaries_and_disk_eviction(native,monkeypatch):
    with pytest.raises(ValueError):N.history(None,'DVR25','D',native+1,native,native)
    with pytest.raises(ValueError):N.history(None,'DVR25','H1',native,native,native)
    N._ATTEMPTS.extend([N.time.monotonic()]*4)
    assert N.history(None,'DVR25','D',native,native,native)['status']=='busy'
    monkeypatch.setattr(N,'MAX_BYTES',100)
    N.CACHE_DIR.mkdir(exist_ok=True)
    old=N.CACHE_DIR/'old.z';old.write_bytes(b'x'*80)
    N._save(N.CACHE_DIR/'new.z',[dict(time=native,open=10,high=12,low=8,close=11)],native)
    assert sum(p.stat().st_size for p in N.CACHE_DIR.glob('*.z'))<=100

def test_cache_write_failure_keeps_valid_broker_page(native,monkeypatch):
    monkeypatch.setattr(N,'_fetch',lambda *a: N._validate(rows_at(native-86400,1),'D','DVR25',native-86400,native))
    def fail(*a):raise OSError('disk unavailable')
    monkeypatch.setattr(N,'_save',fail)
    assert N.history(None,'DVR25','D',native,native,native)['available']
