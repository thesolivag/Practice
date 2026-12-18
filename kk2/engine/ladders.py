"""Counter-trend ladder (CT), engulf-bias path (EB), retest-of-BOS lifecycle (RB).  Spec: kk2/spec/05_counter_trend.md.

All three produce `bias` dicts of the same shape as StoryEngine.bias() plus `ladder` ("CT"/"EB"/"RB"), `ct_flag` (the counter_trend grade flag) and
optionally `entry_tfs`; the EntryEngine and Engine treat them like any other bias.  Every function uses only closed bars (no lookahead).
"""
import numpy as np

from .story import Machine, CONFIRMED, IDLE, GRADE_SCORE
from .entry import fully_engulf
from .levels import SELL, BUY, next_target, FRESH_STATES

STACK_BIAS_KEYS = ("W", "D", "4H")


def _aligned_info(p, dirs, d):
    stack = p.stack_tfs()
    return (sum(1 for tf in stack if dirs.get(tf) == d), all(dirs.get(tf) == d for tf in stack))


def ct_bias(story, dirs, t64, p):
    """spec/05 A: highest-B CONFIRMED storyline (B in ct_build_tfs) that FAILS the with-trend gate, still fresh and young.
    The with-trend gate (03 s5.3) is exactly the ladder's own `_gate_ok` with the default WD4 semantics."""
    best = None
    maxage = np.timedelta64(int(p.ct_max_age_hours * 60), "m")
    order = ["M", "W", "D", "4H"]
    for m in story.live:
        if m.state != CONFIRMED or m.B not in p.ct_build_tfs:
            continue
        d = m.dir
        if story._gate_ok(dirs, d):                                   # with-trend: owned by the WT ladder
            continue
        if p.ct_require_fresh and m.flags.get("not_fresh"):
            continue
        if m.confirm_end is None or (t64 - m.confirm_end) > maxage:   # spec/05 A4: story life
            continue
        if p.ct_require_next_period and not m.flags.get("next_period"):
            continue
        rank = (-order.index(m.B), GRADE_SCORE[m.grade], m.rej_idx)
        if best is None or rank > best[0]:
            best = (rank, m)
    if best is None:
        return None
    m = best[1]
    n_al, a_plus = _aligned_info(p, dirs, m.dir)
    mdir = dirs.get("M", 0)
    return {"machine": m, "dir": m.dir, "driving_tf": m.B, "grade": m.grade, "counter_trend": False, "ct_flag": True,
            "ladder": "CT", "aligned_tfs": n_al, "a_plus_alignment": False,
            "flags": dict(m.flags, counter_monthly=bool(mdir != 0 and mdir != m.dir), counter_trend=True),
            "targets": list(m.targets), "invalidation_price": m.inval_price}


class _Lvl:
    def __init__(self, price):
        self.price = price


def _synthetic(mid, B, L, d, K, rej_idx, rej_end, rej_range, confirm_end, grade="MEDIUM", flags=None):
    m = Machine(mid, B, L, d, K, rej_idx, rej_end, rej_range, 0, None, None, False, state=CONFIRMED, flags=flags or {},
                grade=grade, periods_after=1, confirm_end=confirm_end, confirm_idx=0, broken_level=getattr(K, "price", None),
                targets=[], target_ref=None, inval_price=getattr(K, "price", None), t_formed=rej_end)
    m.flags.setdefault("not_fresh", False)
    m.flags.setdefault("overlap", False)
    return m


