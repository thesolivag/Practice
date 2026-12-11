"""Break-and-retest entry (trader's correction 2026-12-11): a sell retests a BROKEN V-shape line, a buy a broken
A-shape line; a return to the same unbroken level is not the entry. Plus the paper fixes: rollover fills and
back-dated fills."""
import numpy as np
import pandas as pd

from slk import entry, kk_paper, live

CFG = {**entry.DEFAULT, **kk_paper.entry_config({"entry_tfs": entry.ENTRY_TFS})}


def bars(rows):
    o, h, l, c = (np.array(x, float) for x in zip(*rows))
    return {"open": o, "high": h, "low": l, "close": c}


# V-shape at 1.1000: c1 bear closes 1.1000, c2 bull, c3 wicks to 1.1000 and closes above; rally; then a close
# below 1.1000 (the break), price below the line afterwards
V_THEN_BREAK = [
    (1.1030, 1.1032, 1.0998, 1.1000),  # 0 c1 bear, close = line 1.1000
    (1.1000, 1.1025, 1.0999, 1.1020),  # 1 c2 bull
    (1.1020, 1.1028, 1.1000, 1.1015),  # 2 c3: wick to the line, close back above
    (1.1015, 1.1040, 1.1012, 1.1035),  # 3 rally
    (1.1035, 1.1036, 1.1005, 1.1008),  # 4 back down, still above the line
    (1.1008, 1.1010, 1.0970, 1.0975),  # 5 CLOSE below the line: break
    (1.0975, 1.0985, 1.0960, 1.0965),  # 6
]


def test_sell_uses_a_broken_v_shape_line():
    got = entry.break_retest_patterns(bars(V_THEN_BREAK), True, CFG, 0.0001)
    assert len(got) == 1
    p = got[0]
    assert p["c1"] == 0 and p["bo"] == 5 and abs(p["line"] - 1.1000) < 1e-12
    assert p["zx"] >= 1.1032  # stop side: above the V zone


def test_unbroken_v_shape_is_not_a_sell_level_and_not_a_buy_level():
    unbroken = V_THEN_BREAK[:5]
    assert entry.break_retest_patterns(bars(unbroken), True, CFG, 0.0001) == []
    # a buy needs a broken A-shape: the V-shape itself never qualifies, broken or not
    assert entry.break_retest_patterns(bars(V_THEN_BREAK), False, CFG, 0.0001) == []


def test_buy_is_the_mirror_on_a_broken_a_shape():
    mirror = [(2.2 - o, 2.2 - l, 2.2 - h, 2.2 - c) for o, h, l, c in V_THEN_BREAK]
    got = entry.break_retest_patterns(bars(mirror), False, CFG, 0.0001)
    assert len(got) == 1 and got[0]["bo"] == 5 and abs(got[0]["line"] - 1.1000) < 1e-12


def test_rollover_hour_is_not_a_fill():
    starts = pd.to_datetime(["2026-12-10 21:00", "2026-12-10 22:00", "2026-12-10 23:00"]).to_numpy()
    assert entry._rollover_hour(starts).tolist() == [False, True, False]  # 22:00 UTC = 17:00 New York (winter)
    summer = pd.to_datetime(["2026-07-10 21:00"]).to_numpy()
    assert entry._rollover_hour(summer).tolist() == [True]


def test_first_seen_stale_fill_is_backdated_not_scored():
    e = {"bias_id": 1, "tf": "H4", "side": "BUY", "entry": 1.0, "status": "TRIGGERED",
         "filled_at": pd.Timestamp("2026-11-30 18:00").to_pydatetime()}
    writes, alerts = live.reconcile_entries([e], [], now="2026-12-03 21:45")
    assert writes == [{**e, "status": "BACKDATED"}] and alerts == []
    fresh = {**e, "filled_at": pd.Timestamp("2026-12-03 20:00").to_pydatetime()}
    writes, alerts = live.reconcile_entries([fresh], [], now="2026-12-03 21:10")
    assert writes[0]["status"] == "TRIGGERED" and alerts == [("ENTRY_TRIGGERED", fresh)]
    assert live.track_entries([{**e, "status": "BACKDATED"}], None) == []
