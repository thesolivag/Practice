"""TRAIN-only parameter sweep helper.  Usage: python3 -m kk2.replay.sweep_train name='{"param": value}' ...
Runs run_replay --only train for each config (hold-out records are never scored) and appends a one-line summary to
kk2/replay/out/sweep_train.jsonl."""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
for arg in sys.argv[1:]:
    name, params = arg.split("=", 1)
    subprocess.run([sys.executable, "-m", "kk2.replay.run_replay", "--only", "train", "--tag", f"sweep_{name}", "--params", params],
                   cwd=os.path.dirname(os.path.dirname(HERE)), stdout=subprocess.DEVNULL, check=True)
    d = json.load(open(os.path.join(HERE, "out", f"replay_sweep_{name}.json")))
    s, fp = d["summary"]["TRAIN"], d["fp"]["TRAIN"]
    row = {"name": name, "params": params, "trade_dir": s["trade_dir"], "trade_full": s["trade_full"], "no_trade_pass": s["no_trade_pass_any"],
           "bias_story": s["bias_story"], "bias_tf": s["bias_tf"], "fp_orders_pw": fp["fp_orders_per_pair_week"], "fp_filled_pw": fp["fp_filled_per_pair_week"],
           "orders_in_windows": fp["orders"]}
    open(os.path.join(HERE, "out", "sweep_train.jsonl"), "a").write(json.dumps(row) + "\n")
    print(json.dumps(row), flush=True)
