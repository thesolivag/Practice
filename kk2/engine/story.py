"""Storyline / bias state machine.  Spec: kk2/spec/03_storyline.md (sections cited inline).

Machine per (B, rejection episode).  Rejection is evaluated on the CLOSE of a B candle (T2); the lower-TF
(L = LADDER[B]) breakout reference R is anchored at the first L bar touching K (3.1) using only earlier L bars.
Early (same-period) breaks are found retroactively at the B close, which is equivalent to the buffered
`early_break` of T3.
"""
from dataclasses import dataclass, field
from typing import Optional, List
import numpy as np

from .levels import reaction_level, overlap, next_target, SELL, BUY
from .structure import breakout_reference, pivots_from_closes, pivots_before

LADDER = {"M": "W", "W": "D", "D": "4H", "4H": "1H"}          # spec/03 s0.1
PENDING, CHOCH_ONLY, CONFIRMED, INVALIDATED, DONE, IDLE = "REJECTED_PENDING_BO", "CHOCH_ONLY", "CONFIRMED", "INVALIDATED", "DONE", "IDLE"
GRADE_SCORE = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}


def grade_from_periods(periods_after, high_max=2):
    """03 s3.5 / settled C2: 0 LOW (same period), 1..high_max HIGH (next period), more MEDIUM.  Never a filter."""
    if periods_after <= 0:
        return "LOW"
    return "HIGH" if periods_after <= high_max else "MEDIUM"


@dataclass
class Machine:
    id: str
    B: str
    L: str
    dir: int                      # +1 bullish, -1 bearish
    K: object
    rej_idx: int
    rej_end: object
    rej_range: tuple              # (low, high) of rejection candle
    tap_idx: int                  # first L bar touching K
    R: object
    R2: object
    same_candle: bool
    state: str = PENDING
    flags: dict = field(default_factory=dict)
    grade: Optional[str] = None
    periods_after: Optional[int] = None
    confirm_end: object = None
    confirm_idx: Optional[int] = None
    broken_level: Optional[float] = None
    targets: list = field(default_factory=list)
    target_ref: Optional[float] = None
    inval_price: Optional[float] = None
    t_formed: object = None
    h1_tap: Optional[int] = None      # ENGINE_ALIGNMENT (b): first H1 bar touching K inside the rejection candle
    h1_ref: object = None             # H1 breakout reference (R, or R2 for a same-candle R)


