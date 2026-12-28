from datetime import datetime, timezone
from types import SimpleNamespace
from slk.trading_session import started_at,current
from slk.demo_execution import definite_rejection
from ctrader.client import CTraderError,TradingRefused
import json
from contextlib import contextmanager
from pathlib import Path
import importlib.util
import pytest


def test_session_cutoff_supports_worker_and_web_settings():
    worker=SimpleNamespace(get_setting=lambda k,d:'1000')
    web=SimpleNamespace(get_settings=lambda:{'trading_session_started_at':'1000'})
    assert started_at(worker)==started_at(web)==1000
    rows=[{'created_at':999},{'created_at':datetime.fromtimestamp(1000,timezone.utc)},
          {'created_at':'1970-01-01T00:16:41+00:00'}]
    assert current(rows,1000)==rows[1:]
    assert current(rows,0) is rows


def test_known_refusals_do_not_become_unknown_submissions():
    assert definite_rejection(TradingRefused('kill switch'))
    assert definite_rejection(CTraderError('UNKNOWN_ERROR','TRADE permission required'))
    assert definite_rejection(CTraderError('TRADING_BAD_VOLUME','bad volume'))
    assert not definite_rejection(TimeoutError())
    assert not definite_rejection(ConnectionError())
    assert not definite_rejection(CTraderError('ACCOUNT_DISCONNECTED','disconnected after send'))


def reset_module():
    path=Path(__file__).resolve().parents[1]/'scripts/reset_trading_session.py'
    spec=importlib.util.spec_from_file_location('reset_session_test',path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod


def test_reset_requires_backup_before_touching_database(tmp_path,monkeypatch):
    mod=reset_module();monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mod.db,'get_setting',lambda *a:pytest.fail('Database must not change before backup'))
    with pytest.raises(RuntimeError,match='backup'):mod.main()


def test_reset_refuses_any_broker_exposure_before_writing_records(tmp_path,monkeypatch):
    mod=reset_module();monkeypatch.chdir(tmp_path)
    (tmp_path/'backup-output').mkdir();(tmp_path/'backup-output/full.dump.gpg').write_bytes(b'verified-backup')
    monkeypatch.setattr(mod.db,'get_setting',lambda *a:'off')
    monkeypatch.setattr(mod.db,'query',lambda *a:[])
    monkeypatch.setattr(mod.db,'connect',lambda:pytest.fail('Reset must refuse before transaction'))
    monkeypatch.setattr(mod.execution,'account_routes',lambda:{k:{'account_id':str(i)} for i,k in enumerate(mod.execution.ROUTES)})
    @contextmanager
    def lock(*a,**k):yield True
    monkeypatch.setattr(mod,'feed_lock',lock)
    class Broker:
        account_is_live=False;permission_scope='SCOPE_TRADE'
        def __init__(self,**k):pass
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def get_positions(self):return [{'position_id':1}]
    monkeypatch.setattr(mod,'CTraderClient',Broker)
    with pytest.raises(RuntimeError,match='exposure'):mod.main()
