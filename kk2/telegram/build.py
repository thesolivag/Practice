"""Step 1: normalise the 5 agents' photo readings of Kevin King's Telegram posts into one row per DISTINCT trade.

python3 -m kk2.telegram.build [--tg DIR] [--out kk2/telegram/kevin_trades.json]

Input  tg/detail_0..4.jsonl (439 records, one per post; formats differ between agents: numbers, lists, free strings with '~',
       ranges, 'positions' lists for stacked/multi-pair posts).
Output kevin_trades.json: {"meta": ..., "trades": [...], "context_posts": [...]}.

Normalisation rules (all mechanical, documented here):
  * Instruments: the 26 FX pairs with H1 data + XAUUSD.  Crypto / indices are dropped (counted in meta).
  * Numbers are pulled from free text with a regex; 'a-b' ranges become their midpoint; every number must be PLAUSIBLE for the
    pair (inside the pair's H1 low/high of the 30 days before the post, +-3%), which also assigns numbers to pairs in multi-pair
    posts and drops dates / RR text.  A 'positions' list (agent 3) wins over the scalar fields.
  * k-th entry pairs with k-th stop / target; a single stop or target is broadcast.  Target strings with 'final' use the number after
    'final'; otherwise the first number (the position box shown) is used and the others kept in target_alt.
  * Geometry check: buy needs stop < entry < target (mirrored for sell).  A stop on the wrong side is dropped (flag bad_stop); a
    direction that contradicts entry/target geometry is replaced by the geometry (flag dir_from_geometry).
  * Kinds kept as trades: pre_trade_setup, live_entry, result_recap.  bias_markup / not_a_trade go to context_posts.
  * Dedupe: same pair + direction, entry within max(3 pips, 0.05% of price), post within 5 days of the cluster's last post.  Posts
    without an entry attach to a same pair/direction cluster within 3 days if one exists.  Canonical levels come from the cluster
    record with the most complete levels, then confidence H>M>L, then exact (non-'~') readings, then earliest; disagreements
    (stop or target differing by > 25% of the stop distance) are listed in 'conflicts'.
"""
import argparse, json, os, re
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SCR = "/tmp/claude-0/s/439278906345/scratchpad"
PRICES = os.path.join(SCR, "prices")
XAU = os.path.join(SCR, "kk/data/debug/XAUUSD_H1_ctrader.csv.gz")
FX = sorted(f[:6] for f in os.listdir(PRICES) if f.endswith("_H1.csv.gz"))
INSTR = FX + ["XAUUSD"]
KINDS = {"pre_trade_setup": "pre-trade", "live_entry": "live", "result_recap": "recap"}
CONF = {"H": 3, "M": 2, "L": 1}
_PX = {}


def load_px(pair):
    if pair not in _PX:
        f = XAU if pair == "XAUUSD" else os.path.join(PRICES, f"{pair}_H1.csv.gz")
        d = pd.read_csv(f)
        d = d.rename(columns={"t": "time"})
        d["time"] = pd.to_datetime(d["time"], utc=True)
        _PX[pair] = d.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    return _PX[pair]


def pip(pair):
    return 0.1 if pair == "XAUUSD" else 0.01 if "JPY" in pair else 0.0001


def plaus_range(pair, t):
    d = load_px(pair)
    w = d[(d.time >= t - pd.Timedelta(days=30)) & (d.time <= t + pd.Timedelta(days=2))]
    if len(w) == 0:
        return None
    return float(w.low.min()) * 0.97, float(w.high.max()) * 1.03


NUM = re.compile(r"(?<![A-Za-z\d.])(\d+(?:\.\d+)?)(?:\s*[-–]\s*(\d+(?:\.\d+)?))?(?![\d])")


def nums(x):
    """numbers from a scalar / list / free string; 'a-b' -> midpoint (only when both look like the same price scale)."""
    if x is None or isinstance(x, bool):
        return []
    if isinstance(x, (int, float)):
        return [float(x)]
    if isinstance(x, list):
        return [v for y in x for v in nums(y)]
    if isinstance(x, dict):
        return nums(x.get("price"))
    out = []
    for a, b in NUM.findall(str(x)):
        a = float(a)
        if b:
            b = float(b)
            out.append((a + b) / 2 if 0.9 < b / a < 1.1 else a)
        else:
            out.append(a)
    return out


def target_nums(x):
    if isinstance(x, str) and "final" in x.lower():
        tail = x.lower().split("final", 1)[1]
        n = nums(tail)
        if n:
            return n[:1] + [v for v in nums(x) if v != n[0]]
    return nums(x)


