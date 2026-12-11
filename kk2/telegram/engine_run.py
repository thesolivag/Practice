"""Causal engine runs for the Telegram comparison (FX pairs only; the engine's pip model has no XAU class).

python3 -m kk2.telegram.engine_run    -> pickles per (pair, config) in $KK2_CACHE/tg_<cfg>_<pair>_<key>.pkl
Reuses kk2.replay.run_replay.SnapEngine and additionally logs, at every H1 close with events, the non-terminal
storyline machines (B, dir, state) so that "story pending / confirmed / none" can be read as of any time t.
"""
import os, pickle, sys
from dataclasses import replace
from multiprocessing import Pool
import pandas as pd

from kk2.engine.bars import load_h1
from kk2.engine.params import PRE_ALIGN as DEFAULT   # pre-ENGINE_ALIGNMENT default (target_mode="nearest"), so the reports written with it reproduce
from kk2.replay import run_replay as RR

CFGS = {"default": DEFAULT, "ct": replace(DEFAULT, gate_mode="counter_trend"),
        # variants used only to measure coverage of Kevin's trades (step 4); all spec/05 or diagnostic switches that already exist
        "g2of3": replace(DEFAULT, gate_mode="2of3"),
        "gnone": replace(DEFAULT, gate_mode="none"),
        "ladders": replace(DEFAULT, gate_mode="counter_trend", use_2h=True, engulf_bias=True, retest_bos=True, enable_engulf_model=True),
        "h4o": replace(DEFAULT, gate_mode="counter_trend", allow_h4_origin=True, use_2h=True),
        "rr2cap": replace(DEFAULT, gate_mode="counter_trend", min_rr=2.0, ct_min_rr=2.0, stop_cap_fx_pips=40.0, stop_cap_jpy_pips=60.0,
                          ct_stop_cap_fx_pips=40.0, ct_stop_cap_jpy_pips=60.0)}
LIVE = ("REJECTED_PENDING_BO", "CHOCH_ONLY", "CONFIRMED")


class TgEngine(RR.SnapEngine):
    def _biases(self, dirs, t64):
        out = super()._biases(dirs, t64)
        if not hasattr(self, "live_log"):
            self.live_log = []
        self.live_log.append((pd.Timestamp(t64, tz="UTC"),
                              tuple((m.B, m.dir, m.state, m.id, float(m.K.price)) for m in self.story.live if m.state in LIVE)))
        return out


def path(cfg, pair):
    return os.path.join(RR.CACHE, f"tg_{cfg}_{pair}_{RR.params_key(CFGS[cfg])}.pkl")


def run(args):
    cfg, pair = args
    f = path(cfg, pair)
    if os.path.exists(f):
        return f
    h1 = load_h1(os.path.join(RR.PRICES, f"{pair}_H1.csv.gz"))
    e = TgEngine(pair, h1, CFGS[cfg])
    out = e.run()
    out["live_log"] = getattr(e, "live_log", [])
    out["levels_full"] = [(tf, float(lv.price), pd.Timestamp(lv.t_form, tz="UTC"), lv.kind, lv.role,
                           [(pd.Timestamp(te, tz="UTC"), st) for te, st in lv.events], lv.retired)
                          for tf, bk in e.books.items() for lv in bk.all]
    out["dirs_log"] = [(s[0], s[1]) for s in out["snaps"]]
    os.makedirs(RR.CACHE, exist_ok=True)
    pickle.dump(out, open(f, "wb"))
    return f


def load(cfg, pair):
    f = path(cfg, pair)
    return pickle.load(open(f, "rb")) if os.path.exists(f) else None


if __name__ == "__main__":
    pairs = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] != "all" else sorted(f[:6] for f in os.listdir(RR.PRICES) if f.endswith("_H1.csv.gz"))
    cfgs = sys.argv[2].split(",") if len(sys.argv) > 2 else list(CFGS)
    jobs = [(c, p) for c in cfgs for p in pairs]
    with Pool(4) as pool:
        for f in pool.imap_unordered(run, jobs):
            print(f, flush=True)
