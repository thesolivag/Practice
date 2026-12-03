from slk.kk_target_policy import FIXED, LOCAL, choose_exit


def test_target_choice_uses_only_approval_evidence():
    assert choose_exit({"local_evidence": {"price": None}})[0] == FIXED
    row = {"local_evidence": {"price": 1.2, "source": "H4 unswept swing wick"},
           "exits": {FIXED: {"status": "WIN"}, LOCAL: {"status": "LOSS"}}}
    assert choose_exit(row) == (LOCAL, "H4 unswept swing wick")
