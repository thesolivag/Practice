"""Key levels A / V / open-close.  Spec: kk2/spec/02_levels.md."""
from dataclasses import dataclass, field
from typing import List, Optional

FRESH, USED, FLIPPED_FRESH, FLIPPED_USED = "FRESH", "USED", "FLIPPED_FRESH", "FLIPPED_USED"
FRESH_STATES = (FRESH, FLIPPED_FRESH)
SELL, BUY = "SELL", "BUY"


@dataclass
class Level:
    tf: str
    kind: str                 # A | V | OC_BEAR | OC_BULL        [02 r1.2]
    price: float              # single line, never a zone         [02 r1.1]
    form_idx: int
    t_form: object            # close time of 2nd candle
    role: str                 # SELL | BUY                        [02 2.6]
    origin: int               # +1 price came from ABOVE (support), -1 from BELOW (resistance)
    state: str = FRESH
    n_flips: int = 0
    n_taps: int = 0
    events: list = field(default_factory=list)   # (t_end, state)
    retired: bool = False

    @property
    def id(self):
        return f"{self.tf}:{self.form_idx}:{self.kind}"

    def state_at(self, t):
        """state as known just before time t (events with t_end <= t)."""
        s = FRESH
        for te, st in self.events:
            if te <= t:
                s = st
            else:
                break
        return s


def detect_pair(c1, c2, tf, idx, tol_frac, min_body=0.0, oc_tol_abs=0.0) -> Optional[Level]:
    """c = (o,h,l,c,end).  02 s2: anchor = c1.close (body junction), wicks ignored (2.1, P2).
    `oc_tol_abs` (price units, 0 = off): open-close pairs also pass when |c2.open - c1.close| <= oc_tol_abs (ATR-scaled, see Params.oc_gap_atr)."""
    d1 = int(c1[3] > c1[0]) - int(c1[3] < c1[0])
    d2 = int(c2[3] > c2[0]) - int(c2[3] < c2[0])
    if d1 == 0 or d2 == 0 or abs(c1[3] - c1[0]) <= min_body or abs(c2[3] - c2[0]) <= min_body:
        return None
    price = c1[3]
    if d1 > 0 and d2 < 0:
        kind, role, origin = "A", SELL, -1
    elif d1 < 0 and d2 > 0:
        kind, role, origin = "V", BUY, +1
    elif d1 < 0 and d2 < 0:
        kind, role, origin = "OC_BEAR", SELL, -1
        if abs(c2[0] - c1[3]) > max(tol_frac * price, oc_tol_abs):
            return None
    else:
        kind, role, origin = "OC_BULL", BUY, +1
        if abs(c2[0] - c1[3]) > max(tol_frac * price, oc_tol_abs):
            return None
    lv = Level(tf, kind, price, idx, c2[4], role, origin)
    lv.events.append((c2[4], FRESH))
    return lv


def detect_levels(bars, tf, tol_frac=1e-4, min_body=0.0):
    """bars: sequence of (o,h,l,c,end).  Every qualifying pair is a level (02 r2.3)."""
    out = []
    for i in range(1, len(bars)):
        lv = detect_pair(bars[i - 1], bars[i], tf, i, tol_frac, min_body)
        if lv:
            out.append(lv)
    return out


def tapped(lv: Level, h, l) -> bool:
    return h >= lv.price if lv.origin < 0 else l <= lv.price


def broke_through(lv: Level, c, buf=0.0) -> bool:
    """close-based (02 s3, settled S1)."""
    return c > lv.price + buf if lv.origin < 0 else c < lv.price - buf


class LevelBook:
    """Lifecycle of all levels of one TF, driven by closed bars of that TF (P5: own-TF closes)."""

    def __init__(self, tf, params):
        self.tf, self.p = tf, params
        self.prev = None
        self.i = -1
        self._tr = []                    # true ranges of the last 14 closed bars (ATR14, no lookahead)
        self.active: List[Level] = []
        self.all: List[Level] = []

    def on_bar(self, o, h, l, c, end):
        self.i += 1
        i = self.i
        keep = []
        for lv in self.active:           # strictly after t_form (levels formed on this bar are added below)
            ev_state = lv.state
            if lv.state in (FRESH, FLIPPED_FRESH) and tapped(lv, h, l):
                lv.state = USED if lv.state == FRESH else FLIPPED_USED
                lv.n_taps += 1
            if broke_through(lv, c, self.p.brk_buf):
                lv.role = BUY if lv.role == SELL else SELL
                lv.origin = -lv.origin
                lv.n_flips += 1
                lv.state = FLIPPED_FRESH
            if lv.state != ev_state or (lv.events and lv.events[-1][1] != lv.state):
                lv.events.append((end, lv.state))
            aged = self.tf not in ("M", "W") and i - lv.form_idx > self.p.level_max_age_bars
            if lv.n_flips > self.p.max_flips or aged:
                lv.retired = True
            else:
                keep.append(lv)
        self.active = keep
        cur = (o, h, l, c, end)
        if self.prev is not None:
            self._tr.append(max(h - l, abs(h - self.prev[3]), abs(l - self.prev[3])))
            self._tr = self._tr[-14:]
        oc_abs = self.p.oc_gap_atr * (sum(self._tr) / len(self._tr)) if (self.p.oc_gap_atr and len(self._tr) >= 14) else 0.0
        if self.prev is not None:
            lv = detect_pair(self.prev, cur, self.tf, i, self.p.tol_overlap_frac, self.p.min_body, oc_abs)
            if lv:
                self.active.append(lv)
                self.all.append(lv)
        self.prev = cur


