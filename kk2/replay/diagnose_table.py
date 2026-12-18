"""Per-record first-blocking-gate table for TRAIN trade records (uses the trace pickles of diagnose_trace).
python3 -m kk2.replay.diagnose_table  -> markdown on stdout.  HOLD-OUT ids are never read (split.json filter)."""
import collections
import pandas as pd
from kk2.replay.diagnose import GT, TRAIN, load, dirs_at, mstates_at, stage_hours, T


def row(rid):
    r = GT[rid]
    d = {"buy": 1, "sell": -1}.get(r["direction"], 0)
    res = load(r["pair"])
    a, b = T(r["date_window"]["start_utc"]), T(r["date_window"]["end_utc"])
    v = r.get("verification") or {}
    t = T(v["entry_first_touch"]) if v.get("entry_first_touch") else a
    dd = dirs_at(res, t)
    st = mstates_at(res, t)
    mach = res["machines"]
    conf_d = [(mach[m]["B"], str(mach[m]["rej_end"])[5:13]) for m, s in st.items() if s == "CONFIRMED" and mach[m]["dir"] == d]
    mis = [tf for tf in ("W", "D", "4H") if dd.get(tf) != d]
    # recent same-direction machines and how they ended
    rec = [m for m in mach.values() if m["dir"] == d and t - pd.Timedelta(days=14) <= m["rej_end"] <= t]
    ends = collections.Counter((m["B"], (m["cause"].get(m["state"]) or m["state"])) for m in rec)
    sh = stage_hours(res, d, a, b)
    att = collections.Counter(x[5] for x in res["attempts"] if a <= x[0] <= b and x[4] == d and x[5] not in ("no_break", "tf_not_allowed", "E0_before_confirm"))
    return dict(id=rid, pair=r["pair"], dir=r["direction"], tfs=f"{r['signal_tf']}/{r['entry_tf']}", conf=r["confidence"], t=str(t)[5:16],
                dirs=" ".join(f"{k}{dd.get(k, 0):+d}" for k in ("M", "W", "D", "4H")), mis=",".join(mis) or "-", storyline=("yes " + str(conf_d)) if conf_d else "NO",
                ends=dict(ends), hours=sh, attempts=dict(att))


if __name__ == "__main__":
    print("| id | pair dir | sig/entry TF | conf | fill (UTC) | engine MRB dirs | misaligned vs Kevin dir | CONFIRMED storyline same dir | fate of same-dir machines (14d before) | gate-pass hours / window | entry rejects |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for i in TRAIN:
        if GT[i]["call_type"] != "trade" or GT[i]["pair"] == "XAUUSD":
            continue
        x = row(i)
        h = x["hours"]
        print(f"| {x['id']} | {x['pair']} {x['dir']} | {x['tfs']} | {x['conf']} | {x['t']} | {x['dirs']} | {x['mis']} | {x['storyline']} | {x['ends']} | {h['gate_ok']}/{h['hours']} | {x['attempts']} |")
