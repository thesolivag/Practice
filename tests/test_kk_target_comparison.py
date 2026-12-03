from slk.kk_target_comparison import evaluate_exit, first_fill


def test_fill_is_common_but_exit_on_fill_candle_is_ambiguous():
    active = 1794837600
    order = dict(side="SELL", observed_at=active, entry=100, stop=102, tp2=93)
    rows = [(active, 99, 101, 97, 99), (active + 3600, 99, 100, 93, 94)]
    fill = first_fill(rows, order)
    assert fill == {"status": "FILLED", "bar": 0, "fill_at": active}
    assert evaluate_exit(rows, fill["bar"], order, 98)["status"] == "UNKNOWN"
    assert evaluate_exit(rows, fill["bar"], order, 94)["r"] == 3
    assert evaluate_exit(rows, fill["bar"], order, 93)["r"] == 3.5


def test_local_target_swept_before_fill_stays_unavailable():
    active = 1794837600
    order = dict(side="SELL", observed_at=active, entry=100, stop=102, tp2=93)
    rows = [(active, 98, 99, 95, 97), (active + 3600, 99, 100, 97, 98)]
    fill = first_fill(rows, order)
    assert fill["bar"] == 1
    assert evaluate_exit(rows, fill["bar"], order, 96, require_unswept=True) == {
        "status": "NO_TARGET", "reason": "LOCAL_TARGET_SWEPT_BEFORE_FILL",
    }