def reaction_level(book: LevelBook, cand_start, h, l, c, side, t_form_before) -> Optional[tuple]:
    """5.1: credit the FRESH level (state judged BEFORE the tap candle) inside the wick that price traded into
    LAST (deepest).  side = SELL (price came up from below, closes back below) or BUY.  Returns (level, fresh_flag).
    Tie-break P6: deepest, then newest."""
    cands = []
    for lv in book.active:
        if lv.t_form > t_form_before:
            continue
        if side == SELL:
            if lv.origin < 0 and h >= lv.price and c < lv.price:
                cands.append(lv)
        else:
            if lv.origin > 0 and l <= lv.price and c > lv.price:
                cands.append(lv)
    if not cands:
        return None
    fresh = [x for x in cands if x.state_at(t_form_before) in FRESH_STATES]
    pool = fresh or cands
    key = (lambda x: (x.price, x.form_idx)) if side == SELL else (lambda x: (-x.price, x.form_idx))
    return max(pool, key=key), bool(fresh)


def overlap(a: Level, b: Level, tol_frac=1e-4) -> bool:
    """6: different TFs, same price within tolerance (P1)."""
    return a.tf != b.tf and abs(a.price - b.price) <= tol_frac * a.price


def overlap_groups(levels, tol_frac=1e-4):
    """Group levels by price proximity; depth = number of distinct TFs."""
    lv = sorted(levels, key=lambda x: x.price)
    groups, cur = [], []
    for x in lv:
        if cur and abs(x.price - cur[-1].price) > tol_frac * x.price:
            groups.append(cur); cur = []
        cur.append(x)
    if cur:
        groups.append(cur)
    return [(sum(x.price for x in g) / len(g), len({x.tf for x in g}), g) for g in groups]


def next_target(entry, side, books, structs, tol_frac=1e-4, use_overlap=True, exclude=None):
    """7.3: nearest un-swept target beyond entry.  side=+1 long.  Candidates: fresh levels (untapped), unswept swing
    liquidity (wick price) from `structs`.  If an overlap group (>=2 TFs, 6.4) lies between entry and T1, T1 is that.
    Single-candle liquidity is NOT used (7.7 optional)."""
    cands = []
    lvls = []

    def inside(x):                      # `exclude` = (lo, hi): price range already traded by the rejection candle
        return exclude is not None and exclude[0] <= x <= exclude[1]

    for b in books:
        for lv in b.active:
            if lv.state in FRESH_STATES and ((lv.price > entry) if side > 0 else (lv.price < entry)) and not inside(lv.price):
                cands.append(lv.price); lvls.append(lv)
    for s in structs:
        for p in s.unswept:
            if (side > 0 and p.kind == "H" and p.wick > entry) or (side < 0 and p.kind == "L" and p.wick < entry):
                if not inside(p.wick):
                    cands.append(p.wick)
    if not cands:
        return None
    t1 = min(cands) if side > 0 else max(cands)
    if use_overlap and lvls:
        for price, depth, _ in sorted(overlap_groups(lvls, tol_frac), key=lambda g: abs(g[0] - entry)):
            if depth >= 2 and ((entry < price < t1) if side > 0 else (t1 < price < entry)):
                return price
    return t1


def target_candidates(entry, side, books, structs, exclude=None):
    """ENGINE_ALIGNMENT (c): every candidate next_target() considers (fresh levels of `books`, un-swept swing wicks of `structs`) beyond the entry,
    nearest first.  next_target(...)[use_overlap=False] == target_candidates(...)[0]."""
    cands = set()

    def inside(x):
        return exclude is not None and exclude[0] <= x <= exclude[1]

    for b in books:
        for lv in b.active:
            if lv.state in FRESH_STATES and ((lv.price > entry) if side > 0 else (lv.price < entry)) and not inside(lv.price):
                cands.add(lv.price)
    for s in structs:
        for p in s.unswept:
            if (side > 0 and p.kind == "H" and p.wick > entry) or (side < 0 and p.kind == "L" and p.wick < entry):
                if not inside(p.wick):
                    cands.add(p.wick)
    return sorted(cands, key=lambda x: abs(x - entry))
