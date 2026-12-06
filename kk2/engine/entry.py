"""Entry models, stops, targets.  Spec: kk2/spec/04_entry_risk.md."""
from dataclasses import dataclass, field
from typing import Optional

from .levels import next_target, target_candidates, FRESH_STATES, SELL
from .structure import find_inducement


HTF_OF = {"15m": "1H", "30m": "1H", "1H": "4H", "2H": "4H", "4H": "D"}          # next-higher TF whose key level the entry zone should sit on (04 s2.6)


def pip_size(pair):
    return 0.1 if pair == "XAUUSD" else 0.01 if "JPY" in pair else 0.0001      # XAU pip = $0.10 (REPORT rec 7, telegram/build.pip)


def stop_cap_pips(pair, p, tf_e="4H"):
    if pair == "XAUUSD":                                                        # spec/04 s4: 32 pts for 4H, 10 pts for 1H/30m entries
        return p.xau_stop_cap_pips if tf_e in ("4H", "2H") else p.xau_stop_cap_ltf_pips
    return p.stop_cap_jpy_pips if "JPY" in pair else p.stop_cap_fx_pips        # S3


def ct_stop_cap_pips(pair, p, tf_e="4H"):
    if pair == "XAUUSD":                                                        # same CT/WT ratio as FX (15/20)
        return stop_cap_pips(pair, p, tf_e) * p.ct_stop_cap_fx_pips / p.stop_cap_fx_pips
    return p.ct_stop_cap_jpy_pips if "JPY" in pair else p.ct_stop_cap_fx_pips


def stop_rules(pair, p):
    """(buffer pips, stop-length floor pips) by pair class."""
    if pair == "XAUUSD":
        return p.xau_stop_buffer_pips, p.xau_stop_min_pips
    return p.stop_buffer_min_pips, p.stop_min_total_pips


@dataclass
class Order:
    id: str
    story_id: str
    pair: str
    tf_e: str
    dir: int
    model: str                 # CM | ENGULF
    entry: float
    stop: float
    target: float
    rr: float
    created_end: object
    zone: tuple
    flags: dict = field(default_factory=dict)
    grade: str = "B"
    score: int = 0
    immediate: bool = False
    state: str = "PENDING"
    bars_pending: int = 0
    ladder: str = "WT"          # WT with-trend | CT counter-trend (spec/05 A) | EB engulf bias (C) | RB retest of BOS (D)
    far: float = float("nan")    # far edge (wick extreme) of the origin zone, before the stop buffer (ENGINE_M15 ltf_refine)


def zone_used_before_break(lows, highs, p, brk_i, near, long):
    """04 2.1.4: zone is 'used' if, after price first left it, a bar traded back into the near edge before the
    breakout bar.  (Leaving = bar entirely beyond the near edge.)"""
    left = False
    for k in range(p + 1, brk_i):
        if long:
            if lows[k] > near:
                left = True
            elif left and lows[k] <= near:
                return True
        else:
            if highs[k] < near:
                left = True
            elif left and highs[k] >= near:
                return True
    return False


def fully_engulf(c1, c2, long, strict=True):
    """04 2.4; c = (o,h,l,c).  Bull: c1 bearish, c2 bullish body covers c1 body and c2.low takes c1.low."""
    if long:
        ok = c1[3] < c1[0] and c2[3] > c2[0] and c2[0] <= c1[3] and c2[3] >= c1[0]
        return ok and (c2[2] < c1[2] if strict else c2[2] <= c1[2])
    ok = c1[3] > c1[0] and c2[3] < c2[0] and c2[0] >= c1[3] and c2[3] <= c1[0]
    return ok and (c2[1] > c1[1] if strict else c2[1] >= c1[1])