class EngulfBias:
    """spec/05 C.  On every closed 4H bar: fully engulfing (04 2.4) whose range contains a (pre-existing) D or 4H key level of the matching role
    with the close back on the trend side -> a bias machine for `eb_max_age_4h` 4H bars; killed by a 4H close beyond the engulf extreme."""

    def __init__(self, eng):
        self.e = eng
        self.machines = []
        self.n = 0

    def on_4h_close(self, i):
        e, p = self.e, self.e.p
        bars = e.mtf["4H"]
        if i < 1:
            return
        c1 = (bars.o[i - 1], bars.h[i - 1], bars.l[i - 1], bars.c[i - 1])
        c2 = (bars.o[i], bars.h[i], bars.l[i], bars.c[i])
        for m in self.machines:                                         # invalidation (extreme close-break) and age
            if m.state != CONFIRMED:
                continue
            ext = m.inval_price
            if (m.dir > 0 and c2[3] < ext) or (m.dir < 0 and c2[3] > ext) or i - m.rej_idx > p.eb_max_age_4h:
                m.state = IDLE
        for long in (True, False):
            if not fully_engulf(c1, c2, long, p.engulf_strict_sweep):
                continue
            hit = None
            dlv = [x.price for x in e.books["D"].active]
            for tf in ("D", "4H"):
                for lv in e.books[tf].active:
                    if lv.t_form >= bars.end[i]:                        # the level must exist before the engulf closed
                        continue
                    if p.eb_require_fresh and lv.state_at(bars.end[i - 1]) not in FRESH_STATES:
                        continue                                        # fresh before the engulf candle (day-5 588-594)
                    if tf == "4H" and p.eb_require_d_level and not any(abs(x - lv.price) <= p.eb_d_prox_frac * lv.price for x in dlv):
                        continue                                        # AUDJPY: 4H 92.400 sits 3 pips from the daily 92.434
                    if long and lv.origin > 0 and c2[2] <= lv.price <= c2[3]:
                        hit = hit or lv
                    if (not long) and lv.origin < 0 and c2[3] <= lv.price <= c2[1]:
                        hit = hit or lv
                if hit is not None:
                    break
            if hit is None:
                continue
            self.n += 1
            ext = c2[2] if long else c2[1]
            mm = _synthetic(f"EB{i}{'B' if long else 'S'}{self.n}", "D", "4H", 1 if long else -1, hit, i, bars.end[i], (c2[2], c2[1]),
                            bars.end[i], flags={"engulf_tf": hit.tf})
            mm.inval_price = ext
            for q in self.machines:                                      # newer engulf of the same side replaces the older one
                if q.state == CONFIRMED and q.dir == mm.dir:
                    q.state = IDLE
            self.machines.append(mm)
            e.ladder_machines[mm.id] = mm

    def biases(self, dirs):
        out = []
        p = self.e.p
        tfs = tuple(t for t in ("2H", "1H") if t in self.e.mtf) if p.use_2h else ("1H",)
        for m in self.machines:
            if m.state != CONFIRMED:
                continue
            counter = not (dirs.get("W") == m.dir and dirs.get("D") == m.dir)
            n_al, a_plus = _aligned_info(p, dirs, m.dir)
            out.append({"machine": m, "dir": m.dir, "driving_tf": "4H", "grade": m.grade, "counter_trend": False, "ct_flag": counter,
                        "ladder": "EB", "entry_tfs": tfs, "aligned_tfs": n_al, "a_plus_alignment": False,
                        "flags": dict(m.flags, counter_trend=counter), "targets": [], "invalidation_price": m.inval_price})
        return out


class RetestBOS:
    """spec/05 D.  With-trend (W, D, 4H MRB all equal d) and the D MRB's last break (direction d) is at most `rb_max_age_d` D bars old: the first H1 bar
    that wicks to the broken level and closes back on the trend side (read inside the still-forming D candle) arms a bias machine for `rb_life_hours`;
    killed by a D close beyond the level on the far side."""

    def __init__(self, eng):
        self.e = eng
        self.machines = []
        self.used = set()
        self.n = 0

    def on_h1_close(self, n, dirs):
        e, p = self.e, self.e.p
        b = e.mtf["1H"]
        t64 = b.end[n]
        life = np.timedelta64(int(p.rb_life_hours * 60), "m")
        for m in self.machines:
            if m.state == CONFIRMED and (t64 - m.confirm_end > life):
                m.state = IDLE
        brks = e.mrb["D"].breaks
        if not brks:
            return
        for d in (1, -1):
            if not all(dirs.get(tf) == d for tf in STACK_BIAS_KEYS) or dirs.get("M", 0) not in (0, d):
                continue
            br = brks[-1]
            if br.dir != d or br.t_end is None or t64 <= br.t_end or (t64 - br.t_end) > np.timedelta64(p.rb_max_age_d * 24 * 60, "m"):
                continue
            key = (br.idx, d)
            if key in self.used:
                continue
            lvl = br.level
            h, l, c = b.h[n], b.l[n], b.c[n]
            if (d < 0 and h >= lvl and c < lvl) or (d > 0 and l <= lvl and c > lvl):
                self.used.add(key)
                self.n += 1
                tol = 1e-4 * lvl
                mm = _synthetic(f"RB{n}{'B' if d > 0 else 'S'}{self.n}", "D", "4H", d, _Lvl(lvl), br.idx, br.t_end,
                                (min(l, lvl) - tol, max(h, lvl) + tol), t64, grade="MEDIUM", flags={"retest_of_bos": True})
                mm.inval_price = lvl
                self.machines.append(mm)
                e.ladder_machines[mm.id] = mm

    def biases(self, dirs, t64):
        out = []
        p = self.e.p
        for m in self.machines:
            if m.state != CONFIRMED:
                continue
            n_al, a_plus = _aligned_info(p, dirs, m.dir)
            out.append({"machine": m, "dir": m.dir, "driving_tf": "D", "grade": m.grade, "counter_trend": False, "ct_flag": False,
                        "ladder": "RB", "aligned_tfs": n_al, "a_plus_alignment": a_plus, "flags": dict(m.flags, counter_trend=False),
                        "targets": [], "invalidation_price": m.inval_price})
        return out

    def on_d_close(self, i):
        Db = self.e.mtf["D"]
        c = Db.c[i]
        for m in self.machines:
            if m.state == CONFIRMED and ((m.dir < 0 and c > m.inval_price) or (m.dir > 0 and c < m.inval_price)):
                m.state = IDLE