def pairs_of(r):
    s = str(r.get("pair", "")).upper().replace(" ", "").replace("USDCHF'READABLE", "")
    found = []
    for p in INSTR:
        for m in re.finditer(p, s):
            found.append((m.start(), p))
    if "GOLD" in s and "XAUUSD" not in [p for _, p in found]:
        found.append((s.index("GOLD"), "XAUUSD"))
    for pos in r.get("positions") or []:
        if isinstance(pos, dict) and pos.get("pair"):
            q = str(pos["pair"]).upper()
            if q in INSTR and q not in [p for _, p in found]:
                found.append((999, q))
    seen, out = set(), []
    for _, p in sorted(found):
        if p not in seen:
            seen.add(p); out.append(p)
    return out


def norm_tf(s):
    s = str(s or "")
    out = []
    for m in re.finditer(r"(?<![A-Za-z0-9])(?:(M|H)(\d+)|(\d+)\s*(m|h|H|D|W)|(D|W|H4))(?![A-Za-z0-9])", s):
        if m.group(1):
            u, n = m.group(1), int(m.group(2))
            out.append(f"{n}m" if u == "M" else f"{n}H")
        elif m.group(3):
            n, u = int(m.group(3)), m.group(4)
            out.append(f"{n}m" if u == "m" else f"{n}H" if u in "hH" else f"{n}{u}")
        else:
            out.append({"D": "1D", "W": "1W", "H4": "4H"}[m.group(5)])
    seen = []
    for x in out:
        if x not in seen:
            seen.append(x)
    return seen


TF_MIN = {"m": 1, "H": 60, "D": 1440, "W": 10080}


def tf_minutes(t):
    m = re.match(r"(\d+)(m|H|D|W)", t)
    return int(m.group(1)) * TF_MIN[m.group(2)] if m else None


