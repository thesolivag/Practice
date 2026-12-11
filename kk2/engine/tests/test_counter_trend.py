"""spec/05: counter-trend ladder (CT), 2H bars/entries, engulf-bias path (EB), retest-of-BOS lifecycle (RB).  All new behaviour is default OFF."""
import os
from dataclasses import replace
from types import SimpleNamespace
import numpy as np
import pandas as pd
import pytest

from kk2.engine.bars import resample, load_h1
from kk2.engine.engine import Engine
from kk2.engine.entry import EntryEngine
from kk2.engine.ladders import ct_bias, EngulfBias, RetestBOS
from kk2.engine.levels import Level, LevelBook, BUY, SELL
from kk2.engine.params import DEFAULT
from kk2.engine.story import StoryEngine, Machine, CONFIRMED, PENDING
from kk2.engine.structure import LineStructure, Pivot, Break
from .helpers import mk_tf
from .test_entry import setup as entry_setup, BARS
from .test_bars import synth

CT = replace(DEFAULT, gate_mode="counter_trend")
T0 = np.datetime64("2024-03-01T00:00")


# ------------------------------------------------------------------ defaults
def test_defaults_off():
    assert DEFAULT.gate_mode == "WD4" and not DEFAULT.use_2h and not DEFAULT.engulf_bias and not DEFAULT.retest_bos
    assert DEFAULT.entry_tfs_for("D") == ("4H", "1H")


# ------------------------------------------------------------------ 2H bars / entry TF (spec/05 B)
def test_2h_two_bars_per_4h_and_no_lookahead():
    s = synth("2024-07-07 21:00", 24 * 20)
    h2, h4 = resample(s, "2H"), resample(s, "4H")
    assert h2["start"].iloc[0].hour == 21 and h2["start"].iloc[1].hour == 23 and (h2["end"] - h2["start"]).iloc[0] == pd.Timedelta(hours=2)
    # every 4H bar start/end coincides with a 2H bar start / the end of a 2H bar, and OHLC aggregates
    for _, r in h4.iloc[3:6].iterrows():
        parts = h2[(h2["start"] >= r["start"]) & (h2["end"] <= r["end"])]
        assert len(parts) == 2 and parts["high"].max() == r["high"] and parts["low"].min() == r["low"]
        assert parts["open"].iloc[0] == r["open"] and parts["close"].iloc[-1] == r["close"]
    cut = s.iloc[:333]
    part = resample(cut, "2H")
    assert part.equals(resample(s, "2H").iloc[:len(part)].reset_index(drop=True)) and part["end"].max() <= cut["time"].iloc[-1] + pd.Timedelta(hours=1)


def test_2h_entry_tfs_only_when_enabled():
    p = replace(DEFAULT, use_2h=True)
    assert p.entry_tfs_for("D") == ("4H", "2H", "1H") and p.entry_tfs_for("M") == ("4H", "2H")
    assert DEFAULT.entry_tfs_for("W") == ("4H", "1H")


def test_2h_cm_entry_model():
    e, bias, i = entry_setup()
    rows = [(o, h, l, c, i_ * 2 / 24, (i_ + 1) * 2 / 24) for i_, (o, h, l, c) in enumerate(BARS)]
    e.mtf["2H"] = mk_tf("2H", rows)
    e.structs["2H"] = LineStructure("2H")
    for o, h, l, c in BARS:
        e.structs["2H"].update(o, h, l, c)
    e.p = replace(DEFAULT, use_2h=True)
    o = e.on_tf_close("2H", i, bias)
    assert o is not None and o.tf_e == "2H" and o.model == "CM"
    assert e.on_tf_close("2H", i, dict(bias, entry_tfs=("1H",))) is None


# ------------------------------------------------------------------ CT ladder eligibility (spec/05 A1, A4)
def _machine(B="D", d=-1, fresh=True, next_period=False, confirm_hours=10, grade="HIGH", state=CONFIRMED):
    m = Machine("S", B, "4H", d, SimpleNamespace(price=1.0), 5, T0, (0.9, 1.1), 0, None, None, False, state=state,
                flags={"not_fresh": not fresh, "next_period": next_period}, grade=grade, confirm_end=T0 + np.timedelta64(confirm_hours, "h"))
    return m


