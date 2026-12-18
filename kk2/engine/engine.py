"""Bar-by-bar driver: no lookahead, deterministic.  Emits signals (orders) and trades with grade flags.

Base data: H1 (the old files) or M15 (ENGINE_M15).  From M15 the engine builds H1 by UTC hour buckets and every higher TF from that H1 with
the unchanged resampler (17:00 New York roll), so all analysis TFs are identical to the H1-file engine; 15m/30m are built only for ltf_refine.
Execution bar (params.exec_tf): 'auto' = the finest base bar (M15 when fed M15), '1H' = the old H1 execution.
Per execution-bar close at t: (1) manage pending orders / open positions with that bar; (2) reveal every analysis-TF bar whose
nominal end <= t (higher TF first at equal time) and push it through story -> levels -> structure; (3) on closed
entry-TF bars with an aligned CONFIRMED storyline create orders (placed for the NEXT bars).
Same-bar stop/target ambiguity: stop first (conservative, params.same_bar_priority); every such exit is flagged `ambiguous`.
"""
import numpy as np
import pandas as pd

from .bars import build_mtf, build_mtf_m15, drop_off_session, base_minutes, resample_ltf, TFBars, LTFS, TF_ORDER
from .params import DEFAULT
from .structure import LineStructure
from .levels import LevelBook
from .story import StoryEngine, LADDER, CONFIRMED
from .entry import EntryEngine, pip_size
from .ladders import ct_bias, EngulfBias, RetestBOS


class Result:
    def __init__(self, signals, trades, rejects, machines):
        self.signals, self.trades, self.rejects, self.machines = signals, trades, rejects, machines