MON = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def window_start(s, post_t):
    """earliest date named in the chart_time_window text (year from post time; dates after the post move back one year)."""
    if not s:
        return None
    s = str(s)
    ds = []
    for y, mo, d in re.findall(r"(20\d\d)-(\d\d)-(\d\d)", s):
        ds.append(datetime(int(y), int(mo), int(d), tzinfo=timezone.utc))
    low = s.lower()
    for mon, d1, d2 in re.findall(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\b", low):
        ds.append((MON[mon], int(d1)))
    for d1, d2, mon in re.findall(r"\b(\d{1,2})(?:\s*[-–/]\s*(\d{1,2}))?\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", low):
        ds.append((MON[mon], int(d1)))
    out = []
    for x in ds:
        if isinstance(x, tuple):
            try:
                dt = datetime(post_t.year, x[0], x[1], tzinfo=timezone.utc)
            except ValueError:
                continue
            if dt > post_t.to_pydatetime() + timedelta(days=2):
                dt = dt.replace(year=dt.year - 1)
            out.append(dt)
        else:
            out.append(x)
    out = [pd.Timestamp(x) for x in out if pd.Timestamp(x) <= post_t + pd.Timedelta(days=1) and pd.Timestamp(x) >= post_t - pd.Timedelta(days=60)]
    return min(out) if out else None


def is_approx(x):
    return isinstance(x, str) and ("~" in x or "approx" in x.lower())


def text(x):
    if x is None:
        return None
    if isinstance(x, list):
        return " | ".join(str(y) for y in x)
    return str(x)


def positions_of(r, agent):
    t = pd.Timestamp(r["post_time"])
    prs = pairs_of(r)
    rngs = {p: plaus_range(p, t) for p in prs}
    prs = [p for p in prs if rngs[p] is not None]
    if not prs:
        return [], ("no_fx_pair" if not pairs_of(r) else "no_price_data")

    def ok(p, v):
        lo, hi = rngs[p]
        return lo <= v <= hi

    out = []
    raw_dir = str(r.get("direction") or "").lower()
    dirn = "buy" if raw_dir.startswith("buy") else "sell" if raw_dir.startswith("sell") else None
    approx = any(is_approx(r.get(k)) for k in ("entry", "stop", "target"))
    tfs = norm_tf(r.get("chart_tf"))
    plist = [p for p in (r.get("positions") or []) if isinstance(p, dict)]
    if plist:
        for k, q in enumerate(plist):
            pr = str(q.get("pair") or "").upper()
            if pr not in prs:
                cand = [p for p in prs if any(ok(p, v) for v in nums(q.get("entry")))]
                pr = cand[0] if cand else None
            if pr is None:
                continue
            e = [v for v in nums(q.get("entry")) if ok(pr, v)]
            s = [v for v in nums(q.get("stop")) if ok(pr, v)]
            tg = [v for v in target_nums(q.get("target")) if ok(pr, v)]
            out.append(dict(pair=pr, entry=e[0] if e else None, stop=s[0] if s else None, target=tg[0] if tg else None,
                            target_alt=tg[1:], label=q.get("label"), pos_note=q.get("note"), tf=norm_tf(q.get("tf")) or tfs,
                            dir=dirn, approx=approx or is_approx(q.get("entry"))))
        return out, None
    E = {p: [v for v in nums(r.get("entry")) if ok(p, v)] for p in prs}
    S = {p: [v for v in nums(r.get("stop")) if ok(p, v)] for p in prs}
    T = {p: [v for v in target_nums(r.get("target")) if ok(p, v)] for p in prs}
    if len(prs) > 1:                      # a number plausible for two pairs (e.g. two JPY crosses) is ambiguous: keep it on the first only
        for D in (E, S, T):
            seen = set()
            for p in prs:
                D[p] = [v for v in D[p] if v not in seen]
                seen |= set(D[p])
    for p in prs:
        es = E[p] or [None]
        if len(prs) > 1 and not E[p]:
            continue
        isl = isinstance(r.get("target"), list) and len(r.get("target")) == len(es)
        for k, e in enumerate(es):
            st = S[p][k] if len(S[p]) == len(es) else (S[p][0] if len(S[p]) == 1 else None)
            if isl:
                tg = T[p][k] if k < len(T[p]) else None
                alt = []
            else:
                tg = T[p][0] if T[p] else None
                alt = T[p][1:]
            out.append(dict(pair=p, entry=e, stop=st, target=tg, target_alt=alt, label=None, pos_note=None, tf=tfs, dir=dirn,
                            approx=approx))
    return out, None


def geometry(q):
    e, s, t, d = q["entry"], q["stop"], q["target"], q["dir"]
    flags = []
    if e is not None and t is not None and t != e:
        g = "buy" if t > e else "sell"
        if d != g:
            flags.append("dir_from_geometry" if d else "dir_inferred")
            q["dir"] = g
    elif d is None and e is not None and s is not None and s != e:
        q["dir"] = "buy" if s < e else "sell"; flags.append("dir_inferred")
    if e is not None and s is not None and q["dir"]:
        if (q["dir"] == "buy" and not s < e) or (q["dir"] == "sell" and not s > e):
            q["stop"] = None; flags.append("bad_stop")
    if e is not None and t is not None and q["dir"]:
        if (q["dir"] == "buy" and not t > e) or (q["dir"] == "sell" and not t < e):
            q["target"] = None; flags.append("bad_target")
    return flags


def completeness(q):
    return sum(q[k] is not None for k in ("entry", "stop", "target"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tg", default=os.path.join(SCR, "tg"))
    ap.add_argument("--out", default=os.path.join(HERE, "kevin_trades.json"))
    a = ap.parse_args()
    recs = []
    for i in range(5):
        for line in open(os.path.join(a.tg, f"detail_{i}.jsonl")):
            r = json.loads(line); r["_agent"] = i; recs.append(r)
    recs.sort(key=lambda r: (r["post_time"], r["post_id"]))
    meta = {"records": len(recs), "by_kind": {}, "dropped": {}}
    rows, context = [], []
    for r in recs:
        meta["by_kind"][r["kind"]] = meta["by_kind"].get(r["kind"], 0) + 1
        t = pd.Timestamp(r["post_time"])
        if r["kind"] not in KINDS:
            context.append({"post_id": r["post_id"], "post_time": r["post_time"], "kind": r["kind"], "pair": r["pair"],
                            "direction": r.get("direction"), "chart_tf": r.get("chart_tf"), "htf_story": text(r.get("htf_story")),
                            "his_words": text(r.get("his_words")), "drawn_levels": r.get("drawn_levels")})
            continue
        ps, why = positions_of(r, r["_agent"])
        if why:
            meta["dropped"][why] = meta["dropped"].get(why, 0) + 1
            continue
        if not ps:
            meta["dropped"]["no_numbers"] = meta["dropped"].get("no_numbers", 0) + 1
            continue
        outc = text(r.get("outcome_stated")) or ""
        nt = bool(re.search(r"missed|hypothetical|not taken|didn.t take", (outc + " " + text(r.get("notes") or "")).lower()))
        for q in ps:
            fl = geometry(q)
            if q["dir"] is None:
                meta["dropped"]["no_direction"] = meta["dropped"].get("no_direction", 0) + 1
                continue
            rows.append(dict(q, flags=fl, post_id=r["post_id"], post_time=t, kind=KINDS[r["kind"]], confidence=r.get("confidence"),
                             htf_story=text(r.get("htf_story")), his_words=text(r.get("his_words")), drawn_levels=r.get("drawn_levels"),
                             outcome_stated=outc, notes=text(r.get("notes")), chart_tf_raw=text(r.get("chart_tf")),
                             win_start=window_start(r.get("chart_time_window"), t), chart_time_window=text(r.get("chart_time_window")),
                             not_taken=nt, agent=r["_agent"], photos=r.get("photos")))
    # ---- dedupe
    clusters = []
    for q in rows:
        tol = max(3 * pip(q["pair"]), 5e-4 * (q["entry"] or 1))
        best = None
        for c in clusters:
            if c["pair"] != q["pair"] or c["dir"] != q["dir"]:
                continue
            gap = q["post_time"] - c["last_t"]
            if q["entry"] is None or c["entry"] is None:
                if gap <= pd.Timedelta(days=3) and (q["entry"] is None):
                    best = c if best is None or c["last_t"] > best["last_t"] else best
                continue
            if gap <= pd.Timedelta(days=5) and abs(q["entry"] - c["entry"]) <= tol:
                if best is None or abs(q["entry"] - c["entry"]) < abs(q["entry"] - best["entry"]):
                    best = c
        if best is None:
            clusters.append({"pair": q["pair"], "dir": q["dir"], "entry": q["entry"], "last_t": q["post_time"], "rows": [q]})
        else:
            best["rows"].append(q); best["last_t"] = max(best["last_t"], q["post_time"])
            if best["entry"] is None and q["entry"] is not None:
                best["entry"] = q["entry"]
    trades = []
    for n, c in enumerate(clusters):
        rs = sorted(c["rows"], key=lambda q: q["post_time"])
        first = rs[0]
        canon = max(rs, key=lambda q: (completeness(q), CONF.get(q["confidence"], 0), not q["approx"], -q["post_time"].value))
        conflicts = []
        if canon["entry"] is not None and canon["stop"] is not None:
            risk = abs(canon["entry"] - canon["stop"])
            for q in rs:
                for k in ("stop", "target"):
                    if q is not canon and q[k] is not None and canon[k] is not None and abs(q[k] - canon[k]) > 0.25 * risk:
                        conflicts.append({"post_id": q["post_id"], "field": k, "value": q[k], "canon": canon[k]})
        e, s, tg = (None if v is None else round(v, 6) for v in (canon["entry"], canon["stop"], canon["target"]))
        p = pip(c["pair"])
        extra = ["suspect_tiny_stop"] if e is not None and s is not None and abs(e - s) / p < (10 if c["pair"] == "XAUUSD" else 2) else []
        tfs = []
        for q in rs:
            for x in q["tf"]:
                if x not in tfs:
                    tfs.append(x)
        ws = [q["win_start"] for q in rs if q["win_start"] is not None]
        trades.append({
            "trade_id": f"T{n + 1:03d}", "pair": c["pair"], "direction": c["dir"], "entry": e, "stop": s, "target": tg,
            "target_alt": [round(v, 6) for v in canon["target_alt"]], "stop_pips": None if e is None or s is None else round(abs(e - s) / p, 1),
            "target_pips": None if e is None or tg is None else round(abs(tg - e) / p, 1),
            "rr_planned": None if e is None or s is None or tg is None else round(abs(tg - e) / abs(e - s), 2),
            "chart_tfs": tfs, "chart_tf_first": first["chart_tf_raw"], "first_post_id": first["post_id"],
            "first_post_time": first["post_time"].isoformat(), "first_kind": first["kind"],
            "post_ids": [q["post_id"] for q in rs], "kinds": [q["kind"] for q in rs], "n_posts": len(rs),
            "canonical_post": canon["post_id"], "label": canon["label"], "htf_story": first["htf_story"] or canon["htf_story"],
            "htf_story_all": [q["htf_story"] for q in rs if q["htf_story"]], "his_words": [q["his_words"] for q in rs if q["his_words"]],
            "drawn_levels": canon["drawn_levels"], "outcome_stated": [q["outcome_stated"] for q in rs if q["outcome_stated"]],
            "not_taken": any(q["not_taken"] for q in rs), "confidence": canon["confidence"], "approx": canon["approx"],
            "flags": sorted({f for q in rs for f in q["flags"]} | set(extra)), "conflicts": conflicts,
            "chart_window_start": min(ws).isoformat() if ws else None, "chart_time_window": first["chart_time_window"],
            "notes": canon["notes"], "agents": sorted({q["agent"] for q in rs}), "photos": canon["photos"],
        })
    meta.update({"rows": len(rows), "trades": len(trades), "context_posts": len(context),
                 "trades_by_first_kind": {k: sum(t["first_kind"] == k for t in trades) for k in ("pre-trade", "live", "recap")},
                 "with_entry_stop_target": sum(t["rr_planned"] is not None for t in trades),
                 "with_conflicts": sum(bool(t["conflicts"]) for t in trades)})
    json.dump({"meta": meta, "trades": trades, "context_posts": context}, open(a.out, "w"), indent=1, default=str)
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
