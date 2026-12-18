"""Debug trace of the kk2 engine (NO behaviour change): records storyline-machine transitions, per-TF MRB
direction changes, per-attempt entry outcomes (with reject reason) and structure breaks, so the first blocking gate
for a Kevin trade can be read off.  Only used for diagnosis (kk2/replay/DIAGNOSIS.md).

Usage:  python3 -m kk2.replay.diagnose_trace PAIR [PAIR...]   -> pickles in $KK2_DIAG (default scratchpad/diag)
`TraceEngine.run()` is a line-for-line copy of `Engine.run()` plus append-only logging; `verify_same()` checks that orders
and trades equal the plain Engine's.
"""
import os, pickle, sys
from dataclasses import replace
from multiprocessing import Pool
import pandas as pd

from kk2.engine.bars import load_h1, TF_ORDER
from kk2.engine.engine import Engine
from kk2.engine.params import PRE_ALIGN as DEFAULT   # pre-ENGINE_ALIGNMENT default (target_mode="nearest"), so the reports written with it reproduce
from kk2.engine.story import LADDER, CONFIRMED

PRICES = os.environ.get("KK2_PRICES", "/tmp/claude-0/s/439278906345/scratchpad/prices")
DIAG = os.environ.get("KK2_DIAG", "/tmp/claude-0/s/439278906345/scratchpad/diag")
T = lambda x: pd.Timestamp(x, tz="UTC")


class TraceEngine(Engine):
    def run(self):
        b1 = self.mtf["1H"]
        self.dirlog, self.mlog, self.attempts, self.gatelog = [], [], [], []
        last_dirs, mstate, cur = None, {}, {"t": None, "rej": []}
        orig_rej = self.entry._rej

        def _rej(why):
            f = sys._getframe(1).f_locals
            keys = ("entry", "far", "stop", "risk", "tgt", "rr", "near", "body_lo", "body_hi", "zone_h", "brk", "pv")
            snap = {}
            for k in keys:
                if k in f:
                    v = f[k]
                    snap[k] = (float(v) if isinstance(v, (int, float)) else
                               (v.price, str(T(self.mtf[f["tf_e"]].end[v.idx])) if k == "pv" else None) if k == "pv" else
                               (v.level, v.kind) if k == "brk" else None)
            cur["rej"].append(why); cur.setdefault("info", []).append((why, snap)); orig_rej(why)
        self.entry._rej = _rej
        self.cause = {}
        orig_step = self.story._step_L
        orig_bclose = self.story.on_B_close

        def _step(m, j, retro=False):
            old = m.state
            orig_step(m, j, retro)
            if m.state != old:
                self.cause[(m.id, m.state)] = ("target_tagged_before_BO" if m.state == "IDLE" else
                                               "CHoCH_same_candle" if m.state == "CHOCH_ONLY" else
                                               "confirm" if m.state == "CONFIRMED" else "target_tagged_DONE" if m.state == "DONE" else
                                               "monthly_inval" if m.state == "INVALIDATED" else m.state)
        self.story._step_L = _step

        def _bclose(B, ib):
            before = {m.id: m.state for m in self.story.machines}
            orig_bclose(B, ib)
            for m in self.story.machines:
                if before.get(m.id) is not None and before[m.id] != m.state:
                    self.cause[(m.id, m.state)] = ("B_close_beyond_K" if m.state == "IDLE" else "B_close_beyond_K_inval" if m.state == "INVALIDATED" else m.state)
            for m in self.story.machines:
                if m.id not in before and m.state in ("DONE",):
                    self.cause[(m.id, m.state)] = "superseded"
        self.story.on_B_close = _bclose
        orig_on = self.entry.on_tf_close

        def _on(tf, i, bias):
            cur["rej"] = []; cur["info"] = []
            o = orig_on(tf, i, bias)
            m = bias["machine"]
            why = ("ORDER" if o is not None else ",".join(cur["rej"]) or
                   ("tf_not_allowed" if tf not in self.p.entry_tfs_for(m.B) else
                    "E0_before_confirm" if self.mtf[tf].end[i] < m.confirm_end else "no_break"))
            self.attempts.append((T(self.mtf[tf].end[i]), tf, m.id, m.B, bias["dir"], why, list(cur["info"])))
            return o
        self.entry.on_tf_close = _on
        for n in range(b1.n):
            t64 = b1.end[n]
            self._manage(n)
            events = []
            for tf in self.ptr:
                bars = self.mtf[tf]
                while self.ptr[tf] < bars.n and bars.end[self.ptr[tf]] <= t64:
                    events.append((bars.end[self.ptr[tf]], TF_ORDER[tf], tf, self.ptr[tf]))
                    self.ptr[tf] += 1
            events.sort()
            entry_ev = []
            for _, _, tf, i in events:
                bars = self.mtf[tf]
                if tf in self.story.build:
                    self.story.on_B_close(tf, i)
                for B in self.story.build:
                    if LADDER[B] == tf:
                        self.story.on_L_close(B, i)
                if tf in self.books:
                    self.books[tf].on_bar(bars.o[i], bars.h[i], bars.l[i], bars.c[i], bars.end[i])
                    self.mrb[tf].update(bars.o[i], bars.h[i], bars.l[i], bars.c[i], bars.end[i])
                self.structs[tf].update(bars.o[i], bars.h[i], bars.l[i], bars.c[i], bars.end[i])
                if tf in ("4H", "1H"):
                    entry_ev.append((tf, i))
            if events:
                t = T(t64)
                d = self.dirs()
                if d != last_dirs:
                    self.dirlog.append((t, dict(d))); last_dirs = dict(d)
                for m in self.story.machines:
                    if mstate.get(m.id) != m.state:
                        mstate[m.id] = m.state
                        self.mlog.append((t, m.id, m.state))
            if entry_ev:
                bias = self.story.bias(self.dirs())
                if bias is not None:
                    for tf, i in entry_ev:
                        o = self.entry.on_tf_close(tf, i, bias)
                        if o is not None:
                            self._place(o, n)
        return self._result()


