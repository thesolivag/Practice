from slk.kk_target_comparison import evaluate_exit


def test_complete_minute_data_resolves_entry_before_target_in_same_hour():
    t = 1794837600
    order = {"side": "SELL", "entry": 100, "stop": 102}
    h1 = [(t, 99, 101, 96, 98)]
    minutes = [(t + i * 60, 99, 99, 98, 99) for i in range(60)]
    minutes[1] = (t + 60, 99, 101, 98, 99)
    minutes[2] = (t + 120, 98, 99, 96, 98)

    result = evaluate_exit(h1, 0, order, 97, minute_loader=lambda _: minutes)
    assert result == {"status": "WIN", "r": 1.5, "exit_at": t + 120, "used_m1": True}
    assert evaluate_exit(h1, 0, order, 97, minute_loader=lambda _: minutes[:-1])["status"] == "UNKNOWN"