class EntryEngine:
    def __init__(self, pair, params, mtf, structs, books):
        self.pair, self.p, self.mtf, self.structs, self.books = pair, params, mtf, structs, books
        self.pending = {}
        self.rejects = {}
        self.n = 0
        self.trace = None              # FORENSICS debug tracing: a list -> every entry attempt / reject is appended (no behaviour change)
        self._ctx = None

    def _rej(self, why, **kw):
        self.rejects[why] = self.rejects.get(why, 0) + 1
        if self.trace is not None:
            self.trace.append(dict(ev="reject", why=why, **(self._ctx or {}), **kw))

    def on_tf_close(self, tf_e, i, bias):
        m = bias["machine"]
        if tf_e not in (bias.get("entry_tfs") or self.p.entry_tfs_for(m.B)):
            return None
        bars = self.mtf[tf_e]
        if bars.end[i] < m.confirm_end:                       # breakout must already be confirmed (E0)
            return None
        long = m.dir > 0
        out = None
        s = self.structs[tf_e]
        if self.trace is not None:
            self._ctx = dict(t=bars.end[i], tf=tf_e, story=m.id, B=m.B, dir=m.dir, ladder=bias.get("ladder", "WT"))
        brk = []
        for b in reversed(s.breaks):
            if b.idx < i:
                break
            if b.idx == i and b.dir == m.dir:
                brk.append(b)
        if brk:
            if self.p.entry_model == "bo_retest":                # FORENSICS F3: limit at the broken swing itself (his 'break out retest'), not at the leg's origin
                out = self._bo_retest(tf_e, i, m, bias, brk[-1], long) or out
            else:
                out = self._cm(tf_e, i, m, bias, brk[-1], long) or out
        if self.p.enable_engulf_model and i >= 1:
            c1 = (bars.o[i - 1], bars.h[i - 1], bars.l[i - 1], bars.c[i - 1])
            c2 = (bars.o[i], bars.h[i], bars.l[i], bars.c[i])
            if fully_engulf(c1, c2, long, self.p.engulf_strict_sweep) and self._in_htf(m, c2[2], c2[1], tf_e):
                ext = c2[2] if long else c2[1]
                body = abs(c2[3] - c2[0])
                out = self._make(tf_e, i, m, bias, "ENGULF", c2[3], ext, body, (min(c2[0], c2[3]), max(c2[0], c2[3])),
                                 long, immediate=True) or out
        return out

    def _in_htf(self, m, lo, hi, tf_e=None):
        if not self.p.zone_htf_gate:
            return True
        if hi >= m.rej_range[0] and lo <= m.rej_range[1]:
            return True
        if self.p.zone_gate_htf_levels and tf_e in HTF_OF:         # 04 s2.6: entry zone sits on a KL of the next-higher TF
            book = self.books.get(HTF_OF[tf_e])
            tol = self.p.zone_htf_level_tol_frac * hi
            if book is not None and any(lo - tol <= lv.price <= hi + tol for lv in book.active):
                return True
        return False

    def _cm(self, tf_e, i, m, bias, brk, long):
        s, bars = self.structs[tf_e], self.mtf[tf_e]
        want = "L" if long else "H"
        src = [q for q in s.pivots if q.idx == brk.level_idx]
        pool = s.pivots if src else s.raw
        origin = [q for q in pool if q.kind == want and q.idx < brk.level_idx]
        if not origin:
            if self.trace is not None:                          # tracing only (not counted in self.rejects)
                self.trace.append(dict(ev="reject", why="no_origin_pivot", **self._ctx))
            return None
        pv = origin[-1]
        a = pv.idx - (self.p.zone_cluster - 1)
        rng = range(max(a, 0), pv.idx + 1)
        body_lo = min(min(bars.o[k], bars.c[k]) for k in rng)
        body_hi = max(max(bars.o[k], bars.c[k]) for k in rng)
        near = body_hi if long else body_lo
        far = min(bars.l[k] for k in rng) if long else max(bars.h[k] for k in rng)
        if self.trace is not None:
            self._ctx.update(zone=(body_lo, body_hi), far=far, brk_level=brk.level)
        if zone_used_before_break(bars.l, bars.h, pv.idx, i, near, long):
            self._rej("zone_used"); return None
        if not self._in_htf(m, body_lo, body_hi, tf_e):
            self._rej("outside_htf_zone"); return None
        return self._make(tf_e, i, m, bias, "CM", near, far, body_hi - body_lo, (body_lo, body_hi), long, pv=pv)

    def _bo_retest(self, tf_e, i, m, bias, brk, long):
        """FORENSICS F3 (default off): Kevin's 'my entries are simply break out retest' (post 5777).  The entry-TF close that broke the last
        swing in the story direction arms a limit AT that swing's close price (the line-chart breakout level), not at the origin of the leg.
        Stop = a fixed distance beyond the level (his drawn stops: median ~8-11 pips FX, ~$6.4 XAU, VERIFY_M1 s4); target / RR / caps as CM."""
        p, pip = self.p, pip_size(self.pair)
        lvl = brk.level
        if self.trace is not None:
            self._ctx.update(zone=(lvl, lvl), far=None, brk_level=lvl)
        if p.bo_htf_gate and not self._in_htf(m, lvl, lvl, tf_e):
            self._rej("outside_htf_zone"); return None
        buf_pips, _ = stop_rules(self.pair, p)
        sp = p.bo_stop_pips_xau if self.pair == "XAUUSD" else p.bo_stop_pips
        far = lvl - (sp - buf_pips) * pip if long else lvl + (sp - buf_pips) * pip
        return self._make(tf_e, i, m, bias, "BO", lvl, far, 0.0, (lvl, lvl), long)

    def _far_target(self, entry, m, books, structs, risk, min_rr, nearest):
        """first_ok: nearest candidate paying >= min_rr (and <= target_max_rr if set).  story: the storyline's final target if it pays, else first_ok."""
        p = self.p
        ok = lambda x: abs(x - entry) / risk >= min_rr and (p.target_max_rr <= 0 or abs(x - entry) / risk <= p.target_max_rr)
        if p.target_mode == "story" and getattr(m, "targets", None):
            st = m.targets[-1]
            if ((st > entry) if m.dir > 0 else (st < entry)) and ok(st):
                return st, "story"
        if abs(nearest - entry) / risk >= min_rr:
            return nearest, "nearest"
        for x in target_candidates(entry, m.dir, books, structs):
            if ok(x):
                return x, "further"
        return None, None

    def _opp_block(self, entry, tgt, d, risk):
        lim = entry + d * self.p.opp_block_r * risk
        for tf in ("D", "W", "M"):
            bk = self.books.get(tf)
            if bk is None:
                continue
            for lv in bk.active:
                if lv.retired or lv.state not in FRESH_STATES or ((lv.role == SELL) != (d > 0)):
                    continue
                x = lv.price
                if (d > 0 and entry < x < min(tgt, lim)) or (d < 0 and max(tgt, lim) < x < entry):
                    return True
        return False

    def _make(self, tf_e, i, m, bias, model, entry, far, zone_h, zone, long, immediate=False, pv=None):
        p, pip = self.p, pip_size(self.pair)
        buf_pips, floor_pips = stop_rules(self.pair, p)
        buf = max(buf_pips * pip, p.stop_buffer_zone_frac * zone_h)         # S2 / 04 s7
        stop = far - buf if long else far + buf
        if floor_pips > 0 and abs(entry - stop) < floor_pips * pip:   # S2 variant: 5 pips is the stop LENGTH
            stop = entry - floor_pips * pip if long else entry + floor_pips * pip
        risk = abs(entry - stop)
        ladder = bias.get("ladder", "WT")
        cap = ct_stop_cap_pips(self.pair, p, tf_e) if ladder == "CT" else stop_cap_pips(self.pair, p, tf_e)
        if risk / pip > cap:                                                             # S3: refine or skip (CT: ~15 pips, spec/05 A3)
            self._rej("stop_cap", entry=entry, stop=stop); return None
        books = [b for b in (self.books.get(m.B), None if p.entry_target_books == "B" else self.books.get(m.L)) if b is not None]
        structs = [self.structs[t] for t in (m.B, m.L) if t in self.structs]
        tgt = next_target(entry, m.dir, books, structs, p.tol_overlap_frac)
        if tgt is None:
            self._rej("no_target", entry=entry, stop=stop); return None
        min_rr = p.ct_min_rr if ladder == "CT" else p.min_rr
        tkind = "nearest"
        if p.target_mode != "nearest":                                                   # ENGINE_ALIGNMENT (c): farther liquidity instead of a lower min_rr
            nearest_t = tgt
            tgt, tkind = self._far_target(entry, m, books, structs, risk, min_rr, tgt)
            if tgt is None:
                self._rej("min_rr", entry=entry, stop=stop, nearest_target=nearest_t); return None
        rr = abs(tgt - entry) / risk
        if rr < min_rr:
            self._rej("min_rr", entry=entry, stop=stop, target=tgt); return None
        if p.opp_block_r > 0 and self._opp_block(entry, tgt, m.dir, risk):               # ENGINE_ALIGNMENT (f): spec/02 4.3 hard block
            self._rej("opp_fresh_htf_level"); return None
        s = self.structs[tf_e]
        idm = find_inducement(s, m.dir, pv.idx if pv else i, p.idm_lookback_bars) is not None
        higher = HTF_OF.get(tf_e)
        on_htf_kl = False
        if higher in self.books:
            on_htf_kl = any(abs(lv.price - entry) <= p.tol_overlap_frac * entry for lv in self.books[higher].active)
        if ladder == "CT" and p.ct_require_zone_kl and not on_htf_kl:                    # spec/05 A4 optional filter
            self._rej("ct_zone_not_on_kl"); return None
        flags = dict(bias["flags"], counter_trend=bool(bias.get("ct_flag", False)), ladder=ladder, inducement=idm, entry_on_htf_kl=on_htf_kl, a_plus_alignment=bias["a_plus_alignment"],
                     visible_target=True, story_grade=bias["grade"], model=model, align_score=int(bias.get("aligned_tfs", 0)))
        if p.target_mode != "nearest":
            flags["target_kind"] = tkind
        score = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}[bias["grade"]] + (2 if bias["a_plus_alignment"] else 0) \
            + (1 if idm else 0) + (1 if on_htf_kl else 0) + (1 if flags.get("overlap") else 0) \
            + (p.fresh_bonus if not flags.get("not_fresh") else 0) + 1 \
            - (p.ct_grade_penalty if ladder == "CT" else (1 if bias["counter_trend"] else 0))
        grade = "A+" if score >= p.grade_a_plus_min else "A" if score >= p.grade_a_min else "B"
        if ladder == "CT" and grade == "A+" and p.ct_max_grade == "A":
            grade = "A"
        self.n += 1
        o = Order(f"O{self.n}", m.id, self.pair, tf_e, m.dir, model, entry, stop, tgt, rr, self.mtf[tf_e].end[i],
                  zone, flags, grade, score, immediate, ladder=ladder, far=far)
        if self.trace is not None:
            self.trace.append(dict(ev="order", **(self._ctx or {}), order=o.id, entry=entry, stop=stop, target=tgt, rr=rr))
        if not immediate:
            pass                                            # engine replaces older pending zone (newest wins, 04 2.1.4)
        return o
