"""Market structure on the LINE chart (closes).  Spec: kk2/spec/01_structure.md.

Wicks are used only for sweeps / taps / liquidity [S1].  All logic is causal: a pivot is confirmed only after
k later closes (SW1); a break is a strict close beyond a confirmed swing (sec 3).
"""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Pivot:
    idx: int
    kind: str            # 'H' (A-shape) or 'L' (V-shape)
    price: float         # close of pivot bar (SW3 / S1)
    wick: float          # bar high (H) / low (L): liquidity price
    confirm_idx: int
    t_end: object = None
    broken: bool = False


@dataclass
class Break:
    tf: str
    dir: int             # +1 up / -1 down
    level: float
    level_idx: int
    idx: int
    t_end: object
    kind: str            # BOS (same direction as before / first) or BMS (flip)  [spec/01 s3]


def pivots_from_closes(closes, k=1, collapse=True) -> List[Pivot]:
    """SW1 + SW2.  Only confirmed pivots (idx <= n-1-k) are returned.  Ties: earliest bar is the pivot."""
    n = len(closes)
    raw = []
    for i in range(k, n - k):
        c = closes[i]
        if all(c > closes[i - j] and c >= closes[i + j] for j in range(1, k + 1)):
            raw.append(Pivot(i, "H", c, c, i + k))
        elif all(c < closes[i - j] and c <= closes[i + j] for j in range(1, k + 1)):
            raw.append(Pivot(i, "L", c, c, i + k))
    return _collapse(raw) if collapse else raw


def pivots_before(closes, end, k=1, win=300):
    """pivots_from_closes(closes[:end], k) restricted to the last `win` closes (perf; indices are absolute).  Same result unless an
    alternation run of same-kind pivots straddles the window edge (win >> max_lookback makes that irrelevant)."""
    lo = max(0, end - win)
    pv = pivots_from_closes(closes[lo:end], k)
    if lo:
        for p in pv:
            p.idx += lo
            p.confirm_idx += lo
    return pv


def _collapse(raw):
    """SW2 alternation: two highs in a row keep the higher (earliest on tie); two lows keep the lower."""
    out = []
    for p in raw:
        if out and out[-1].kind == p.kind:
            last = out[-1]
            if (p.kind == "H" and p.price > last.price) or (p.kind == "L" and p.price < last.price):
                out[-1] = p
        else:
            out.append(p)
    return out


def label_pivots(pivots):
    """HH/HL/LH/LL by comparing with previous pivot of same type (SW2 labels)."""
    last = {}
    labels = []
    for p in pivots:
        prev = last.get(p.kind)
        if prev is None:
            labels.append(None)
        elif p.kind == "H":
            labels.append("HH" if p.price > prev.price else "LH")
        else:
            labels.append("HL" if p.price > prev.price else "LL")
        last[p.kind] = p
    return labels


class LineStructure:
    """Incremental structure for one TF.  `update` takes one CLOSED bar."""

    def __init__(self, tf, k=1, eps=0.0, protected=False):
        self.tf, self.k, self.eps = tf, k, eps
        self.protected = protected         # CHANGES.md C7: direction flips only when the protected swing is closed through
        self.prot = None                   # protected swing price of the current direction (low for UP, high for DOWN)
        self.o, self.h, self.l, self.c, self.end = [], [], [], [], []
        self.raw: List[Pivot] = []
        self.pivots: List[Pivot] = []      # collapsed (alternating)
        self.unswept: List[Pivot] = []     # raw pivots whose wick has not been traded through
        self.breaks: List[Break] = []
        self.direction = 0                 # MR1: direction of most recent confirmed close-break

    def update(self, o, h, l, c, end=None) -> List[Break]:
        i = len(self.c)
        new_breaks = []
        # 1. break test against pivots confirmed BEFORE this bar (sec 3, strict, close-based)
        hi = self._last(self.pivots, "H")
        lo = self._last(self.pivots, "L")
        if hi is not None and not hi.broken and c > hi.price + self.eps:
            hi.broken = True
            new_breaks.append(self._brk(+1, hi, i, end))
        if lo is not None and not lo.broken and c < lo.price - self.eps:
            lo.broken = True
            new_breaks.append(self._brk(-1, lo, i, end))
        # 2. sweep bookkeeping of unswept liquidity (wicks)
        self.unswept = [p for p in self.unswept if not ((p.kind == "H" and h >= p.wick) or (p.kind == "L" and l <= p.wick))]
        self.o.append(o); self.h.append(h); self.l.append(l); self.c.append(c); self.end.append(end)
        # 3. confirm pivot at j = i-k
        j = i - self.k
        if j >= self.k:
            cl = self.c
            cj = cl[j]
            kind = None
            if all(cj > cl[j - m] and cj >= cl[j + m] for m in range(1, self.k + 1)):
                kind = "H"
            elif all(cj < cl[j - m] and cj <= cl[j + m] for m in range(1, self.k + 1)):
                kind = "L"
            if kind:
                wick = self.h[j] if kind == "H" else self.l[j]
                p = Pivot(j, kind, cj, wick, i, self.end[j])
                self.raw.append(p)
                self.pivots = _collapse_inc(self.pivots, p)
                later = self.h[j + 1:] if kind == "H" else self.l[j + 1:]
                swept = (max(later) >= wick) if kind == "H" else (min(later) <= wick)
                if not swept:
                    self.unswept.append(p)
        if new_breaks:
            if not self.protected:
                self.direction = new_breaks[-1].dir
            else:
                for b in new_breaks:
                    opp = lo if b.dir > 0 else hi          # most recent opposite-type pivot at the time of the break = the swing that launched this leg
                    if self.direction in (0, b.dir):
                        self.direction = b.dir
                        self.prot = opp.price if opp is not None else self.prot
                    elif self.prot is None or (b.dir < 0 and c < self.prot - self.eps) or (b.dir > 0 and c > self.prot + self.eps):
                        self.direction = b.dir             # protected swing closed through: structural flip (BMS)
                        self.prot = opp.price if opp is not None else None
                    else:
                        b.kind = "CHOCH"                   # minor opposite break inside the leg: direction unchanged
        return new_breaks

    @staticmethod
    def _last(pivots, kind):
        for p in reversed(pivots):
            if p.kind == kind:
                return p
        return None

    def last(self, kind):
        return self._last(self.pivots, kind)

    def _brk(self, d, piv, i, end):
        kind = "BOS" if self.direction in (0, d) else "BMS"
        b = Break(self.tf, d, piv.price, piv.idx, i, end, kind)
        self.breaks.append(b)
        return b

    def trend(self):
        """UP if last two highs/lows are HH+HL, DOWN if LH+LL else RANGE (sec 1)."""
        hs = [p for p in self.pivots if p.kind == "H"][-2:]
        ls = [p for p in self.pivots if p.kind == "L"][-2:]
        if len(hs) < 2 or len(ls) < 2:
            return "RANGE"
        if hs[1].price > hs[0].price and ls[1].price > ls[0].price:
            return "UP"
        if hs[1].price < hs[0].price and ls[1].price < ls[0].price:
            return "DOWN"
        return "RANGE"