def _story(machines, p=CT):
    s = StoryEngine(p, {}, {}, {})
    s.live = machines
    return s


NOW = T0 + np.timedelta64(30, "h")
OPP = {"M": 1, "W": 1, "D": 1, "4H": 1}                                  # a SELL storyline against an up stack: fails the with-trend gate


def test_ct_picks_storyline_failing_the_gate_and_flags_it():
    b = ct_bias(_story([_machine()]), OPP, NOW, CT)
    assert b is not None and b["ladder"] == "CT" and b["ct_flag"] is True and b["flags"]["counter_trend"] is True and b["dir"] == -1
    assert not b["a_plus_alignment"]


def test_ct_does_not_take_with_trend_storylines():
    aligned = {"M": -1, "W": -1, "D": -1, "4H": -1}
    assert ct_bias(_story([_machine()]), aligned, NOW, CT) is None   # WT ladder owns it (spec/05 A0)


def test_ct_requires_fresh_level_and_recent_breakout_and_dw_origin():
    assert ct_bias(_story([_machine(fresh=False)]), OPP, NOW, CT) is None            # A4 day-5 588-594
    assert ct_bias(_story([_machine(fresh=False)]), OPP, NOW, replace(CT, ct_require_fresh=False)) is not None
    assert ct_bias(_story([_machine(confirm_hours=-100)]), OPP, NOW, CT) is None     # older than ct_max_age_hours
    assert ct_bias(_story([_machine(B="M")]), OPP, NOW, CT) is None                  # M not in ct_build_tfs
    assert ct_bias(_story([_machine(state=PENDING)]), OPP, NOW, CT) is None          # needs the lower-TF breakout (CT3)


def test_ct_optional_next_period_filter():
    p = replace(CT, ct_require_next_period=True)
    assert ct_bias(_story([_machine(next_period=False)]), OPP, NOW, p) is None
    assert ct_bias(_story([_machine(next_period=True)]), OPP, NOW, p) is not None


def test_ct_prefers_higher_origin_tf():
    b = ct_bias(_story([_machine(B="D"), _machine(B="W")]), OPP, NOW, CT)
    assert b["driving_tf"] == "W"


# ------------------------------------------------------------------ CT stop / grade / flag (A3, A4)
def _wide_stop_bars(low):
    b = list(BARS)
    o, h, l, c = b[1]
    b[1] = (o, h, low, c)
    return b


def test_ct_stop_cap_15_pips_vs_with_trend_20():
    bars = _wide_stop_bars(1.0991)                                    # stop 1.0990 -> risk 18 pips
    e, bias, i = entry_setup(bars=bars)
    assert e.on_tf_close("4H", i, bias) is not None                    # WT cap 20
    e, bias, i = entry_setup(bars=bars)
    assert e.on_tf_close("4H", i, dict(bias, ladder="CT", ct_flag=True)) is None and e.rejects.get("stop_cap") == 1
    e, bias, i = entry_setup()                                         # 13-pip stop fits both
    assert e.on_tf_close("4H", i, dict(bias, ladder="CT", ct_flag=True)) is not None


def test_ct_orders_carry_flag_and_lower_grade_and_never_a_plus():
    e, bias, i = entry_setup()
    bias["flags"] = {}
    wt = e.on_tf_close("4H", i, dict(bias, ladder="WT", ct_flag=False))
    e2, bias2, i2 = entry_setup()
    bias2["flags"] = {}
    ct = e2.on_tf_close("4H", i2, dict(bias2, ladder="CT", ct_flag=True))
    assert wt.flags["counter_trend"] is False and wt.ladder == "WT"
    assert ct.flags["counter_trend"] is True and ct.ladder == "CT"
    assert ct.score == wt.score - DEFAULT.ct_grade_penalty
    big = replace(DEFAULT, grade_a_plus_min=1, grade_a_min=1)
    e3, bias3, i3 = entry_setup(params=big)
    bias3["flags"] = {}
    assert e3.on_tf_close("4H", i3, dict(bias3, ladder="WT", ct_flag=False)).grade == "A+"
    e4, bias4, i4 = entry_setup(params=big)
    bias4["flags"] = {}
    assert e4.on_tf_close("4H", i4, dict(bias4, ladder="CT", ct_flag=True)).grade == "A"


