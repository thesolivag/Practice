import json
from types import SimpleNamespace

import pytest
import numpy as np
from slk.kk_filter_study import _tradeable_direction, read_signal_candidates, target_for

def fixture():
    b=dict(low=np.array([90.,80.]),high=np.array([110.,120.]),
           start=np.array(['2026-02-09','2026-02-10'],dtype='datetime64[ns]'),
           end=np.array(['2026-02-10','2026-02-11'],dtype='datetime64[ns]'))
    h=dict(start=np.array(['2026-02-11'],dtype='datetime64[ns]'),low=np.array([95.]),high=np.array([105.]))
    return SimpleNamespace(bars=lambda tf:b,piv=lambda tf:[(0,'L',92.,1),(1,'L',82.,1)],h1=h)

def test_nearest_known_unswept_target():
    p=fixture();t=target_for(p,True,100.,105.)
    assert t[1]==90.

def test_taken_liquidity_not_reused():
    p=fixture();p.h1['low'][0]=89.
    assert target_for(p,True,100.,105.)[1]==80.

def test_no_target_if_all_known_liquidity_taken():
    p=fixture();p.h1['low'][0]=79.
    assert target_for(p,True,100.,105.) is None

def test_target_must_offer_one_r():
    p=fixture()
    assert target_for(p,True,100.,115.)[1]==80.

def test_buy_target_mirror():
    p=fixture();p.piv=lambda tf:[(0,'H',108.,1),(1,'H',118.,1)]
    assert target_for(p,False,100.,95.)[1]==110.


def test_signal_reader_ignores_hourly_audit(tmp_path):
    rows = [{"id": "signal"}]
    (tmp_path / "GBPUSD-2026-02.json").write_text(json.dumps({"pair": "GBPUSD", "signals": rows}))
    (tmp_path / "GBPUSD-February-audit.json").write_text(json.dumps([{"at": "2026-02-10"}]))
    assert list(read_signal_candidates(tmp_path, "GBPUSD")) == rows


def test_signal_reader_rejects_malformed_monthly_manifest(tmp_path):
    path = tmp_path / "GBPUSD-2026-02.json"
    path.write_text("[]")
    with pytest.raises(ValueError, match=path.name):
        list(read_signal_candidates(tmp_path, "GBPUSD"))


def test_tradeable_direction_preserves_other_gates():
    permitted = {"side": "SELL", "story": "D", "status": "CONFIRMED"}
    assert _tradeable_direction([permitted], {"D", "W"}, "SELL")
    assert not _tradeable_direction([permitted | {"no_trade": True}], {"D", "W"}, "SELL")
    assert not _tradeable_direction([permitted | {"story": "M"}], {"D", "W"}, "SELL")
    assert not _tradeable_direction([permitted | {"status": "TAPPED"}], {"D", "W"}, "SELL")
    assert not _tradeable_direction([permitted], {"D", "W"}, "BUY")