class StoryEngine:
    def __init__(self, params, mtf, books, structs):
        self.p, self.mtf, self.books, self.structs = params, mtf, books, structs
        self.machines: List[Machine] = []
        self.live: List[Machine] = []                 # non-terminal machines only (perf; identical behaviour)
        self.build = list(params.build_tfs) + (["4H"] if params.allow_h4_origin else [])
        self.n = 0
        self.trace = None                             # FORENSICS debug tracing: a list -> machine events are appended (no behaviour change)

    def _t(self, ev, m=None, t=None, **kw):
        if self.trace is not None:
            self.trace.append(dict(ev=ev, t=t, id=getattr(m, "id", None), B=getattr(m, "B", None), dir=getattr(m, "dir", None),
                                   state=getattr(m, "state", None), **kw))

    # ------------------------------------------------------------------ B candle closes (T2, T7)
    def on_B_close(self, B, ib):
        if B not in self.build:
            return
        Bb, L = self.mtf[B], LADDER[B]
        o, h, l, c = Bb.o[ib], Bb.h[ib], Bb.l[ib], Bb.c[ib]
        start, end = Bb.start[ib], Bb.end[ib]
        self._purge()
        for m in self.live:
            if m.B != B:
                continue
            beyond = (m.dir < 0 and c > m.K.price) or (m.dir > 0 and c < m.K.price)
            if m.state in (PENDING, CHOCH_ONLY) and beyond:            # T6/T7: B close beyond K -> abandon
                m.state = IDLE
                self._t("abandon_B_close_beyond_K", m, end)
            elif m.state == CONFIRMED and beyond and B != "M":        # section 6 invalidation
                m.state = INVALIDATED
                self._t("invalidated_B_close_beyond_K", m, end)
        for side, d in ((SELL, -1), (BUY, +1)):
            r = reaction_level(self.books[B], start, h, l, c, side, start)
            if r is None:
                continue
            K, fresh = r
            if self._collapse_overlap(B, K):                            # 2.3: effective origin = L(B)
                self._t("overlap_collapse_skip", None, end, B_tf=B, side=d, K=K.price, K_kind=K.kind, K_tf=K.tf)
                continue
            self._new_machine(B, L, ib, d, K, fresh, start, end, h, l)

    def _purge(self):
        self.live = [m for m in self.live if m.state in (PENDING, CHOCH_ONLY, CONFIRMED)]

    def _collapse_overlap(self, B, K):
        if not (self.p.overlap_collapse and B in ("M", "W")):
            return False
        L = LADDER[B]
        return any(overlap(K, lv, self.p.tol_overlap_frac) for lv in self.books[L].active)

    def _new_machine(self, B, L, ib, d, K, fresh, start, end, h, l):
        Bb, Lb = self.mtf[B], self.mtf[L]
        lo = int(np.searchsorted(Lb.end, start, side="right"))
        hi = int(np.searchsorted(Lb.end, end, side="right"))
        tap_idx = hi
        for j in range(lo, hi):
            if (d < 0 and Lb.h[j] >= K.price) or (d > 0 and Lb.l[j] <= K.price):
                tap_idx = j
                break
        ref = breakout_reference(Lb.c, Lb.h, Lb.l, tap_idx, d, self.p.swing_n, K.price, d > 0, self.p.max_lookback_bars)
        if ref is None:                                                 # N2 - no reference swing
            self._t("no_reference_swing", None, end, B_tf=B, side=d, K=K.price, K_kind=K.kind)
            return
        for m in self.live:                                             # supersede older pending, same side
            if m.B == B and m.dir == d and m.state in (PENDING, CHOCH_ONLY):
                m.state = DONE
                self._t("superseded", m, end)
        self.n += 1
        m = Machine(f"{B}{ib}{'B' if d > 0 else 'S'}{self.n}", B, L, d, K, ib, end, (l, h), tap_idx, ref["R"],
                    ref["R2"], ref["same_candle"], t_formed=end)
        m.flags = {"not_fresh": not fresh, "choch_first": False, "same_period": False, "sweep_before_break": False,
                   "overlap": any(overlap(K, lv, self.p.tol_overlap_frac) for lv in (self.books[L].active if L in self.books else ()))}
        excl = (l, h) if self.p.n6_exclude_rej_range else None          # price the rejection candle itself already traded
        m.target_ref = next_target(K.price, d, [self.books[B]], [self.structs[B]], self.p.tol_overlap_frac, False, excl)
        self.machines.append(m)
        self.live.append(m)
        self._t("created", m, end, K=K.price, K_kind=K.kind, K_tf=K.tf, K_state=K.state_at(start), fresh=fresh, R=ref["R"].price,
                R_t=Lb.end[ref["R"].idx], same_candle=ref["same_candle"], R2=(ref["R2"].price if ref["R2"] is not None else None),
                tap_t=(Lb.end[tap_idx] if tap_idx < len(Lb.end) else None), target_ref=m.target_ref, rej_range=(l, h))
        for j in range(tap_idx, hi):                                    # early (same-period) breaks, buffered T3
            self._step_L(m, j, retro=True)
            if m.state in (CONFIRMED, IDLE):
                break
        if self.p.d_confirm_h1 and B == "D" and "1H" in self.mtf:        # ENGINE_ALIGNMENT (b): H1 reference anchored at the first H1 tap of K
            Hb = self.mtf["1H"]
            lo1 = int(np.searchsorted(Hb.end, start, side="right"))
            hi1 = int(np.searchsorted(Hb.end, end, side="right"))
            tap1 = hi1
            for j in range(lo1, hi1):
                if (d < 0 and Hb.h[j] >= K.price) or (d > 0 and Hb.l[j] <= K.price):
                    tap1 = j
                    break
            r1 = breakout_reference(Hb.c, Hb.h, Hb.l, tap1, d, self.p.swing_n, K.price, d > 0, self.p.max_lookback_bars)
            if r1 is not None:
                m.h1_tap, m.h1_ref = tap1, (r1["R2"] if r1["same_candle"] else r1["R"])
            if m.state in (PENDING, CHOCH_ONLY):
                for j in range(tap1, hi1):                              # same-period H1 breaks (retro, all bars closed)
                    self._step_h1(m, j)
                    if m.state != PENDING and m.state != CHOCH_ONLY:
                        break

    def on_h1_close(self, j):
        """ENGINE_ALIGNMENT (b): called once per closed H1 bar (after the HTF events of that close)."""
        Hb = self.mtf["1H"]
        for m in list(self.live):
            if m.B == "D" and m.state in (PENDING, CHOCH_ONLY) and Hb.end[j] > m.rej_end:
                self._step_h1(m, j)

    def _step_h1(self, m, j):
        ref = m.h1_ref
        if ref is None:
            return
        c = self.mtf["1H"].c[j]
        eps = self.p.break_eps
        if (m.dir > 0 and c > ref.price + eps) or (m.dir < 0 and c < ref.price - eps):
            self._confirm(m, j, ref, ltf="1H", tap=m.h1_tap)
            m.flags["h1_confirm"] = True
            order = ["LOW", "MEDIUM", "HIGH"]
            g = {"HIGH": 2, "MEDIUM": 1, "LOW": 0}[m.grade]
            m.grade = order[max(0, g - self.p.h1_confirm_grade_steps)]

    # ------------------------------------------------------------------ L bar closes (T3-T6, T7)
    def on_L_close(self, B, jl):
        Lb = self.mtf[LADDER[B]]
        self._purge()
        for m in list(self.live):
            if m.B != B or Lb.end[jl] <= m.rej_end:
                continue
            self._step_L(m, jl)

    def _step_L(self, m, j, retro=False):
        Lb = self.mtf[m.L]
        c, h, l = Lb.c[j], Lb.h[j], Lb.l[j]
        eps = self.p.break_eps
        if m.state in (PENDING, CHOCH_ONLY):
            ref = m.R if m.state == PENDING else m.R2
            if ref is not None:
                broke = c > ref.price + eps if m.dir > 0 else c < ref.price - eps
                if broke:                                                # strict close beyond (S1)
                    if m.state == PENDING and m.same_candle:
                        m.state = CHOCH_ONLY                              # T4 (CHoCH, 50-50, not a storyline)
                        m.flags["choch_seen"] = True
                        self._t("choch_only", m, Lb.end[j])
                        return
                    self._confirm(m, j, ref)
                    return
            if m.target_ref is not None and ((m.dir > 0 and h >= m.target_ref) or (m.dir < 0 and l <= m.target_ref)):
                m.state = IDLE                                            # T6 / N6 target tagged before breakout
                self._t("abandon_target_tagged_before_breakout", m, Lb.end[j], target_ref=m.target_ref)
            return
        if m.state == CONFIRMED:
            if m.B == "M" and ((m.dir > 0 and c < m.inval_price) or (m.dir < 0 and c > m.inval_price)):
                m.state = INVALIDATED                                     # 6: weekly close beyond monthly extreme
                self._t("invalidated_monthly", m, Lb.end[j])
            elif self.p.t8_done and m.targets and ((m.dir > 0 and h >= m.targets[-1]) or (m.dir < 0 and l <= m.targets[-1])):
                m.state = DONE                                            # T8 final target tagged
                self._t("done_final_target", m, Lb.end[j])

    def _confirm(self, m, j, ref, ltf=None, tap=None):
        Bb, Lb = self.mtf[m.B], self.mtf[ltf or m.L]
        tap_idx = m.tap_idx if tap is None else tap
        pb = Bb.count_ended_before(Lb.end[j])            # B bar containing this L close (causal count)
        m.periods_after = pb - m.rej_idx
        m.grade = grade_from_periods(m.periods_after, self.p.grade_high_max_periods)
        m.flags["same_period"] = m.periods_after <= 0
        m.flags["next_period"] = 1 <= m.periods_after <= self.p.grade_high_max_periods
        m.flags["choch_first"] = m.state == CHOCH_ONLY
        # sweep before break (3.2): wick beyond prior opposite pivot, close back
        kind = "L" if m.dir > 0 else "H"
        pv = [p for p in pivots_before(Lb.c, tap_idx, self.p.swing_n) if p.kind == kind]
        if not pv:
            pv = [p for p in pivots_from_closes(Lb.c[:tap_idx], self.p.swing_n) if p.kind == kind]
        if pv:
            q = pv[-1].price
            for x in range(tap_idx, j + 1):
                if (m.dir > 0 and Lb.l[x] < q <= Lb.c[x]) or (m.dir < 0 and Lb.h[x] > q >= Lb.c[x]):
                    m.flags["sweep_before_break"] = True
        m.state = CONFIRMED
        m.confirm_end, m.confirm_idx, m.broken_level = Lb.end[j], j, ref.price
        lo, hi = m.rej_range
        m.inval_price = (lo if m.dir > 0 else hi) if m.B == "M" else m.K.price     # 6 (monthly: wick extreme)
        t1 = ref.price                                                             # 7.1
        t2 = next_target(t1, m.dir, [self.books[m.B]], [self.structs[m.B], self.structs[m.L]], self.p.tol_overlap_frac, False)
        t3 = next_target(t1, m.dir, [self.books[m.B]], [], self.p.tol_overlap_frac, False)
        ts = sorted({x for x in (t1, t2, t3) if x is not None}, reverse=m.dir < 0)
        m.targets = ts
        self._t("confirmed", m, Lb.end[j], ltf=ltf or m.L, ref=ref.price, grade=m.grade, targets=list(ts))
        for o in self.live:                                                        # T7 / T8
            if o is m or o.B != m.B:
                continue
            if o.state == CONFIRMED and o.dir == m.dir:
                o.state = DONE
                self._t("done_replaced_same_dir", o, Lb.end[j], by=m.id)
            elif o.state == CONFIRMED and o.dir != m.dir and GRADE_SCORE[m.grade] > GRADE_SCORE[o.grade]:
                o.state = INVALIDATED
                self._t("invalidated_by_opposite", o, Lb.end[j], by=m.id)

    # ------------------------------------------------------------------ bias (section 5)
    def _gate_ok(self, dirs, d):
        """5.3 alignment gate.  gate_mode: WD4 (default, W+D+4H) | WD | 2of3 (>=2 of W,D,4H) | none (storyline only; diagnostic)."""
        mode = self.p.gate_mode
        w, dd, h4 = dirs.get("W") == d, dirs.get("D") == d, dirs.get("4H") == d
        if mode == "none":
            return True
        if mode == "grade":                    # ENGINE_ALIGNMENT (a): alignment is a grade; optional minimum count of agreeing stack TFs
            return self.align_score(dirs, d) >= self.p.min_align_score
        if mode == "2of3":
            return (w + dd + h4) >= 2
        if mode == "HTF":                      # why-not-aligned: only the HTF trend (W agrees, M does not oppose) gates; D/4H are what the storyline itself resolves
            return w and dirs.get("M", 0) in (0, d)
        if mode == "HTFM":                     # W agrees or (W flat and M agrees)
            return (w and dirs.get("M", 0) in (0, d)) or (dirs.get("W", 0) == 0 and dirs.get("M", 0) == d)
        return w and dd and (h4 or not self.p.gate_h4_required or mode == "WD")

    def align_score(self, dirs, d):
        """number of stack TFs (M/W/D/4H, + 3D if on) whose MRB direction agrees with d."""
        return sum(1 for tf in self.p.stack_tfs() if dirs.get(tf) == d)

    def bias(self, dirs):
        """5.1/5.3: highest-B CONFIRMED storyline whose direction passes the alignment gate."""
        best = None
        for m in self.live:
            if m.state != CONFIRMED:
                continue
            d = m.dir
            if not self._gate_ok(dirs, d):
                continue
            mdir = dirs.get("M", 0)
            counter = mdir != 0 and mdir != d                                      # 5.4
            rank = (-list(("M", "W", "D", "4H")).index(m.B), GRADE_SCORE[m.grade], m.rej_idx)
            if best is None or rank > best[0]:
                best = (rank, m, counter)
        if best is None:
            return None
        _, m, counter = best
        stack = self.p.stack_tfs()
        return {"machine": m, "dir": m.dir, "driving_tf": m.B, "grade": m.grade, "counter_trend": counter,
                "aligned_tfs": sum(1 for tf in stack if dirs.get(tf) == m.dir),
                "a_plus_alignment": all(dirs.get(tf) == m.dir for tf in stack),
                "flags": dict(m.flags, counter_monthly=counter), "targets": list(m.targets),
                "invalidation_price": m.inval_price}