def test_ct_optional_zone_on_kl_filter():
    p = replace(DEFAULT, ct_require_zone_kl=True)
    e, bias, i = entry_setup(params=p)
    assert e.on_tf_close("4H", i, dict(bias, ladder="CT", ct_flag=True)) is None and e.rejects.get("ct_zone_not_on_kl") == 1


# ------------------------------------------------------------------ engulf-bias path (spec/05 C)
def _eb_engine(prev, cur, level_price=1.1000, fresh=True, origin=+1, p=None):
    p = p or replace(DEFAULT, engulf_bias=True)
    rows = [(prev[0], prev[1], prev[2], prev[3], 0, 4 / 24), (cur[0], cur[1], cur[2], cur[3], 4 / 24, 8 / 24)]
    lv = Level("D", "V", level_price, 0, np.datetime64("2023-12-01T00:00"), BUY if origin > 0 else SELL, origin)
    lv.events.append((np.datetime64("2023-12-01T00:00"), "FRESH" if fresh else "USED"))
    if not fresh:
        lv.events[0] = (np.datetime64("2023-12-01T00:00"), "USED")
    book = SimpleNamespace(active=[lv])
    return SimpleNamespace(p=p, mtf={"4H": mk_tf("4H", rows)}, books={"D": book, "4H": SimpleNamespace(active=[])}, ladder_machines={})


def test_engulf_bias_fully_bullish_engulf_at_fresh_daily_level_arms_a_machine():
    prev, cur = (1.1015, 1.1020, 1.0990, 1.1005), (1.1000, 1.1030, 1.0980, 1.1025)   # bearish then bullish body-covering, takes the low, level 1.1000 inside
    e = _eb_engine(prev, cur)
    eb = EngulfBias(e)
    eb.on_4h_close(1)
    assert len(eb.machines) == 1 and eb.machines[0].dir == 1 and eb.machines[0].inval_price == 1.0980
    b = eb.biases({"W": -1, "D": 1, "4H": 1})[0]
    assert b["ladder"] == "EB" and b["ct_flag"] is True and b["entry_tfs"] == ("1H",)           # counter to W -> flag
    assert eb.biases({"W": 1, "D": 1, "4H": 1})[0]["ct_flag"] is False
    assert e.ladder_machines[eb.machines[0].id] is eb.machines[0]


def test_engulf_bias_needs_sweep_level_and_freshness():
    nosweep = (1.1000, 1.1030, 1.0992, 1.1025)                                              # low above prev low 1.0990: not "fully" engulfing
    eb = EngulfBias(_eb_engine((1.1015, 1.1020, 1.0990, 1.1005), nosweep)); eb.on_4h_close(1)
    assert eb.machines == []
    eb = EngulfBias(_eb_engine((1.1015, 1.1020, 1.0990, 1.1005), (1.1000, 1.1030, 1.0980, 1.1025), level_price=1.1100)); eb.on_4h_close(1)
    assert eb.machines == []                                                                # no key level inside the engulf
    eb = EngulfBias(_eb_engine((1.1015, 1.1020, 1.0990, 1.1005), (1.1000, 1.1030, 1.0980, 1.1025), fresh=False)); eb.on_4h_close(1)
    assert eb.machines == []                                                                # level already used
    eb = EngulfBias(_eb_engine((1.1015, 1.1020, 1.0990, 1.1005), (1.1000, 1.1030, 1.0980, 1.1025), origin=-1)); eb.on_4h_close(1)
    assert eb.machines == []                                                                # wrong role (resistance) for a bullish engulf


