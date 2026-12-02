from contextlib import contextmanager
from types import SimpleNamespace
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from webapp import replay_minutes as M


@pytest.fixture
def source(monkeypatch,tmp_path):
    monkeypatch.setattr(M,'CACHE_DIR',tmp_path)
    M._ATTEMPTS.clear()
    return 1795000020


def rows(lo,count):
    return [[lo+i*60,10,12,8,11] for i in range(count)]


def test_minute_cache_fetches_once_and_keeps_real_gaps(source,monkeypatch):
    lo=source-720*60;calls=[]
    def fetch(*args):
        calls.append(args)
        data=rows(lo,720)
        return data[:30]+data[31:]
    monkeypatch.setattr(M,'_fetch',fetch)
    first=M.load(None,'EURUSD',lo,source,source)
    second=M.load(None,'EURUSD',lo,source,source)
    assert first==second and len(calls)==1
    assert len(first['rows'])==719 and first['provider']=='ctrader'
    assert first['rows'][30][0]-first['rows'][29][0]==120
    assert all(r[0]+60<=source for r in first['rows'])


def test_minute_source_clips_unfinished_real_now(source,monkeypatch):
    lo=source-3600;seen=[]
    def fetch(db,pair,start,end,provider):
        seen.append(end)
        return rows(start,62)
    monkeypatch.setattr(M,'_fetch',fetch)
    result=M.load(None,'DVR25',lo,source+3600,source+30)
    assert seen==[source]
    assert len(result['rows'])==60 and result['provider']=='deriv'
    assert result['rows'][-1][0]+60==source


def test_request_and_payload_bounds(source,monkeypatch):
    for lo,hi in [(source-43201,source),(True,source),(source,source),(source,source-1)]:
        with pytest.raises(ValueError):M.load(None,'EURUSD',lo,hi,source)
    with pytest.raises(ValueError):M._validate(rows(source,1001),source,source+43200)
    with pytest.raises(ValueError):M._validate([[source+1,10,12,8,11]],source,source+60)
    with pytest.raises(ValueError):M._validate([[source,10,float('inf'),8,11]],source,source+60)
    with pytest.raises(ValueError):M._validate([[source,10,9,8,11]],source,source+60)
    with pytest.raises(ValueError):M._validate([[source,10,12,8,11],[source,10,12,8,10]],source,source+60)


def test_ctrader_requests_m1_and_closes_client(source,monkeypatch):
    from slk import jobs,alert_data
    calls=[]
    @contextmanager
    def lock(*a,**kw):
        assert kw['name']=='slk_personal_feed'
        yield True
    client=SimpleNamespace(close=lambda:calls.append('close'),get_symbols=lambda pairs:calls.append(pairs),
        trendbar_rows=lambda pair,period,lo,hi:calls.append(period) or [[lo,10,12,8,11,100]])
    monkeypatch.setattr(jobs,'feed_lock',lock)
    monkeypatch.setattr(alert_data,'_open_ctrader',lambda:client)
    result=M._fetch(None,'EURUSD',source-60,source,'ctrader')
    assert calls==[['EURUSD'],'M1','close'] and result==rows(source-60,1)


def test_deriv_requests_real_one_minute_granularity(source,monkeypatch):
    from slk import jobs,deriv
    calls=[]
    @contextmanager
    def lock(*a,**kw):yield True
    class Feed:
        def __init__(self,deadline):assert deadline>M.time.monotonic()
        def __enter__(self):return self
        def __exit__(self,*a):calls.append('close')
        def prefetch(self,pairs):assert pairs==['DVR25']
        def info(self,pair):return {'symbol':'R_25'}
        def request(self,payload):
            calls.append(payload)
            return {'candles':[dict(epoch=source-60,open=10,high=12,low=8,close=11)]}
    monkeypatch.setattr(jobs,'feed_lock',lock)
    monkeypatch.setattr(deriv,'Feed',Feed)
    result=M._fetch(None,'DVR25',source-3600,source,'deriv')
    assert calls[0]['granularity']==60 and calls[0]['count']==60
    assert calls[0]['end']==str(source-1)
    assert result==rows(source-60,1) and calls[-1]=='close'


def test_busy_missing_rate_limit_and_disk_cap(source,monkeypatch):
    monkeypatch.setattr(M,'_fetch',lambda *a:[])
    assert M.load(None,'EURUSD',source-60,source,source) is None
    assert not list(M.CACHE_DIR.glob('*.z'))
    M._ATTEMPTS.extend([M.time.monotonic()]*4)
    assert M.load(None,'EURUSD',source-60,source,source) is None
    monkeypatch.setattr(M,'MAX_BYTES',100)
    old=M.CACHE_DIR/'old.z';old.write_bytes(b'x'*80)
    M._save(M.CACHE_DIR/'new.z',rows(source-60,1),source)
    assert sum(p.stat().st_size for p in M.CACHE_DIR.glob('*.z'))<=100


def test_failed_cache_write_keeps_valid_data(source,monkeypatch):
    monkeypatch.setattr(M,'_fetch',lambda *a:rows(source-60,1))
    def fail(*args):raise OSError('No disk')
    monkeypatch.setattr(M,'_save',fail)
    assert M.load(None,'EURUSD',source-60,source,source)['rows']==rows(source-60,1)

def test_refresh_replaces_truncated_cached_window(source,monkeypatch):
    lo=source-600;calls=[]
    def fetch(*args):
        calls.append(1)
        return rows(lo,5 if len(calls)==1 else 10)
    monkeypatch.setattr(M,'_fetch',fetch)
    assert len(M.load(None,'EURJPY',lo,source,source)['rows'])==5
    assert len(M.load(None,'EURJPY',lo,source,source)['rows'])==5
    assert len(M.load(None,'EURJPY',lo,source,source,refresh=True)['rows'])==10
    assert len(calls)==2
