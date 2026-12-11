"""Build REPORT tables from out/replay_<tag>.json: by call_type x confidence, and the per-record mismatch list with a
rule-based (heuristic) cause category.  Usage: python3 -m kk2.replay.make_tables default"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
tag = sys.argv[1] if len(sys.argv) > 1 else "default"
D = json.load(open(os.path.join(HERE, "out", f"replay_{tag}.json")))
GT = {r["id"]: r for r in json.load(open(os.path.join(HERE, "ground_truth.json")))}
R = D["results"]
SUBTF = {"30m", "15m", "2H", "3H", "1h", "H4"}


def ok(r):
    ct = r["call_type"]
    if not r.get("scored"):
        return None
    if ct == "trade":
        return r["match_full"] if r.get("entry_scored") else r["dir_match_dir"]
    if ct == "no_trade":
        return r["pass_any"]
    if ct == "bias":
        return r["match_story"]
    if ct == "level":
        return all(x["hit_any_tf"] for x in r["prices"])
    return None


def cause(r):
    g = GT[r["id"]]
    ct = r["call_type"]
    if not r.get("scored"):
        return "not scored", r.get("why", "")
    if ct == "trade":
        if g["verification_status"] == "mismatch":
            gt = "ground-truth error/ambiguity (date or price flagged `mismatch` in verification)"
        else:
            gt = None
        tf = g["entry_tf"]
        sub = tf in SUBTF
        rj = r.get("rejects_in_window") or {}
        if r.get("dir_match_dir") and r.get("entry_scored") and not r.get("match_full"):
            c = ("spec ambiguity (zone geometry / break timing: same-direction order exists but entry %.1f pips from Kevin's)"
                 % r.get("closest_entry_dist_pips", float("nan")))
        elif (r.get("bias_frac_dir") or 0) == 0:
            if r.get("bias_frac_any"):
                c = "engine bias opposite to Kevin's during window (spec ambiguity: alignment gate / storyline pick, or Kevin discretion)"
            else:
                c = "no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story)"
        elif rj:
            top = max(rj, key=rj.get)
            c = "bias ok but entry rejected (%s x%d): spec ambiguity (zone geometry/target/RR rule)" % (top, rj[top])
        else:
            c = "bias ok but no qualifying 4H/1H break+zone (spec ambiguity: entry trigger vs Kevin lower-TF/discretionary entry)"
        extra = []
        if sub:
            extra.append("data limit: Kevin's entry TF %s not derivable from H1" % tf)
        if gt:
            extra.append(gt)
        if g["signal_tf"] in ("1H", "15m", "30m"):
            extra.append("data limit: signal TF %s" % g["signal_tf"])
        return c, "; ".join(extra)
    if ct == "no_trade":
        return "engine signalled where Kevin had no trade (Kevin discretion / spec ambiguity)", str(r.get("orders"))
    if ct == "bias":
        if r.get("story_none"):
            c = "engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); "
        else:
            c = "engine storyline direction opposite (spec ambiguity or Kevin discretion); "
        c += "signal-TF MRB dir %s" % ("matches" if r.get("match_tf") else ("n/a" if not r.get("tf_scored") else "also differs"))
        extra = ""
        if g["signal_tf"] in ("3D", "6M"):
            extra = "data limit: engine has no %s alignment (3D off by default)" % g["signal_tf"]
        if g["date_window"]["start_utc"] < "2022-12-04":
            extra += " data limit: window starts before H1 data (2022-12)"
        return c, extra
    if ct == "level":
        miss = [x["price"] for x in r["prices"] if not x["hit_any_tf"]]
        return "level price not matched: %s" % miss, ""
    return "", ""


rows = []
for sp in ("TRAIN", "HOLD-OUT"):
    for r in sorted((x for x in R.values() if x["split"] == sp), key=lambda x: (x["call_type"], x["id"])):
        rows.append((sp, r, ok(r)))

L = ["## Results by call_type x confidence (default params; strict criterion per type)", "",
     "| split | call_type | conf | scored | matched |", "|---|---|---|---|---|"]
for sp in ("TRAIN", "HOLD-OUT", "ALL"):
    for ct in ("trade", "bias", "no_trade", "level"):
        for c in ("H", "M", "L", "all"):
            sel = [o for s, r, o in rows if (sp == "ALL" or s == sp) and r["call_type"] == ct and (c == "all" or r["conf"] == c) and o is not None]
            if sel:
                L.append(f"| {sp} | {ct} | {c} | {len(sel)} | {sum(sel)} |")
L += ["", "Strict criteria: trade = same-direction order within +-1 day of window AND entry within 0.1% (direction-only if Kevin gave no entry); no_trade = no order in window; bias = engine storyline (highest-TF aligned CONFIRMED machine) direction at window end equals stated; level = every stated price has an engine level within 0.01%.", ""]
L += ["## Every non-match (default params)", "",
      "Cause categories are rule-based heuristics (see make_tables.py); they describe where the engine pipeline stopped, not a proof of root cause.", "",
      "| split | id | pair | type | conf | stated | engine observation | primary cause | additional |", "|---|---|---|---|---|---|---|---|---|"]
for sp, r, o in rows:
    if o is True:
        continue
    g = GT[r["id"]]
    c, extra = cause(r)
    if o is None:
        obs = r.get("why", "not scored")
    elif r["call_type"] == "trade":
        obs = "same-dir orders %s, opposite %s, bias frac(dir)=%s" % (r.get("n_same_dir_orders"), r.get("n_opp_dir_orders"), None if r.get("bias_frac_dir") is None else round(r["bias_frac_dir"], 2))
    elif r["call_type"] == "bias":
        obs = "story=%s dirs=%s" % (r.get("story_dir"), r.get("engine_dirs"))
    else:
        obs = ""
    st = f"{g['direction']} {g['signal_tf']}/{g['entry_tf']}" + (f" @{g['entry']}" if g.get('entry') else "")
    L.append(f"| {sp} | {r['id']} | {r['pair']} | {r['call_type']} | {r['conf']} | {st} | {obs} | {c} | {extra} |")
L += ["", "## Matches", ""]
for sp, r, o in rows:
    if o is True:
        L.append(f"- {sp} {r['id']} ({r['call_type']}, conf {r['conf']})" + (f": engine {r.get('engine')}" if r.get("engine") else ""))
open(os.path.join(HERE, "out", f"tables_{tag}.md"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