def test_engulf_bias_invalidated_by_close_beyond_extreme_and_by_age():
    e = _eb_engine((1.1015, 1.1020, 1.0990, 1.1005), (1.1000, 1.1030, 1.0980, 1.1025))
    eb = EngulfBias(e); eb.on_4h_close(1)
    m = eb.machines[0]
    rows = [(1.1, 1.1, 1.1, 1.1, 0, 1 / 24)] * 2
    e.mtf["4H"] = mk_tf("4H", [(1.1015, 1.102, 1.099, 1.1005, 0, 1 / 6), (1.1, 1.103, 1.098, 1.1025, 1 / 6, 2 / 6), (1.10, 1.10, 1.09, 1.0975, 2 / 6, 3 / 6)])
    eb.on_4h_close(2)
    assert m.state != CONFIRMED                                                             # close 1.0975 < extreme 1.0980
    e2 = _eb_engine((1.1015, 1.1020, 1.0990, 1.1005), (1.1000, 1.1030, 1.0980, 1.1025), p=replace(DEFAULT, engulf_bias=True, eb_max_age_4h=0))
    eb2 = EngulfBias(e2); eb2.on_4h_close(1)
    e2.mtf["4H"] = mk_tf("4H", [(1.1015, 1.102, 1.099, 1.1005, 0, 1 / 6), (1.1, 1.103, 1.098, 1.1025, 1 / 6, 2 / 6), (1.1025, 1.104, 1.102, 1.103, 2 / 6, 3 / 6)])
    eb2.on_4h_close(2)
    assert eb2.machines[0].state != CONFIRMED


# ------------------------------------------------------------------ retest of BOS (spec/05 D)
def _rb_engine(d=-1, level=1.1000, age_days=1):
    e = SimpleNamespace(p=replace(DEFAULT, retest_bos=True), ladder_machines={})
    brk_end = T0 + np.timedelta64(24 * 3, "h")
    e.mrb = {"D": SimpleNamespace(breaks=[Break("D", d, level, 3, 7, brk_end, "BOS")])}
    rows = [(1.0990, 1.1005, 1.0985, 1.0995, 0, 1 / 24)]
    # one H1 bar `age_days` after the break; wick to the level and back
    t = brk_end + np.timedelta64(24 * age_days, "h")
    import pandas as _pd
    df = _pd.DataFrame({"start": [t], "end": [t + np.timedelta64(1, "h")], "open": [1.0990], "high": [1.1005], "low": [1.0985], "close": [1.0995], "n": 1})
    from kk2.engine.bars import TFBars
    e.mtf = {"1H": TFBars("1H", df), "D": mk_tf("D", [(1.1, 1.1, 1.1, 1.1, 0, 1)])}
    return e


ALIGNED_DN = {"M": -1, "W": -1, "D": -1, "4H": -1}


def test_retest_bos_arms_on_wick_to_broken_level_inside_forming_d_candle():
    e = _rb_engine()
    rb = RetestBOS(e)
    rb.on_h1_close(0, ALIGNED_DN)
    assert len(rb.machines) == 1 and rb.machines[0].dir == -1
    b = rb.biases(ALIGNED_DN, e.mtf["1H"].end[0])[0]
    assert b["ladder"] == "RB" and b["ct_flag"] is False
    rb.on_h1_close(0, ALIGNED_DN)
    assert len(rb.machines) == 1                                                            # first retest of a break only


def test_retest_bos_needs_alignment_recent_break_and_close_back():
    rb = RetestBOS(_rb_engine()); rb.on_h1_close(0, {"M": -1, "W": 1, "D": -1, "4H": -1}); assert rb.machines == []
    rb = RetestBOS(_rb_engine(age_days=9)); rb.on_h1_close(0, ALIGNED_DN); assert rb.machines == []     # older than rb_max_age_d
    e = _rb_engine(level=1.0990)                                                            # bar closes (1.0995) above the level: not a rejection for a sell
    rb = RetestBOS(e); rb.on_h1_close(0, ALIGNED_DN); assert rb.machines == []


def test_retest_bos_life_and_daily_close_kill():
    e = _rb_engine()
    rb = RetestBOS(e); rb.on_h1_close(0, ALIGNED_DN)
    m = rb.machines[0]
    e.mtf["D"] = mk_tf("D", [(1.1, 1.102, 1.099, 1.1015, 0, 1)])
    rb.on_d_close(0)
    assert m.state != CONFIRMED                                                             # D close above the level kills a sell retest
    e = _rb_engine()
    rb = RetestBOS(e); rb.on_h1_close(0, ALIGNED_DN)
    rb.machines[0].confirm_end = rb.machines[0].confirm_end - np.timedelta64(48, "h")
    rb.on_h1_close(0, ALIGNED_DN)
    assert rb.machines[0].state != CONFIRMED


