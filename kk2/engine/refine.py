"""ENGINE_M15 `ltf_refine` (default OFF): 15m/30m entry refinement inside a 4H/2H zone, as Kevin does it in reviews and live trades
(not the taught base model, which enters on the 4H/2H zone itself; kk2/telegram/ENGINE_M15.md).

A 4H/2H CM order (spec/04 s2.1) is not placed.  Its zone [far wick .. near body edge] is ARMED instead.  While the storyline stays CONFIRMED:
  - tap: an LTF bar trades into the near edge;
  - 30m: a 30m close-break in the trade direction whose V-shape origin (the last pivot of the counter type before the broken level, as in
    the 4H CM model) has its wick inside the zone and formed after the zone was armed -> a 30m CM limit at the origin body's near edge,
    stop beyond the origin wick (+ buffer / floor / cap as everywhere), target = the 4H/2H order's target, min_rr unchanged;
  - 15m: only when no 30m V-shape formed inside the zone since arming ('no V-shape on 30m -> drop to 15m'), the same on 15m, and a 15m
    inducement (minor counter pivot swept before the origin, structure.find_inducement) is required ('inducement required on 15m').
  - the armed zone dies when the story leaves CONFIRMED, when the 4H/2H target is tagged before the tap (04 s2.1.5), when an LTF bar
    closes beyond the far wick (zone broken), or when a newer zone of the same story / TF / ladder replaces it (newest zone wins).
Every 30m/15m order goes through the engine's normal pending / fill / limits / exit logic.  Counters land in result.rejects as ltf_*.
"""
from .entry import Order, pip_size, stop_rules, stop_cap_pips, ct_stop_cap_pips, zone_used_before_break
from .structure import find_inducement
from .story import CONFIRMED

ARM_TFS = ("4H", "2H")


class LTFRefiner:
    def __init__(self, engine):
        self.e = engine
        self.armed = []

    def _cnt(self, k):
        r = self.e.entry.rejects
        r[k] = r.get(k, 0) + 1

    # ------------------------------------------------------------------ arming
    def intercept(self, o):
        if o.tf_e not in ARM_TFS or o.immediate or o.model != "CM":
            return False
        key = (o.story_id, o.tf_e, o.ladder)
        for a in self.armed:
            if a["key"] == key:
                a["dead"] = True
        self.armed = [a for a in self.armed if not a["dead"]]
        self.armed.append(dict(key=key, o=o, near=o.entry, far=o.far, t0=o.created_end, tapped=False, dead=False))
        self._cnt("ltf_armed")
        return True

    # ------------------------------------------------------------------ per LTF close (30m before 15m at equal time)
    def on_ltf_close(self, tf, i, n):
        if not self.armed:
            return
        e = self.e
        bars = e.mtf[tf]
        h, l, c = bars.h[i], bars.l[i], bars.c[i]
        for a in self.armed:
            if a["dead"]:
                continue
            o = a["o"]
            m = e._machine(o.story_id)
            if m is None or m.state != CONFIRMED:
                a["dead"] = True; self._cnt("ltf_dead_story"); continue
            long = o.dir > 0
            if not a["tapped"]:
                if (long and h >= o.target) or (not long and l <= o.target):
                    a["dead"] = True; self._cnt("ltf_dead_target_first"); continue
                if (long and l <= a["near"]) or (not long and h >= a["near"]):
                    a["tapped"] = True
                    self._cnt("ltf_tapped")
            if a["tapped"] and ((long and c < a["far"]) or (not long and c > a["far"])):
                a["dead"] = True; self._cnt("ltf_dead_zone_broken"); continue
            if a["tapped"]:
                self._try(a, tf, i, n)
        self.armed = [a for a in self.armed if not a["dead"]]

    def _v_in_zone(self, a, tf, pv):
        bars = self.e.mtf[tf]
        long = a["o"].dir > 0
        w = bars.l[pv.idx] if long else bars.h[pv.idx]
        lo, hi = (a["far"], a["near"]) if long else (a["near"], a["far"])
        return lo <= w <= hi and bars.start[pv.idx] >= a["t0"]

    def _v30_since_arm(self, a):
        s = self.e.structs["30m"]
        want = "L" if a["o"].dir > 0 else "H"
        for pv in reversed(s.pivots):
            if self.e.mtf["30m"].start[pv.idx] < a["t0"]:
                break
            if pv.kind == want and self._v_in_zone(a, "30m", pv):
                return True
        return False

    def _try(self, a, tf, i, n):
        e, p, o = self.e, self.e.p, a["o"]
        s = e.structs[tf]
        brk = None
        for b in reversed(s.breaks):
            if b.idx < i:
                break
            if b.idx == i and b.dir == o.dir:
                brk = b
        if brk is None:
            return
        if tf == "15m" and self._v30_since_arm(a):
            return                                            # a 30m V-shape exists: the 15m is not used
        want = "L" if o.dir > 0 else "H"
        src = [q for q in s.pivots if q.idx == brk.level_idx]
        pool = s.pivots if src else s.raw
        origin = [q for q in pool if q.kind == want and q.idx < brk.level_idx]
        if not origin:
            return
        pv = origin[-1]
        if not self._v_in_zone(a, tf, pv):
            self._cnt(f"ltf_{tf}_origin_outside_zone"); return
        bars = e.mtf[tf]
        long = o.dir > 0
        body_lo, body_hi = min(bars.o[pv.idx], bars.c[pv.idx]), max(bars.o[pv.idx], bars.c[pv.idx])
        near = body_hi if long else body_lo
        far = bars.l[pv.idx] if long else bars.h[pv.idx]
        if zone_used_before_break(bars.l, bars.h, pv.idx, i, near, long):
            self._cnt(f"ltf_{tf}_zone_used"); return
        idm = find_inducement(s, o.dir, pv.idx, p.idm_lookback_bars) is not None
        if tf == "15m" and p.ltf_require_idm_15m and not idm:
            self._cnt("ltf_15m_no_inducement"); return
        pip = pip_size(e.pair)
        buf_pips, floor_pips = stop_rules(e.pair, p)
        stop = far - buf_pips * pip if long else far + buf_pips * pip
        if floor_pips > 0 and abs(near - stop) < floor_pips * pip:
            stop = near - floor_pips * pip if long else near + floor_pips * pip
        risk = abs(near - stop)
        cap = ct_stop_cap_pips(e.pair, p, tf) if o.ladder == "CT" else stop_cap_pips(e.pair, p, tf)
        if risk / pip > cap:
            self._cnt(f"ltf_{tf}_stop_cap"); return
        if (long and o.target <= near) or (not long and o.target >= near):
            return
        rr = abs(o.target - near) / risk
        if rr < (p.ct_min_rr if o.ladder == "CT" else p.min_rr):
            self._cnt(f"ltf_{tf}_min_rr"); return
        e.entry.n += 1
        flags = dict(o.flags, inducement=idm, refined_from=o.tf_e, htf_entry=float(o.entry), htf_stop=float(o.stop), ltf_far=float(far))
        o2 = Order(f"O{e.entry.n}", o.story_id, e.pair, tf, o.dir, "CM", near, stop, o.target, rr, bars.end[i], (body_lo, body_hi),
                   flags, o.grade, o.score, False, ladder=o.ladder, far=far)
        self._cnt(f"ltf_{tf}_order")
        e._place(o2, n)