class Engine:
    def __init__(self, pair, h1, params=DEFAULT, trace=False):
        """h1: a bar frame (time, open, high, low, close) of H1 bars (old files) or M15 bars (ENGINE_M15); the bar size is detected.
        trace=True (FORENSICS debug tracing, no behaviour change): story / entry events and alignment-gate failures are collected in self.trace_*."""
        self.pair, self.p = pair, params
        bars = h1.reset_index(drop=True)
        self.base = "15m" if base_minutes(bars) == 15 else "1H"
        if self.base == "15m":
            bars = drop_off_session(bars)
        if params.ltf_refine and self.base != "15m":
            raise ValueError("ltf_refine needs M15 base data")
        tfs = ["1H", "4H", "D", "W", "M"] + (["3D"] if params.use_3d else []) + (["2H"] if params.use_2h else []) \
            + (list(LTFS) if params.ltf_refine else [])
        self.mtf = build_mtf_m15(bars, tfs) if self.base == "15m" else build_mtf(bars, tfs)
        self.xtf = self.base if params.exec_tf == "auto" else params.exec_tf
        if self.xtf == "1H":
            self.xb = self.mtf["1H"]
        elif self.xtf == "15m" and self.base == "15m":
            self.xb = self.mtf["15m"] if "15m" in self.mtf else TFBars("15m", resample_ltf(bars, "15m"))
        else:
            raise ValueError(f"exec_tf {params.exec_tf} with {self.base} base data")
        self.structs = {tf: LineStructure(tf, params.swing_n, params.break_eps) for tf in tfs}
        self.mrb = {tf: LineStructure(tf, params.mrb_swing_n, params.break_eps, params.dir_protected) for tf in tfs if tf not in ("1H", "2H") + LTFS}
        self.books = {tf: LevelBook(tf, params) for tf in tfs if tf not in ("1H", "2H") + LTFS}
        self.story = StoryEngine(params, self.mtf, self.books, self.structs)
        self.entry = EntryEngine(pair, params, self.mtf, self.structs, self.books)
        self.ptr = {tf: 0 for tf in tfs}
        self.orders, self.pend, self.pos, self.trades = [], [], [], []
        self.day = {}            # (ladder, D index) -> dict(setups=set(), win=False, loss_r=0.0): daily limits are per ladder so WT stats never depend on CT/EB/RB
        self.story_entries = {}
        self.ladder_machines = {}    # synthetic EB / RB machines (spec/05 C, D)
        self.eb = EngulfBias(self) if params.engulf_bias else None
        self.rb = RetestBOS(self) if params.retest_bos else None
        self.trace = trace
        self.trace_gate = [] if trace else None
        if trace:
            self.story.trace, self.entry.trace = [], []
        self.refiner = None
        if params.ltf_refine:
            from .refine import LTFRefiner
            self.refiner = LTFRefiner(self)

    # ------------------------------------------------------------------
    def dirs(self):
        return {tf: s.direction for tf, s in self.mrb.items()}

    def _day(self, t64, ladder="WT"):
        d = int(np.searchsorted(self.mtf["D"].end, t64, side="left"))
        return d, self.day.setdefault((ladder, d), {"setups": set(), "win": False, "loss_r": 0.0})

    def _allowed(self, o, t64):
        d, st = self._day(t64, o.ladder)
        if self.story_entries.get((o.ladder, o.story_id), 0) >= self.p.max_entries_per_setup:
            return False
        if o.story_id not in st["setups"] and len(st["setups"]) >= self.p.max_setups_per_day:
            return False
        if self.p.stop_after_daily_win and st["win"]:
            return False
        if st["loss_r"] <= -self.p.daily_loss_cap_r:
            return False
        return True

    def _open(self, o, price, t64, t_label):
        d, st = self._day(t64, o.ladder)
        st["setups"].add(o.story_id)
        self.story_entries[(o.ladder, o.story_id)] = self.story_entries.get((o.ladder, o.story_id), 0) + 1
        o.state = "FILLED"
        self.pos.append({"o": o, "entry": price, "t_entry": t_label})
        for q in self.pend:                                    # one idea, one fill: cancel siblings of the story
            if q is not o and q.story_id == o.story_id and q.ladder == o.ladder and q.state == "PENDING":
                q.state = "CANCELLED_SIBLING"
        self.pend = [q for q in self.pend if q.state == "PENDING"]

    def _manage(self, n):
        b = self.xb
        o_, h, l = b.o[n], b.h[n], b.l[n]
        t64, tl = b.end[n], b.start[n]
        # open positions first (those opened on earlier bars)
        still = []
        for ps in self.pos:
            if ps.get("fresh"):
                ps["fresh"] = False
            if self._exit_check(ps, o_, h, l, t64, tl, b.c[n]):
                continue
            still.append(ps)
        self.pos = still
        # pending orders
        for o in list(self.pend):
            m = self._machine(o.story_id)
            if m is None or m.state != CONFIRMED:
                o.state = "CANCELLED_STORY"; continue
            long = o.dir > 0
            tag_hi, tag_lo = (b.c[n], b.c[n]) if self.p.target_first_on_close else (h, l)     # wick vs close tag of T1
            thr = self.p.fill_through_pips * pip_size(self.pair)       # 0 = a touch fills the limit (default); >0 = price must trade this far THROUGH the limit
            filled = (long and l <= o.entry - thr) or (not long and h >= o.entry + thr)
            if self.p.cancel_target_first and ((long and tag_hi >= o.target) or (not long and tag_lo <= o.target)):
                if not filled:
                    o.state = "CANCELLED_TARGET_FIRST"; continue
            if filled:
                if self.p.cancel_gap_beyond_stop and ((long and o_ <= o.stop) or (not long and o_ >= o.stop)):
                    o.state = "CANCELLED_GAP_BEYOND_STOP"; continue    # the bar opens already beyond the stop: no valid fill (legacy: opened at the open and booked a 'stop' at +1R)
                if not self._allowed(o, t64):
                    o.state = "CANCELLED_LIMITS"; continue
                px = min(o.entry, o_) if long else max(o.entry, o_)
                self._open(o, px, t64, tl)
                ps = self.pos[-1]
                if self._exit_check(ps, o_, h, l, t64, tl, b.c[n], same_bar=True):
                    self.pos.pop()
        self.pend = [q for q in self.pend if q.state == "PENDING"]

    def _exit_check(self, ps, o_, h, l, t64, tl, close, same_bar=False):
        if self.p.partial_r > 0 or self.p.be_r > 0:
            return self._exit_check_managed(ps, o_, h, l, t64, tl, same_bar)
        o = ps["o"]
        long = o.dir > 0
        hit_stop = (l <= o.stop) if long else (h >= o.stop)
        hit_tp = (h >= o.target) if long else (l <= o.target)
        px = reason = None
        if hit_stop and (not hit_tp or self.p.same_bar_priority == "stop"):    # (was `hit_tp is False`: always False for numpy bools, so same_bar_priority="target" never booked a stop)
            gap = (o_ <= o.stop) if long else (o_ >= o.stop)
            px = (o_ if (gap and not same_bar) else o.stop); reason = "stop"
        elif hit_tp:
            px = o.target; reason = "target"
        if px is None:
            return False
        risk = abs(ps["entry"] - o.stop)
        r = ((px - ps["entry"]) if long else (ps["entry"] - px)) / risk
        ps["ambiguous"] = bool(hit_stop and hit_tp)             # stop and target both inside the exit bar (resolved stop-first)
        d, st = self._day(t64, o.ladder)
        if r > 0:
            st["win"] = True
        else:
            st["loss_r"] += r
        self.trades.append(self._trade_row(ps, px, tl, reason, r))
        return True

    def _exit_check_managed(self, ps, o_, h, l, t64, tl, same_bar):
        """ENGINE_ALIGNMENT (e): partial at +partial_r R and/or stop to break-even after +be_r R, rest to the order's target.
        Conservative bar rules (H1 cannot order events inside a bar): the current stop is checked first; partial / BE triggers are ignored on the
        fill bar (its favourable extreme may have printed before the fill); a BE move takes effect from the next bar; the target is booked as in
        the single-target path (also on the fill bar).  r = banked part + remaining fraction x exit R (in R of the original risk)."""
        o = ps["o"]
        long = o.dir > 0
        e = ps["entry"]
        risk = abs(e - o.stop)
        if "cur_stop" not in ps:
            ps.update(cur_stop=o.stop, got=0.0, rem=1.0, part_done=False, be_on=False)
        if ps.pop("be_next", False):
            ps["be_on"] = True
            ps["cur_stop"] = e
        st = ps["cur_stop"]
        hit_stop = (l <= st) if long else (h >= st)
        hit_tp = (h >= o.target) if long else (l <= o.target)
        R = (lambda x: ((x - e) if long else (e - x)) / risk)
        px = reason = None
        if hit_stop and (not hit_tp or self.p.same_bar_priority == "stop"):
            gap = (o_ <= st) if long else (o_ >= st)
            px = (o_ if (gap and not same_bar) else st); reason = "stop" if not ps["be_on"] else "breakeven"
        else:
            fav = R(h if long else l)
            if not same_bar and self.p.partial_r > 0 and not ps["part_done"] and fav >= self.p.partial_r:
                ps["got"] += self.p.partial_frac * self.p.partial_r
                ps["rem"] -= self.p.partial_frac
                ps["part_done"] = True
            if hit_tp:
                px = o.target; reason = "target"
            elif not same_bar and self.p.be_r > 0 and not ps["be_on"] and fav >= self.p.be_r:
                ps["be_next"] = True
        if px is None:
            return False
        r = ps["got"] + ps["rem"] * R(px)
        ps["ambiguous"] = bool(hit_stop and hit_tp)
        ps["stop_frac"] = ps["rem"] if reason in ("stop", "breakeven") else 0.0
        d, stt = self._day(t64, o.ladder)
        if r > 0:
            stt["win"] = True
        else:
            stt["loss_r"] += r
        row = self._trade_row(ps, px, tl, reason, r)
        row.update(partial=ps["part_done"], stop_frac=ps["stop_frac"])
        self.trades.append(row)
        return True

    def _trade_row(self, ps, px, tl, reason, r):
        o = ps["o"]
        return {"pair": self.pair, "order": o.id, "story": o.story_id, "tf_e": o.tf_e, "model": o.model,
                "dir": o.dir, "signal_time": pd.Timestamp(o.created_end, tz="UTC"),
                "entry_time": pd.Timestamp(ps["t_entry"], tz="UTC"), "entry": ps["entry"], "stop": o.stop,
                "target": o.target, "exit_time": pd.Timestamp(tl, tz="UTC"), "exit": px, "reason": reason, "r": r,
                "planned_rr": o.rr, "grade": o.grade, "score": o.score, "ladder": o.ladder, "ambiguous": ps.get("ambiguous", False), **{f"f_{k}": v for k, v in o.flags.items()}}

    def _machine(self, sid):
        if sid in self.ladder_machines:
            return self.ladder_machines[sid]
        for m in self.story.machines:
            if m.id == sid:
                return m
        return None

    # ------------------------------------------------------------------ ladders (spec/05)
    def _ladder_hooks(self, events, n):
        """per H1 close, after all higher-TF events of this close were applied."""
        if self.p.d_confirm_h1:                                       # ENGINE_ALIGNMENT (b): H1 breakout of a D storyline
            for _, _, tf, i in events:
                if tf == "1H":
                    self.story.on_h1_close(i)
        if self.eb is not None:
            for _, _, tf, i in events:
                if tf == "4H":
                    self.eb.on_4h_close(i)
        if self.rb is not None:
            for _, _, tf, i in events:
                if tf == "D":
                    self.rb.on_d_close(i)
            if self.xtf == "1H":
                self.rb.on_h1_close(n, self.dirs())
            else:                                                     # M15 execution: once per revealed H1 close, with the H1 index
                for _, _, tf, i in events:
                    if tf == "1H":
                        self.rb.on_h1_close(i, self.dirs())

    def _biases(self, dirs, t64):
        """with-trend bias first (unchanged), then the separate ladders.  Each carries `ladder`."""
        out = []
        b = self.story.bias(dirs)
        if b is not None:
            b["ladder"] = "WT"
            b["ct_flag"] = False
            out.append(b)
        if self.p.gate_mode == "counter_trend":
            c = ct_bias(self.story, dirs, t64, self.p)
            if c is not None:
                out.append(c)
        if self.eb is not None:
            out += self.eb.biases(dirs)
        if self.rb is not None:
            out += self.rb.biases(dirs, t64)
        return out

    def _entry_stage(self, entry_ev, dirs, n, t64):
        if self.trace:                                                 # FORENSICS: CONFIRMED storylines that the alignment gate blocks at this close
            for m in self.story.live:
                if m.state == CONFIRMED and not self.story._gate_ok(dirs, m.dir):
                    self.trace_gate.append(dict(t=t64, id=m.id, B=m.B, dir=m.dir, dirs=dict(dirs), tfs=[tf for tf, _ in entry_ev]))
        for bias in self._biases(dirs, t64):
            for tf, i in entry_ev:
                o = self.entry.on_tf_close(tf, i, bias)
                if o is not None:
                    self._place(o, n)

    # ------------------------------------------------------------------
    def run(self):
        xb = self.xb
        m15 = self.xtf != "1H"
        for n in range(xb.n):
            if m15:
                self._reveal(xb.start[n], n)        # catch-up after a data gap (bars that ended before this bar opened); normally empty
            self._manage(n)
            self._reveal(xb.end[n], n)
        return self._result()

    def _reveal(self, t64, n):
        events = []
        for tf in self.ptr:
            bars = self.mtf[tf]
            while self.ptr[tf] < bars.n and bars.end[self.ptr[tf]] <= t64:
                events.append((bars.end[self.ptr[tf]], TF_ORDER[tf], tf, self.ptr[tf]))
                self.ptr[tf] += 1
        if not events:
            return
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
            if tf in ("4H", "2H", "1H"):
                entry_ev.append((tf, i))
            if self.refiner is not None and tf in LTFS:
                self.refiner.on_ltf_close(tf, i, n)
        self._ladder_hooks(events, n)
        if entry_ev:
            self._entry_stage(entry_ev, self.dirs(), n, t64)

    def _place(self, o, n):
        b = self.xb
        if self.refiner is not None and self.refiner.intercept(o):     # ltf_refine: a 4H/2H CM zone arms a 30m/15m refinement instead of an order
            return
        self.orders.append(o)
        if o.immediate:
            if self._allowed(o, b.end[n]):
                self._open(o, o.entry, b.end[n], b.end[n])
            else:
                o.state = "CANCELLED_LIMITS"
            return
        for q in self.pend:                                    # newest zone wins per (story, tf, model)
            if (q.story_id, q.tf_e, q.model, q.ladder) == (o.story_id, o.tf_e, o.model, o.ladder):
                q.state = "REPLACED"
        self.pend = [q for q in self.pend if q.state == "PENDING"] + [o]

    def _result(self):
        sig = pd.DataFrame([{"time": pd.Timestamp(o.created_end, tz="UTC"), "pair": o.pair, "order": o.id,
                             "story": o.story_id, "tf_e": o.tf_e, "model": o.model, "dir": o.dir, "entry": o.entry,
                             "stop": o.stop, "target": o.target, "rr": o.rr, "grade": o.grade, "score": o.score,
                             "status": o.state, "ladder": o.ladder, **{f"f_{k}": v for k, v in o.flags.items()}} for o in self.orders])
        tr = pd.DataFrame(self.trades)
        return Result(sig, tr, dict(self.entry.rejects), self.story.machines)


def run_pair(pair, h1, params=DEFAULT):
    return Engine(pair, h1, params).run()