def _params():
    import json
    return replace(DEFAULT, **json.loads(os.environ.get("KK2_PARAMS", "{}")))


def run_pair(pair, params=None):
    params = params or _params()
    h1 = load_h1(os.path.join(PRICES, f"{pair}_H1.csv.gz"))
    e = TraceEngine(pair, h1, params)
    res = e.run()
    mach = {}
    for m in e.story.machines:
        mach[m.id] = dict(id=m.id, B=m.B, L=m.L, dir=m.dir, K=m.K.price, Ktype=getattr(m.K, "kind", None),
                          Ktf=getattr(m.K, "tf", None), rej_end=T(m.rej_end), rej_range=m.rej_range,
                          tap=T(e.mtf[m.L].end[min(m.tap_idx, e.mtf[m.L].n - 1)]), R=m.R.price if m.R else None,
                          R_t=T(e.mtf[m.L].end[m.R.idx]) if m.R else None, R2=m.R2.price if m.R2 else None,
                          same_candle=m.same_candle, state=m.state, grade=m.grade, periods_after=m.periods_after,
                          confirm_end=T(m.confirm_end) if m.confirm_end is not None else None,
                          flags=dict(m.flags), targets=list(m.targets), inval=m.inval_price, target_ref=m.target_ref,
                          cause={st: c for (mid, st), c in e.cause.items() if mid == m.id})
    breaks = {tf: [(T(b.t_end), b.dir, b.level, b.kind) for b in e.structs[tf].breaks] for tf in e.structs}
    pivots = {tf: [(T(p.t_end), p.kind, p.price, p.wick) for p in e.structs[tf].raw] for tf in ("4H", "1H", "D")}
    out = dict(pair=pair, sig=res.signals, trades=res.trades, rejects=res.rejects, dirlog=e.dirlog, mlog=e.mlog,
               attempts=e.attempts, machines=mach, breaks=breaks, pivots=pivots)
    pickle.dump(out, open(os.path.join(DIAG, f"{pair}.pkl"), "wb"))
    return pair


def verify_same(pair):
    h1 = load_h1(os.path.join(PRICES, f"{pair}_H1.csv.gz"))
    a = Engine(pair, h1, _params()).run()
    b = TraceEngine(pair, h1, _params()).run()
    return a.signals.equals(b.signals) and a.trades.equals(b.trades) and a.rejects == b.rejects


if __name__ == "__main__":
    os.makedirs(DIAG, exist_ok=True)
    if sys.argv[1] == "--verify":
        print(sys.argv[2], verify_same(sys.argv[2])); sys.exit()
    with Pool(4) as p:
        for x in p.imap_unordered(run_pair, sys.argv[1:]):
            print("done", x, flush=True)