# ------------------------------------------------------------------ integration on price data
DATA = "/tmp/claude-0/s/439278906345/scratchpad/prices/EURUSD_H1.csv.gz"
needs_data = pytest.mark.skipif(not os.path.exists(DATA), reason="price data not present")
ALL = replace(DEFAULT, gate_mode="counter_trend", use_2h=True, engulf_bias=True, retest_bos=True)
NO2H = replace(ALL, use_2h=False)


@pytest.fixture(scope="module")
def runs():
    h = load_h1(DATA).iloc[:11000]
    return h, Engine("EURUSD", h, DEFAULT).run(), Engine("EURUSD", h, ALL).run(), Engine("EURUSD", h, NO2H).run()


@needs_data
def test_with_trend_signals_unchanged_when_new_ladders_are_on(runs):
    """daily limits are per ladder: the WT ladder's orders are bit-identical with every new module switched on."""
    h, base, allr, no2h = runs
    a = base.signals[base.signals["ladder"] == "WT"]
    b = no2h.signals[no2h.signals["ladder"] == "WT"]
    assert set(no2h.signals["ladder"]) >= {"WT", "CT"}
    assert len(a) == len(b) > 0
    assert (a["entry"].values == b["entry"].values).all() and (a["stop"].values == b["stop"].values).all() and (a["time"].values == b["time"].values).all()
    ta, tb = base.trades, no2h.trades[no2h.trades["ladder"] == "WT"]
    assert len(ta) == len(tb) and (ta["r"].values == tb["r"].values).all()


@needs_data
def test_every_signal_and_trade_carries_ladder_and_counter_trend_flag(runs):
    h, base, allr, _ = runs
    for r in (base, allr):
        assert r.signals["ladder"].notna().all() and r.signals["f_counter_trend"].isin([True, False]).all()
        assert "ambiguous" in r.trades.columns
    assert not base.signals["f_counter_trend"].any() and (base.signals["ladder"] == "WT").all()
    ct = allr.signals[allr.signals["ladder"] == "CT"]
    assert len(ct) > 0 and ct["f_counter_trend"].all() and (ct["grade"] != "A+").all()
    assert not allr.signals[allr.signals["ladder"] == "WT"]["f_counter_trend"].any()


@needs_data
def test_no_lookahead_with_all_new_modules(runs):
    h, base, full, _ = runs
    cut_n = 8500
    cut = Engine("EURUSD", h.iloc[:cut_n], ALL).run()
    cut_time = h["time"].iloc[cut_n - 1] + pd.Timedelta(hours=1)
    a = full.signals[full.signals["time"] <= cut_time].drop(columns=["status"]).reset_index(drop=True)
    b = cut.signals.drop(columns=["status"]).reset_index(drop=True)
    assert len(b) > 0 and set(b["ladder"]) >= {"WT", "CT"}
    cols = sorted(set(a.columns) | set(b.columns))
    pd.testing.assert_frame_equal(a.reindex(columns=cols), b.reindex(columns=cols), check_dtype=False)
    ta = full.trades[full.trades["exit_time"] < cut_time].reset_index(drop=True)
    tb = cut.trades[cut.trades["exit_time"] < cut_time].reset_index(drop=True)
    cols = sorted(set(ta.columns) | set(tb.columns))
    pd.testing.assert_frame_equal(ta.reindex(columns=cols), tb.reindex(columns=cols), check_dtype=False)


@needs_data
def test_signals_well_formed_for_every_ladder(runs):
    _, _, allr, _ = runs
    s = allr.signals
    long = s["dir"] > 0
    assert (s.loc[long, "stop"] < s.loc[long, "entry"]).all() and (s.loc[long, "target"] > s.loc[long, "entry"]).all()
    assert (s.loc[~long, "stop"] > s.loc[~long, "entry"]).all() and (s.loc[~long, "target"] < s.loc[~long, "entry"]).all()
    pip = 0.0001
    ct = s[s["ladder"] == "CT"]
    assert ((ct["entry"] - ct["stop"]).abs() / pip <= DEFAULT.ct_stop_cap_fx_pips + 1e-6).all()
    assert (ct["rr"] >= DEFAULT.ct_min_rr).all()
