"""Per-record gate trace for TRAIN trade records (reads pickles from diagnose_trace).  Prints a digest per record.
Usage: python3 -m kk2.replay.diagnose [ID ...]   (default: all TRAIN trade records).  HOLD-OUT ids are refused."""
import json, os, pickle, sys, bisect
import pandas as pd
from kk2.replay.diagnose_trace import DIAG, T

HERE = os.path.dirname(os.path.abspath(__file__))
GT = {r["id"]: r for r in json.load(open(os.path.join(HERE, "ground_truth.json")))}
SPLIT = json.load(open(os.path.join(HERE, "split.json")))
TRAIN = SPLIT["train"]
_cache = {}


def load(pair):
    if pair not in _cache:
        _cache[pair] = pickle.load(open(os.path.join(DIAG, f"{pair}.pkl"), "rb"))
    return _cache[pair]


def dirs_at(res, t):
    k = None
    for tt, d in res["dirlog"]:
        if tt <= t:
            k = d
        else:
            break
    return k or {}


def mstates_at(res, t):
    st = {}
    for tt, mid, s in res["mlog"]:
        if tt > t:
            break
        st[mid] = s
    return st


def stage_hours(res, d, a, b):
    """per hour in [a,b]: (confirmed_dir_d, gate_ok_for_confirmed_dir_d) counts."""
    mlog = res["mlog"]
    hrs = pd.date_range(a.ceil("h"), b.floor("h"), freq="h")
    st, j, nconf, ngate, ngate_nh4, nW, nD, n4 = {}, 0, 0, 0, 0, 0, 0, 0
    dl = res["dirlog"]; k = 0; cd = {}
    mach = res["machines"]
    for t in hrs:
        while j < len(mlog) and mlog[j][0] <= t:
            st[mlog[j][1]] = mlog[j][2]; j += 1
        while k < len(dl) and dl[k][0] <= t:
            cd = dl[k][1]; k += 1
        conf = [m for m, s in st.items() if s == "CONFIRMED" and mach[m]["dir"] == d]
        if conf:
            nconf += 1
            if cd.get("W") == d and cd.get("D") == d:
                ngate_nh4 += 1
                if cd.get("4H") == d:
                    ngate += 1
        nW += cd.get("W") == d; nD += cd.get("D") == d; n4 += cd.get("4H") == d
    return dict(hours=len(hrs), confirmed=nconf, WD_ok=ngate_nh4, gate_ok=ngate, W=nW, D=nD, H4=n4)


def digest(rid, wide_days=12):
    r = GT[rid]
    assert rid in TRAIN, "HOLD-OUT record refused: " + rid
    res = load(r["pair"])
    d = {"buy": 1, "sell": -1}.get(r["direction"], 0)
    a, b = T(r["date_window"]["start_utc"]), T(r["date_window"]["end_utc"])
    print("=" * 100)
    print(rid, r["pair"], r["direction"], "sigTF", r["signal_tf"], "entryTF", r["entry_tf"], "win", a, "->", b,
          "E", r["entry"], "S", r["stop"], "T", r["target"], "rr", r["rr_stated"], r["confidence"])
    v = r.get("verification") or {}
    print("  verify:", v.get("entry_first_touch"), v.get("observed_outcome"), v.get("agrees_with_stated"), v.get("verification_status"))
    print("  dirs @start:", dirs_at(res, a), " @end:", dirs_at(res, b))
    print("  stage hours:", stage_hours(res, d, a, b))
    print("  dir changes in window:")
    for tt, dd in res["dirlog"]:
        if a - pd.Timedelta(days=3) <= tt <= b:
            print("    ", tt, {k: v for k, v in dd.items()})
    print("  machines (dir=%d) formed from -%dd to end:" % (d, wide_days))
    st_last = {}
    for tt, mid, s in res["mlog"]:
        st_last.setdefault(mid, []).append((tt, s))
    for mid, m in res["machines"].items():
        if m["dir"] == d and a - pd.Timedelta(days=wide_days) <= m["rej_end"] <= b:
            print("    ", mid, m["B"], "rej", m["rej_end"], "K=%.5f" % m["K"], "tap", m["tap"], "R=%s" % m["R"], "same_candle", m["same_candle"],
                  "grade", m["grade"], "conf", m["confirm_end"], [(str(t)[5:16], s[:5]) for t, s in st_last[mid]])
    print("  attempts in window (dir match):")
    n = 0
    for t, tf, mid, B, dd, out, *_ in res["attempts"]:
        if a <= t <= b and dd == d and out not in ("no_break","tf_not_allowed","E0_before_confirm"):
            print("    ", t, tf, mid, out); n += 1
    na = sum(1 for t, tf, mid, B, dd, out, *_ in res["attempts"] if a <= t <= b and dd == d)
    print("   (attempts total with bias dir match: %d, shown with a reject/order: %d)" % (na, n))
    sig = res["sig"]
    if len(sig):
        s = sig[(sig.time >= a - pd.Timedelta(days=1)) & (sig.time <= b + pd.Timedelta(days=1))]
        print("  orders in window:", s[["time", "tf_e", "dir", "entry", "stop", "target", "rr", "status"]].to_string() if len(s) else "none")


if __name__ == "__main__":
    ids = sys.argv[1:] or [i for i in TRAIN if GT[i]["call_type"] == "trade"]
    for i in ids:
        digest(i)
