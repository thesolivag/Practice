"""TRAIN-only experiment driver: python3 -m kk2.replay.exp TAG '{"param": value}'  -> runs run_replay --only train and prints a digest.
Refuses to read any file that contains HOLD-OUT records."""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))

def run(tag, params):
    subprocess.run([sys.executable, "-m", "kk2.replay.run_replay", "--tag", tag, "--params", json.dumps(params), "--only", "train"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=os.path.dirname(os.path.dirname(HERE)))
    res = json.load(open(os.path.join(HERE, "out", f"replay_{tag}.json")))
    rows = res if isinstance(res, list) else res.get("results", res)
    if isinstance(rows, dict):
        rows = list(rows.values())
    assert all(r.get("split") == "TRAIN" for r in rows), "hold-out rows present"
    tr = [r for r in rows if r["call_type"] == "trade" and r.get("scored")]
    dirm = [r["id"] for r in tr if r.get("dir_match_dir")]
    full = [r["id"] for r in tr if r.get("match_full")]
    nt = [r for r in rows if r["call_type"] == "no_trade" and r.get("scored")]
    bias = [r for r in rows if r["call_type"] == "bias" and r.get("scored")]
    out = dict(trade_n=len(tr), dir_match=len(dirm), dir_ids=dirm, full_n=sum(1 for r in tr if r.get("entry_scored")), full=len(full), full_ids=full,
               no_trade=f"{sum(1 for r in nt if r.get('pass_any'))}/{len(nt)}",
               bias=f"{sum(1 for r in bias if r.get('match_story'))}/{len(bias)}")
    summ = open(os.path.join(HERE, "out", f"summary_{tag}.md")).read()
    for line in summ.splitlines():
        if line.startswith("- TRAIN:") and "pair-weeks" in line:
            out["fp"] = line
    return out, rows

if __name__ == "__main__":
    o, _ = run(sys.argv[1], json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})
    print(json.dumps(o))