def _collapse_inc(pivots, p):
    out = pivots                      # in place (O(1) amortised)
    if out and out[-1].kind == p.kind:
        last = out[-1]
        if (p.kind == "H" and p.price > last.price) or (p.kind == "L" and p.price < last.price):
            out[-1] = p
    else:
        out.append(p)
    return out


def current_range(struct: LineStructure):
    """RG1: bull range [last HL, last HH after it]; bear mirrored.  None if direction unknown."""
    if struct.direction == 0:
        return None
    hi = struct.last("H"); lo = struct.last("L")
    if hi is None or lo is None:
        return None
    return {"lo": lo.price, "hi": hi.price, "bull": struct.direction > 0}


def structure_lost(rng, close) -> bool:
    """RG2: bull structure lost only by a CLOSE below HL (wick = sweep)."""
    if rng is None:
        return False
    return close < rng["lo"] if rng["bull"] else close > rng["hi"]


# ---- sweeps (sec 5) -------------------------------------------------------------------------------------------
def sweep_high(bar_h, bar_c, level) -> bool:
    return bar_h > level and bar_c <= level


def sweep_low(bar_l, bar_c, level) -> bool:
    return bar_l < level and bar_c >= level


def sweep_resolved(highs, closes, start, level, side, n=1) -> Optional[str]:
    """Wick through `level` at bar `start`, resolved within n bars: 'sweep' if close returns inside else 'structural'."""
    h = highs[start]
    if side == "high" and not h > level:
        return None
    if side == "low" and not highs[start] < level:   # for 'low' pass the lows array as `highs`
        return None
    for m in range(start, min(start + n, len(closes))):
        if (side == "high" and closes[m] <= level) or (side == "low" and closes[m] >= level):
            return "sweep"
    return "structural"


# ---- HTF-tap-qualified breakout reference (sec 4) ------------------------------------------------------------
def breakout_reference(closes, highs, lows, tap_idx, direction, k=1, k_price=None, k_support=None, max_lookback=60):
    """R = last swing HIGH (BUY, direction=+1) / LOW (SELL) on the lower-TF line series confirmed strictly before
    `tap_idx` (first lower-TF bar touching the HTF level).  Same-candle rule: if the R bar itself touches K the
    break is only a CHoCH -> R2 = next earlier same-type pivot.  Returns dict or None."""
    pv = pivots_before(closes, tap_idx, k)
    want = "H" if direction > 0 else "L"
    cand = [p for p in pv if p.kind == want and p.idx >= tap_idx - max_lookback]
    if not cand:
        return None

    def touches(p):
        if k_price is None:
            return False
        return (lows[p.idx] <= k_price) if k_support else (highs[p.idx] >= k_price)

    R = cand[-1]
    same = touches(R)
    R2 = None
    if same:
        for p in reversed(cand[:-1]):
            R2 = p
            if not touches(p):
                break
    return {"R": R, "same_candle": same, "R2": R2}


# ---- inducement (sec 5) -------------------------------------------------------------------------------------
def find_inducement(struct: LineStructure, direction, upto_idx, lookback=20):
    """Most recent minor pivot of the counter type (buy: a low) before upto_idx, swept by a later wick
    before upto_idx.  Returns the pivot or None (grade only, never a gate)."""
    want = "L" if direction > 0 else "H"
    for p in reversed(struct.raw):
        if p.kind != want or p.idx >= upto_idx or p.idx < upto_idx - lookback:
            continue
        seg = range(p.idx + 1, upto_idx + 1)
        for m in seg:
            if m >= len(struct.h):
                break
            if (want == "L" and struct.l[m] < p.wick) or (want == "H" and struct.h[m] > p.wick):
                return p
        return None
    return None


# ---- alignment (sec 7) --------------------------------------------------------------------------------------
def alignment(dirs: dict, stack):
    """aligned(dir): all TFs in stack share a non-zero direction.  Returns (dir|None, score, a_plus)."""
    vals = [dirs.get(tf, 0) for tf in stack]
    for d in (1, -1):
        if all(v == d for v in vals):
            return d, len(vals), True
    pos = sum(1 for v in vals if v > 0)
    neg = sum(1 for v in vals if v < 0)
    return None, max(pos, neg), False
