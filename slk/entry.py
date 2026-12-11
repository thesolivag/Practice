"""Entry models (stage 2) after a CONFIRMED story. STRATEGY §3. Two models, row key `model`:

continuation (Kevin's "A series"), sell (a buy is the mirror image), on the entry timeframe, after the
story's external breakout:
  c1 bull + c2 bear  -> A-shape; thin line at the shared body price (c1 close)
  c3                 -> wick pokes up to the line (within tolerance) and the body closes back below it
  breakout           -> c4 OR ANY LATER candle, at most `breakout_max_bars` candles after c3: the first
                        impulsive bear candle closing below the lows of c1..(breakout-1) (internal BOS).
                        A candle closing back above the line before that kills the pattern.
  entry              -> sell limit at the line (retest); stop above the level zone = highest wick c1..(breakout-1)
                        + buffer ("cover the invalidation zone"); if that is wider than max_stop_pips, above the
                        rejection wick c3..(breakout-1) + buffer ("zone too big: stop on the rejecting candle")
  TP1                -> nearest unbroken entry-TF swing low between tp1_min_rr and tp1_max_rr R (else tp1_min_rr R)
  TP2                -> the story target

qmr = Quasimodo Reversal (Kevin's "B series"; Whisper heard "QMRO"), sell:
  on the entry TF close line: shoulder (swing high) -> neck (swing low) -> head (higher close than the
  shoulder = liquidity sweep) -> a body close below the neck. QMR zone = neck..shoulder (thin lines).
  No blind limit: price must come back into the zone and react, then a breakout on the trigger TF
  (`qmr_trigger_tf`, H1 under H4) = the continuation pattern above whose rejection reached the zone.
  Entry = retest of that trigger-TF line. Stop above the head (+ buffer) if that fits `max_stop_pips`,
  else above the trigger pattern's rejection wick (notes_entry §3: big zone -> stop on the rejecting candle).

Ranking: the most recent qualifying level replaces an older pending one, except that a pending QMR is
not replaced by a newer continuation level (QMR with rejection > breakout level with rejection). A pending
level that is not retested within `retest_bars` bars is MISSED (no chasing). Entries are taken on the
first entry TF of the ladder that has any qualifying setup (D story: H4 -> H2 -> H1).

Public:
  find_entries(pair, h1, stories, cfg)    -> one entry dict per story (status TRIGGERED/PENDING/MISSED/NO_SETUP/SKIPPED)
  simulate(entry, h1_bars, cfg)           -> TP1 / TP2 results in R on H1 bars (backtest)
  paper_track(row, closed_h1, cfg)        -> live paper outcome of a filled entry (same rules as simulate)
"""
import numpy as np
import pandas as pd

from .candles import nominal_end, resample, market_function, UTC_MARKET
from .story import DEFAULT as STORY_DEFAULT, STORIES, pip
from .structure import pivots

ENTRY_TFS = {"D": ("H4", "H2"), "W": ("D", "H4"), "M": ("W", "D")}

DEFAULT = {
    "tap_tol_pips": 1.0,       # c3 wick within this distance of the line counts as a touch (same as story)
    "impulse_mult": 1.0,       # breakout body >= this x average body of the previous `impulse_lookback` bars
    "impulse_lookback": 10,
    "stop_buffer_pips": 1.0,   # stop = zone extreme (c1 .. breakout-1) + buffer, else rejection extreme (c3 ..)
    "stop_at": "zone",         # zone: Kevin's default stop beyond the invalidation zone, rejection candle only when
                               # the zone is wider than max_stop_pips [T e3@247-385, q1@1497-1660];
                               # rejection: the pre-2026-10-14 rule (always the c3.. wick; golden tests only)
    "story_end": True,         # no new entry after the story's own end_time (flip #29 / invalidation / target)
    "breakout_max_bars": 0,    # 0 = no limit (Kevin gives none): any later candle, until a close back through the line
    "max_stop_pips": 20.0,     # wider stop = pattern does not qualify (JPY pairs: same number of pips)
    "min_stop_pips": 0.0,      # 0 = off. A tighter stop is widened to this many pips from the entry. Kevin's stops
                               # seen: 8-21 pips [STRATEGY "Stop loss"]; the bot's went down to 0.2 and 60% of the
                               # <=5-pip ones stopped out in the fill hour (REVIEW "Stop size")
    "avoid_pairs": ["AUDNZD", "NZDCHF"],  # wide spread
    "retest_bars": 12,         # entry-TF bars after the breakout to wait for the retest, then MISSED
    "skip_first": True,        # no pattern formed at or before the top of the first retracement after the breakout
    "pivot": 2,                # close-line pivot order used for the first retracement and TP1 swing levels
    "tp1_min_rr": 1.5,
    "tp1_max_rr": 3.0,         # a swing level further than this is not TP1; TP1 falls back to tp1_min_rr R
    "min_rr_tp2": 1.0,         # story target must give at least this R from the entry
    "max_story_bars": None,    # origin bars after confirmation to look for entries (None = story max_hold)
    "max_trade_bars": 60,
    "spread_pips": 0.0,        # backtest cost: candles are BID; a BUY fills / a SELL stops or takes profit at ASK =
                               # bid + spread. 0 = bid-only simulation (optimistic); REVIEW "Entry diagnosis" uses 1.0      # entry-TF bars a trade is held before it is closed at market
    "entry_models": ["continuation", "qmr"],
    "qmr_max_bars": 30,
    "qmr_entry": "trigger",    # trigger = wait in the zone for a trigger-TF (H1) Model-A pattern, limit at its line
                               # [T entry-4@830-1905]; neck = limit at the QM neck as soon as the QM exists
                               # (Kevin's EURAUD 17-18 Feb 2026, weekly-recap@1140-1360)
    "qmr_stop_pips": 18.0,     # neck mode: stop when the head is further than max_stop_pips ("15 to 20 pips plus",
                               # weekly-recap@1340; his EURAUD/GBPAUD stops 18.7 / 18.5 pips)        # OUR CHOICE: QM-TF bars after the neck break for the zone reaction + trigger
    "alignment": "d_h4",       # setting entry_alignment: continuation entries only when D and H4 are in line (the
                               # CONFIRMED story = "daily reject daily" + the last H4 structural break the same way);
                               # w_d_h4 = also the last W structural break; off = no check
}
ALIGN_TFS = {"off": (), "d_h4": ("H4",), "w_d_h4": ("W", "H4")}
MODELS = ("continuation", "qmr")
# OUR CHOICE beyond Kevin's H4 -> 1H: QM on TF -> trigger TF (one or two steps lower)
QMR_TRIGGER_TF = {"H1": "H1", "H2": "H1", "H4": "H1", "D": "H4", "W": "D"}

TF_HOURS = {"H1": 1, "H2": 2, "H4": 4, "D": 24, "W": 120, "M": 520}


def _t(s):
    return np.datetime64(str(s)[:16].replace(" ", "T"), "ns")


def _s(t):
    return str(pd.Timestamp(t))[:16]


def _arrays(bars):
    d = {k: bars[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close")}
    for k in ("start", "end"):  # naive UTC datetime64 for fast searchsorted
        t = pd.to_datetime(bars[k])
        d[k] = (t.dt.tz_convert(None) if t.dt.tz is not None else t).to_numpy(dtype="datetime64[ns]")
    return d


def _third_candle_rejections(B, sell, tol):
    """Index of the first candle for each completed three-candle rejection."""
    o, h, l, c = B["open"], B["high"], B["low"], B["close"]
    i = np.arange(max(0, len(c) - 2))
    i1, i2 = i + 1, i + 2
    lvl = c[i]
    if sell:
        ok = (c[i] > o[i]) & (c[i1] < o[i1])                                  # A-shape
        ok &= (h[i2] >= lvl - tol) & (c[i2] < lvl) & (h[i2] > np.maximum(o[i2], c[i2]))  # c3 wick rejection
    else:
        ok = (c[i] < o[i]) & (c[i1] > o[i1])                                  # V-shape
        ok &= (l[i2] <= lvl + tol) & (c[i2] > lvl) & (l[i2] < np.minimum(o[i2], c[i2]))
    return np.flatnonzero(ok)


def patterns(B, sell, cfg, P):
    """All continuation patterns on bar arrays B. List of dicts: c1 index, line, c3x (rejection extreme
    c3..breakout-1), zx (level-zone extreme c1..breakout-1; both for the stop), bo (breakout bar index, c4 or
    later)."""
    o, h, l, c = B["open"], B["high"], B["low"], B["close"]
    n = len(c)
    if n < 4:
        return []
    tol = cfg["tap_tol_pips"] * P
    body = np.abs(c - o)
    lb = cfg["impulse_lookback"]
    avg = pd.Series(body).rolling(lb, min_periods=3).mean().shift(1).to_numpy()  # avg before each bar
    imp = np.nan_to_num(body >= cfg["impulse_mult"] * avg, nan=False).astype(bool)
    maxb = int(cfg.get("breakout_max_bars", 0) or 0)
    maxb = n if maxb <= 0 else maxb  # 0 = no limit
    # Research can require a close through close-line structure while keeping
    # rejection and stop calculations on actual wick extremes.
    structure = c if cfg.get("continuation_break_on_close_line", False) else (l if sell else h)
    out = []
    for k in _third_candle_rejections(B, sell, tol):
        line, c3 = float(c[k]), int(k) + 2
        if c3 == n - 1:
            break
        ext = h[c3] if sell else l[c3]
        zx = h[k:c3 + 1].max() if sell else l[k:c3 + 1].min()
        inner = structure[k:c3 + 1].min() if sell else structure[k:c3 + 1].max()
        for j in range(c3 + 1, min(c3 + maxb, n - 1) + 1):
            brk = (c[j] < o[j] and c[j] < inner) if sell else (c[j] > o[j] and c[j] > inner)
            if brk and imp[j]:
                out.append({"c1": int(k), "line": line, "c3x": float(ext), "zx": float(max(zx, ext) if sell else min(zx, ext)),
                            "bo": j})
                break
            if (c[j] > line) if sell else (c[j] < line):
                break  # closed back through the line before the breakout: not a rejection level
            ext = max(ext, h[j]) if sell else min(ext, l[j])
            inner = min(inner, structure[j]) if sell else max(inner, structure[j])
    return out


def break_retest_patterns(B, sell, cfg, P):
    """Break-and-retest levels (the KK entry as the trader teaches it): a third-candle rejection level of the
    OPPOSITE shape that price later breaks on a close, retested from the other side.
      SELL: V-shape (c1 bear, c2 bull, c3 wick down to the line and close back above) = buy level; a later candle
            CLOSES below the line (line chart) = break; sell limit at the line (retest from below).
      BUY:  A-shape broken by a close above its line; buy limit at the line (retest from above).
    Only the first close through a line is its break. Stop side: zx = the level zone beyond the line
    (c1..c3 wicks on the stop side), c3x = the breaking candle's wick on the stop side (fallback when the zone
    is wider than max_stop_pips). Same keys as patterns(): c1, line, c3x, zx, bo."""
    o, h, l, c = B["open"], B["high"], B["low"], B["close"]
    n = len(c)
    if n < 4:
        return []
    tol = cfg["tap_tol_pips"] * P
    age = cfg.get("break_retest_max_bars")  # None = any age; else the break must close within this many bars of c3
    out = []
    for k in _third_candle_rejections(B, not sell, tol):  # opposite shape: V for a sell, A for a buy
        line, c3 = float(c[k]), int(k) + 2
        after = c[c3 + 1:] if age is None else c[c3 + 1:c3 + 1 + int(age)]
        crossed = np.flatnonzero(after < line if sell else after > line)
        if not len(crossed):
            continue
        j = c3 + 1 + int(crossed[0])
        zone = float(h[k:c3 + 1].max() if sell else l[k:c3 + 1].min())
        wick = float(h[j] if sell else l[j])
        out.append({"c1": int(k), "line": line, "c3x": wick,
                    "zx": max(zone, wick) if sell else min(zone, wick), "bo": j})
    out.sort(key=lambda p: p["bo"])
    return out


def qm_structures(B, piv, sell, max_bars):
    """Quasimodo structures on bar arrays B from close-line pivots (sell; buy mirrored): consecutive pivots
    shoulder H -> neck L -> head H with head close > shoulder close, then the first body close below the neck
    within `max_bars` bars of the head and before any close above the head. Returns dicts with indexes and
    prices; head_x = highest wick neck..break (stop side)."""
    c, h, l = B["close"], B["high"], B["low"]
    n = len(c)
    out = []
    a_k, b_k = ("H", "L") if sell else ("L", "H")
    for a, b, d in zip(piv, piv[1:], piv[2:]):
        if (a[1], b[1], d[1]) != (a_k, b_k, a_k):
            continue
        sh, nk, hd = a[2], b[2], d[2]
        if not ((hd > sh > nk) if sell else (hd < sh < nk)):
            continue
        brk = None
        for j in range(d[0] + 1, min(d[0] + max_bars, n - 1) + 1):
            if (c[j] > hd) if sell else (c[j] < hd):
                break
            if (c[j] < nk) if sell else (c[j] > nk):
                brk = j
                break
        if brk is None:
            continue
        hx = h[b[0]:brk + 1].max() if sell else l[b[0]:brk + 1].min()
        out.append({"shoulder_i": a[0], "neck_i": b[0], "head_i": d[0], "brk": brk, "shoulder": float(sh),
                    "neck": float(nk), "head": float(hd), "head_x": float(hx)})
    return out


def qm_known(q, pivot):
    """QM-TF bar index at whose close the QM exists: the neck break has closed AND the head pivot is confirmed
    (close-line pivots of order `pivot` are known `pivot` bars after the head). Before 2026-10-14 the break bar
    alone was used: a break right after the head let trigger patterns form before the head was known."""
    return max(q["brk"], q["head_i"] + pivot)


class _Pair:
    """Per-pair cache of resampled bars, pivots and patterns."""

    def __init__(self, pair, h1, cfg):
        self.pair, self.cfg, self.P = pair, cfg, pip(pair)
        self.h1 = _arrays(resample(h1, "H1"))
        self._bars, self._piv, self._pat, self._qm, self._brk = {}, {}, {}, {}, {}
        self.h1df = h1

    def bars(self, tf):
        if tf not in self._bars:
            bars = resample(self.h1df, tf)
            if self.cfg.get("ranked_entry_selection", False) and tf in ("H2", "H4") and len(bars):
                from .candles import _key

                hours = int(tf[1:])
                counts = pd.Series(_key(self.h1df.index.drop_duplicates(), tf)).value_counts()
                keys = _key(pd.DatetimeIndex(bars["start"]), tf)
                spans = bars["end"] - bars["start"]
                complete = (counts.reindex(keys).to_numpy() == hours) & (spans == pd.Timedelta(hours=hours))
                bars = bars.loc[complete]
            self._bars[tf] = _arrays(bars)
        return self._bars[tf]

    def piv(self, tf):
        if tf not in self._piv:
            self._piv[tf] = pivots(self.bars(tf)["close"], self.cfg["pivot"])
        return self._piv[tf]

    def pats(self, tf, sell):
        if (tf, sell) not in self._pat:
            build = break_retest_patterns if self.cfg.get("break_retest_entries", False) else patterns
            self._pat[(tf, sell)] = build(self.bars(tf), sell, self.cfg, self.P)
        return self._pat[(tf, sell)]

    def last_break(self, tf, t):
        """Direction ('up' / 'down' / None) of the last structural break (STRATEGY §1: a close beyond the last
        close-line swing, story swing_pivot) on tf known at time t (that bar closed by t)."""
        if tf not in self._brk:
            from .story import _breaks, _structure  # noqa: PLC0415 (story imports nothing from entry)
            B = self.bars(tf)
            end = B["end"].copy()
            if tf in ("D", "W", "M") and len(end):  # a still-forming last bar is not closed (live data)
                end[-1] = max(end[-1], np.datetime64(nominal_end(pd.Timestamp(B["start"][-1], tz="UTC"), tf)
                                                     .tz_convert(None), "ns"))
            elif len(end):  # H4/H2 too: live h1 ends inside a forming H4 (only the H1 hour is closed)
                end[-1] = max(end[-1], B["start"][-1] + np.timedelta64(int(tf[1:]), "h"))
            c = B["close"]
            br = _breaks(_structure({"close": c}, self.cfg["story_cfg"], tf))  # trend swings (trend_mode)
            self._brk[tf] = (np.array([end[i] for i, _, _ in br], dtype="datetime64[ns]"), [u for _, u, _ in br])
        when, ups = self._brk[tf]
        j = int(np.searchsorted(when, t, "right")) - 1
        return None if j < 0 else ("up" if ups[j] else "down")

    def aligned(self, sell, t, mode):
        """entry_alignment: the story itself is the confirmed origin-TF bias (D reject D); d_h4 adds the last H4
        structural break in the story direction [T entry-4@1670-1690, entry3@696-818], w_d_h4 also the last W
        break [T weekly-recap@151-282, story-line@304-322]. Checked at time t (the pattern's breakout close)."""
        want = "down" if sell else "up"
        return all(self.last_break(tf, t) == want for tf in ALIGN_TFS.get(mode or "off", ()))

    def qms(self, tf, sell):
        if (tf, sell) not in self._qm:
            self._qm[(tf, sell)] = qm_structures(self.bars(tf), self.piv(tf), sell, self.cfg["qmr_max_bars"])
        return self._qm[(tf, sell)]


def _stop(p, sell, cfg, P):
    """Continuation stop for pattern p: beyond the level zone (c1..breakout-1 wicks) + buffer; if that is wider than
    max_stop_pips from the line, beyond the rejection wick (c3..breakout-1) + buffer [T e3@247-385 "if the zone is
    too big you use this candle ... as a rejection; if the zone is not big then you use this one, because this is
    the invalidation point"; q1@1497-1660 "the safest is placing them at the invalidation zone"]."""
    buf = (1 if sell else -1) * cfg["stop_buffer_pips"] * P
    rej = p["c3x"] + buf
    if cfg.get("stop_at", "zone") == "rejection":
        return rej, "rejection"
    zone = p["zx"] + buf
    if abs(zone - p["line"]) / P <= cfg["max_stop_pips"] + 1e-9:
        return zone, "zone"
    return rej, "rejection"


def _story_end(px, story, sell, t_conf, scfg, cfg):
    """Time after which no new entry is taken: target touched, origin close back through the level, max bars, or
    the story's own end_time (slk.story: flip #29 / invalidation / target, known when it happened)."""
    otf = STORIES[story["story"]][0]
    O = px.bars(otf)
    k0 = int(np.searchsorted(O["end"], t_conf, "right"))  # first origin bar still open at confirmation
    if k0 >= len(O["close"]) and not cfg.get("causal_open_horizon"):
        return px.h1["end"][-1]
    nmax = cfg["max_story_bars"] or scfg["max_hold"]
    end = (np.datetime64("2262-01-01", "ns")
           if cfg.get("causal_open_horizon") and k0 + nmax >= len(O["close"])
           else O["end"][min(k0 + nmax, len(O["close"]) - 1)])
    lvl = story["level"]
    seg = O["close"][k0:k0 + nmax + 1]
    bad = np.flatnonzero(seg > lvl if sell else seg < lvl)
    if len(bad):
        end = min(end, O["end"][k0 + bad[0]])
    H = px.h1
    a = int(np.searchsorted(H["start"], t_conf, "left"))
    b = int(np.searchsorted(H["start"], end, "left"))
    hit = np.flatnonzero(H["low"][a:b] <= story["target"] if sell else H["high"][a:b] >= story["target"])
    if len(hit):
        end = min(end, H["start"][a + hit[0]])
    if cfg.get("story_end", True) and story.get("end_time"):
        end = min(end, _t(story["end_time"]))
    return end


def _setup(px, tf, story, sell, entry, stop, bo, t_conf, why, extra):
    """Entry candidate from a line on tf (breakout bar `bo`), or None (counted in `why`). TP1 = nearest
    unbroken tf swing beyond tp1_min_rr R known when the breakout closed; TP2 = story target."""
    cfg, P = px.cfg, px.P
    B = px.bars(tf)
    n = len(B["close"])
    active = max(B["end"][bo], t_conf)
    expiry_index = bo + cfg["retest_bars"]
    expires = B["end"][expiry_index] if expiry_index < n else np.datetime64("2262-01-01", "ns")
    paper_order_hours = cfg.get("paper_order_hours")
    if paper_order_hours:
        expires = min(expires, active + np.timedelta64(paper_order_hours, "h"))
    ranked = getattr(px, "_ranking_inventory", None)
    if ranked is not None:
        formed = B["end"][bo]
        ranked.append({"tf": tf, "entry": entry, "stop": stop, "tp2": story["target"], "level_known_at": formed,
                       "active": active, "expires": expires, **extra})
    risk = (stop - entry) if sell else (entry - stop)
    if round(risk / P, 1) <= 0:  # stop on (or within 0.05 pip of) the entry: no stop at all
        return None
    if risk / P < cfg.get("min_stop_pips", 0.0) - 1e-9:
        risk = cfg["min_stop_pips"] * P
        stop = entry + risk if sell else entry - risk
        extra = {**extra, "stop_at": f"{extra.get('stop_at', '-')}+min"}
    if risk / P > cfg["max_stop_pips"] + 1e-9:
        why["wide_stop"] += 1
        return None
    tp2 = story["target"]
    r2 = ((entry - tp2) if sell else (tp2 - entry)) / risk
    if r2 < cfg["min_rr_tp2"]:
        why["no_room"] += 1
        return None
    need = entry - cfg["tp1_min_rr"] * risk if sell else entry + cfg["tp1_min_rr"] * risk
    far = entry - cfg["tp1_max_rr"] * risk if sell else entry + cfg["tp1_max_rr"] * risk
    lv = []
    for q in px.piv(tf):
        if q[3] > bo:
            break
        if q[1] != ("L" if sell else "H"):
            continue
        seg = B["close"][q[0] + 1:bo + 1]
        if sell and far <= q[2] <= need and (not len(seg) or seg.min() > q[2]):
            lv.append(q[2])
        if not sell and need <= q[2] <= far and (not len(seg) or seg.max() < q[2]):
            lv.append(q[2])
    tp1 = (max(lv) if sell else min(lv)) if lv else need
    if (sell and tp1 < tp2) or (not sell and tp1 > tp2):
        tp1 = tp2
    if ranked is not None:
        extra = {**extra, "level_known_at": formed}
    return {"tf": tf, "entry": entry, "stop": stop, "tp1": float(tp1), "tp2": float(tp2),
            "stop_pips": round(risk / P, 1), "R_tp1": round(abs(entry - tp1) / risk, 2),
            "R_tp2": round(r2, 2), "active": active, "expires": expires, **extra}


def _candidates(px, tf, story, sell, t_bo, t_conf, t_end):
    """Qualifying continuation patterns on tf for this story, oldest first, plus counts of rejected ones."""
    cfg, P = px.cfg, px.P
    B = px.bars(tf)
    kb = int(np.searchsorted(B["start"], t_bo, "right")) - 1  # entry bar holding the breakout candle start
    if cfg.get("break_retest_entries", False):
        return _break_retest_candidates(px, tf, story, sell, kb, t_conf, t_end)
    first = kb
    if cfg["skip_first"]:
        tops = [p for p in px.piv(tf) if p[0] > kb and p[1] == ("H" if sell else "L")]
        if not tops:
            return [], {}
        first = tops[0][0]
        if getattr(px, "_ranking_inventory", None) is not None:
            known = tops[0][3]
            if known >= len(B["end"]):
                return [], {}
            t_conf = max(t_conf, B["end"][known])
    out, why = [], {"wide_stop": 0, "no_room": 0}
    for p in px.pats(tf, sell):
        if p["c1"] <= first:
            continue
        if max(B["end"][p["bo"]], t_conf) >= t_end:
            break
        stop, at = _stop(p, sell, cfg, P)
        c = _setup(px, tf, story, sell, p["line"], stop, p["bo"], t_conf, why,
                   {"model": "continuation", "c1_time": _s(B["start"][p["c1"]]),
                    "bo_candle": p["bo"] - p["c1"] + 1, "stop_at": at})
        if c:
            out.append(c)
    return out, why


def _break_retest_candidates(px, tf, story, sell, kb, t_conf, t_end):
    """Break-and-retest levels whose break closed at or after the story's breakout candle. A level already
    retested (touched again) between its break and the moment the order can be placed is used: skipped."""
    cfg, P = px.cfg, px.P
    B = px.bars(tf)
    out, why = [], {"wide_stop": 0, "no_room": 0, "used": 0}
    for p in px.pats(tf, sell):
        j = p["bo"]
        if j < kb:
            continue
        active = max(B["end"][j], t_conf)
        if active >= t_end:
            continue
        seen = (B["end"] > B["end"][j]) & (B["end"] <= active)
        touched = B["high"][seen] >= p["line"] if sell else B["low"][seen] <= p["line"]
        if touched.any():
            why["used"] += 1
            continue
        stop, at = _stop(p, sell, cfg, P)
        c = _setup(px, tf, story, sell, p["line"], stop, j, t_conf, why,
                   {"model": "continuation", "level_kind": "break_retest", "c1_time": _s(B["start"][p["c1"]]),
                    "bo_candle": j - p["c1"] + 1, "stop_at": at,
                    "level_break_closed_at": _s(B["end"][j])})
        if c:
            out.append(c)
    out.sort(key=lambda c: c["active"])
    return out, why


def _qmr_shoulder_candidates(px, story, sell, t_conf, t_end, tf="H4", pivot_order=None):
    """Carry a qualifying rejection forward to its own QM neckline break."""
    B, cfg, pip_size = px.bars(tf), px.cfg, px.P
    if pivot_order is None:
        pivot_order = cfg["pivot"]
        qms = px.qms(tf, sell)
    else:
        qms = qm_structures(B, pivots(B["close"], pivot_order), sell, cfg["qmr_max_bars"])
    rejection_starts = set(_third_candle_rejections(B, sell, cfg["tap_tol_pips"] * pip_size))
    t_tap = _t(story["tap_time"])
    at = cfg.get("candidate_active_at")
    out, why, preferred = [], {"wide_stop": 0, "no_room": 0}, set()
    for qm in qms:
        shoulder = qm["shoulder_i"]
        if shoulder not in rejection_starts or shoulder + 2 >= qm["brk"]:
            continue
        known = qm_known(qm, pivot_order)
        if known >= len(B["end"]):
            continue
        t_break = B["end"][known]
        active = max(t_break, t_conf)
        if t_break <= t_tap or active >= t_end:
            continue

        # Preserve H4 priority even when its order fails the risk or target checks.
        key = (qm["shoulder_i"], qm["brk"])
        preferred.add(key)
        if at is not None and active != at:
            continue
        closes = B["close"][known + 1:np.searchsorted(B["end"], active, "right")]
        if np.any(closes > qm["head"] if sell else closes < qm["head"]):
            continue
        edge = B["high" if sell else "low"][qm["brk"]]
        buffer = cfg["stop_buffer_pips"] * pip_size
        stop = edge + buffer if sell else edge - buffer
        candidate = _setup(
            px, tf, story, sell, qm["shoulder"], stop, known, t_conf, why,
            {"model": "qmr", "c1_time": _s(B["start"][shoulder]),
             "bo_candle": qm["brk"] - shoulder + 1, "qm_tf": tf,
             "qm_shoulder": qm["shoulder"], "qm_neck": qm["neck"], "qm_head": qm["head"],
             "rejection_closed_at": _s(B["end"][shoulder + 2]),
             "neckline_known_at": _s(t_break), "stop_at": "qmr_breakout_wick", "qm_entry": "QML"},
        )
        if candidate and candidate["active"] < candidate["expires"]:
            out.append(candidate)
    return out, why, preferred


def _qmr_candidates(px, tf, story, sell, t_conf, t_end):
    ladder = px.cfg.get("qmr_rejection_ladder", False) and story["story"] == "D"
    if not ladder or px.cfg.get("qmr_entry", "trigger") != "trigger":
        return _qmr_on_trigger_tf(px, tf, story, sell, t_conf, t_end)
    if tf != "H4":
        cfg = px.cfg
        pivot_order = cfg.get("qmr_h2_pivot_order")
        if (tf == "H2" and getattr(px, "_ranking_inventory", None) is not None
                and cfg.get("qmr_shoulder_entry", False) and pivot_order is not None):
            candidates, why, _ = _qmr_shoulder_candidates(px, story, sell, t_conf, t_end, tf, pivot_order)
            return candidates, why
        return [], {"wide_stop": 0, "no_room": 0}
    excluded_qms = ()
    if px.cfg.get("qmr_shoulder_entry", False):
        preferred, why, excluded_qms = _qmr_shoulder_candidates(px, story, sell, t_conf, t_end)
        # Other QMs still use the existing H4 then H2 rejection search.
        h4, h4_why = _qmr_on_trigger_tf(
            px, tf, story, sell, t_conf, t_end, trigger_tf="H4", excluded_qms=excluded_qms,
        )
        preferred.extend(h4)
        why = {key: value + h4_why[key] for key, value in why.items()}
    else:
        preferred, why = _qmr_on_trigger_tf(px, tf, story, sell, t_conf, t_end, trigger_tf="H4")
    fallback, fallback_why = _qmr_on_trigger_tf(
        px, tf, story, sell, t_conf, t_end, trigger_tf="H2", excluded_qms=excluded_qms,
    )
    return preferred + fallback, {key: value + fallback_why[key] for key, value in why.items()}


def _qmr_on_trigger_tf(px, tf, story, sell, t_conf, t_end, trigger_tf=None, excluded_qms=()):
    """QMR setups: QM on tf (neck broken after the tap), price back in the shoulder/neck zone with a
    trigger-TF continuation pattern whose rejection reached the zone; the first one per QM. The trigger TF
    is never below the story's lowest entry TF (W story: QM on H4 triggers on H4)."""
    cfg, P = px.cfg, px.P
    B = px.bars(tf)
    ttf = cfg.get("qmr_trigger_tf", QMR_TRIGGER_TF).get(tf, tf)
    low = min(cfg["entry_tfs"][story["story"]], key=TF_HOURS.get)
    if TF_HOURS[ttf] < TF_HOURS[low]:
        ttf = low
    ttf = trigger_tf or ttf
    T = px.bars(ttf)
    tol, buf = cfg["tap_tol_pips"] * P, cfg["stop_buffer_pips"] * P
    t_tap = _t(story["tap_time"])
    out, why = [], {"wide_stop": 0, "no_room": 0}
    pats = px.pats(ttf, sell)
    if cfg.get("candidate_active_at") is not None:
        pats = [p for p in pats if T["end"][p["bo"]] == cfg["candidate_active_at"]]
        if not pats:
            return [], why
    h4_rejections = _third_candle_rejections(B, sell, tol) if trigger_tf == "H2" else ()
    for q in px.qms(tf, sell):
        if (q["shoulder_i"], q["brk"]) in excluded_qms:
            continue
        t_brk = B["end"][min(qm_known(q, cfg["pivot"]), len(B["end"]) - 1)]
        if t_brk <= t_tap or t_brk >= t_end:
            continue
        lim = q["brk"] + cfg["qmr_max_bars"]
        t_lim = B["end"][lim] if lim < len(B["end"]) else np.datetime64("2262-01-01", "ns")
        if cfg.get("qmr_entry", "trigger") == "neck":
            # Kevin's EURAUD H4 QMR [T weekly-recap@1140-1360, F weekly-recap/sheet_015-017]: once the QM exists,
            # a limit at the neck line, stop beyond the head wick if that fits max_stop_pips, else "15 to 20 pips
            # plus" from the entry (qmr_stop_pips) [T weekly-recap@1340]
            kq = min(qm_known(q, cfg["pivot"]), len(B["end"]) - 1)
            entry = q["neck"]
            head_stop = q["head_x"] + buf if sell else q["head_x"] - buf
            if abs(head_stop - entry) / P <= cfg["max_stop_pips"] + 1e-9:
                stop, at = head_stop, "head"
            else:
                d = cfg.get("qmr_stop_pips", 18.0) * P
                stop, at = (entry + d, "fixed") if sell else (entry - d, "fixed")
            c = _setup(px, tf, story, sell, entry, stop, kq, t_conf, why,
                       {"model": "qmr", "c1_time": _s(B["start"][q["shoulder_i"]]), "bo_candle": 0,
                        "qm_tf": tf, "qm_shoulder": q["shoulder"], "qm_neck": q["neck"], "qm_head": q["head"],
                        "stop_at": at})
            if c:
                out.append(c)
            continue
        k0 = int(np.searchsorted(T["start"], t_brk, "left"))   # first trigger bar after the neck break
        cl = T["close"][k0:]
        bad = np.flatnonzero(cl > q["head"] if sell else cl < q["head"])
        k_bad = k0 + int(bad[0]) if len(bad) else len(T["close"])  # close beyond the head kills the QM
        if trigger_tf == "H2":
            h4_start = int(np.searchsorted(B["start"], t_brk, "left"))
            if h4_start + 2 >= len(B["end"]):
                continue
            fallback_at = B["end"][h4_start + 2]
            rejection_at = next(
                (B["end"][k + 2] for k in h4_rejections if k >= h4_start
                 and (B["high"][k + 2] >= q["neck"] - tol if sell
                      else B["low"][k + 2] <= q["neck"] + tol)),
                t_end,
            )
        for p in sorted((p for p in pats if p["c1"] >= k0), key=lambda p: (T["end"][p["bo"]], p["c1"])):
            if p["bo"] >= k_bad or T["end"][p["bo"]] > t_lim or max(T["end"][p["bo"]], t_conf) >= t_end:
                break
            if cfg.get("break_retest_entries", False):
                # QMR (trader's flow): price first reacts inside the QM zone (reaches the neck line), then the
                # trigger TF breaks a level the other way and the entry is that level's retest
                seg = T["high" if sell else "low"][k0:p["bo"] + 1]
                reached = len(seg) and (seg.max() >= q["neck"] - tol if sell else seg.min() <= q["neck"] + tol)
                if not reached:
                    continue
            else:
                rejection = (T["high" if sell else "low"][p["c1"] + 2]
                             if trigger_tf is not None else p["c3x"])
                if (rejection < q["neck"] - tol) if sell else (rejection > q["neck"] + tol):
                    continue  # this trigger-TF level did not react inside the QMR zone
            if trigger_tf == "H2":
                decision_at = max(T["end"][p["bo"]], t_conf)
                if decision_at < fallback_at or decision_at >= rejection_at:
                    continue
            entry = p["line"]
            head_stop = q["head_x"] + buf if sell else q["head_x"] - buf
            pat_stop, pat_at = _stop(p, sell, cfg, P)  # the trigger line's own continuation stop (zone, else rejection)
            stop = pat_stop if cfg.get("demo_structural_stop") else (head_stop if abs(head_stop - entry) / P <= cfg["max_stop_pips"] + 1e-9 else pat_stop)
            c = _setup(px, ttf, story, sell, entry, stop, p["bo"], t_conf, why,
                       {"model": "qmr", "qm_entry": "QMR", "c1_time": _s(T["start"][p["c1"]]),
                        "bo_candle": p["bo"] - p["c1"] + 1,
                        "qm_tf": tf, "qm_shoulder": q["shoulder"], "qm_neck": q["neck"], "qm_head": q["head"],
                        "stop_at": pat_at if cfg.get("demo_structural_stop") else ("head" if stop == head_stop else pat_at)})
            if c:
                out.append(c)
                if not cfg.get("enumerate_qm_triggers", False):
                    break
    return out, why


def _rollover_hour(starts):
    """True for H1 bars starting at 17:00 New York (the daily rollover: spreads widen and the bid spikes, so a
    limit touched only in that hour is not taken as a fill)."""
    ny = pd.DatetimeIndex(starts).tz_localize("UTC").tz_convert("America/New_York")
    return np.asarray(ny.hour == 17)


def _walk(px, cands, sell, t_end):
    """Pending-order walk, oldest first. A newer level replaces the pending one, except that a pending QMR is
    kept over a newer continuation level (QMR ranks higher). Returns (filled, H1 index) or (last pending, None)."""
    H = px.h1

    def fill(c, upto):
        a = int(np.searchsorted(H["start"], c["active"], "left"))
        b = int(np.searchsorted(H["start"], min(upto, c["expires"], t_end), "left"))
        sp = px.cfg.get("spread_pips", 0.0) * px.P  # BUY limit fills when the ASK (bid + spread) reaches it
        touch = H["high"][a:b] >= c["entry"] if sell else H["low"][a:b] + sp <= c["entry"]
        if px.cfg.get("skip_rollover_fills", False) and b > a:
            touch &= ~_rollover_hour(H["start"][a:b])
        hit = np.flatnonzero(touch)
        return a + int(hit[0]) if len(hit) else None

    cur = None
    for c in sorted(cands, key=lambda x: x["active"]):
        if cur is not None:
            f = fill(cur, c["active"])
            if f is not None:
                return cur, f
            pending = c["active"] < min(cur["expires"], t_end)
            if pending and cur["model"] == "qmr" and c["model"] == "continuation":
                continue
        cur = c
    f = fill(cur, t_end)
    return cur, f


def _confirm_entry(px, candidate, sell, route, t_end):
    """Opt-in confirmation at the selected level, followed by a new limit retest."""
    from . import user_alerts

    tf = route["timeframe"]
    models = route["models"]
    origin = candidate["active"]
    expires = min(candidate["expires"], t_end)
    if origin >= expires:
        return None
    now = pd.Timestamp(px.h1["end"][-1], tz="UTC")
    if tf not in px._confirmation_bars:
        px._confirmation_bars[tf] = user_alerts.complete_bars(px.h1df, tf, now, px.pair)
    bars = px._confirmation_bars[tf]
    created = int(pd.Timestamp(origin, tz="UTC").timestamp())
    watch = {"timeframe": tf, "scope": "at_level", "level": candidate["entry"], "created_at": created}
    side = "SELL" if sell else "BUY"
    stop = candidate["stop"]
    for i, bar in enumerate(bars):
        started, closed = _t(bar["start"]), _t(bar["end"])
        if started < origin:
            continue
        if closed >= expires:
            break
        if (bar["high"] >= stop) if sell else (bar["low"] <= stop):
            break
        for model in models:
            detail = user_alerts.confirmation_detail({**watch, "condition": model}, bars, i, side)
            if detail is None:
                continue
            price = detail["pattern_level"]
            risk = (stop - price) if sell else (price - stop)
            reward1 = (price - candidate["tp1"]) if sell else (candidate["tp1"] - price)
            reward2 = (price - candidate["tp2"]) if sell else (candidate["tp2"] - price)
            if (risk <= 0 or not px.cfg.get("min_stop_pips", 0.0) <= risk / px.P <= px.cfg["max_stop_pips"]
                    or reward1 <= 0 or reward2 / risk < px.cfg["min_rr_tp2"]):
                continue
            return {**candidate, "parent_entry": candidate["entry"], "parent_tf": candidate["tf"],
                    "confirmation_model": model, "confirmation_tf": tf,
                    "confirmation_closed_at": _s(closed), "entry": price, "active": closed,
                    "stop_pips": round(risk / px.P, 1), "R_tp1": round(reward1 / risk, 2),
                    "R_tp2": round(reward2 / risk, 2)}
    return None


def _ranked_daily_support(px, sell):
    """Daily rejection lines supply confluence only after their own candle closes."""
    bars = px.bars("D")
    signs = bars["close"]
    tolerance = px.cfg["tap_tol_pips"] * px.P
    supports = []
    for first in _third_candle_rejections(bars, sell, tolerance):
        rejection = first + 2
        price = signs[first]
        subsequent = signs[rejection + 1:]
        breaches = np.flatnonzero(subsequent > price if sell else subsequent < price)
        known = nominal_end(pd.Timestamp(bars["start"][rejection], tz="UTC"), "D").to_datetime64()
        reclaimed = None
        if len(breaches):
            breached = rejection + 1 + breaches[0]
            reclaimed = nominal_end(pd.Timestamp(bars["start"][breached], tz="UTC"), "D").to_datetime64()
        supports.append((price, known, reclaimed))
    return supports


def _refresh_ranked_tp1(px, order, sell):
    """Find a standing H4/D wick target when the ranked order becomes actionable."""
    active = order["active"]
    price, stop, story_target = (order[key] for key in ("entry", "stop", "tp2"))
    risk = stop - price if sell else price - stop
    H = px.h1
    wick = "low" if sell else "high"
    cutoff = int(np.searchsorted(H["end"], active, "right"))

    def swept(level, since):
        first = int(np.searchsorted(H["start"], since, "left"))
        observed = H[wick][first:cutoff]
        return bool(np.any(observed <= level if sell else observed >= level))

    choices = []
    for tf in ("H4", "D"):
        bars = px.bars(tf)
        count = int(np.searchsorted(bars["end"], active, "right"))
        if tf == "D" and count:
            day_close = nominal_end(pd.Timestamp(bars["start"][count - 1], tz="UTC"), "D")
            if day_close.tz_convert(None).to_datetime64() > active:
                count -= 1
        for i, kind, _, known in pivots(bars["close"][:count], px.cfg["pivot"]):
            if kind != ("L" if sell else "H"):
                continue
            target = float(bars[wick][i])
            reward = price - target if sell else target - price
            within_story = (target - story_target if sell else story_target - target) > px.P * 1e-6
            if within_story and reward >= px.cfg["tp1_min_rr"] * risk and not swept(target, bars["end"][i]):
                choices.append((reward, tf, target, bars["end"][known]))
    original = order["tp1"]
    if choices:
        if px.cfg.get("prefer_daily_liquidity_target", False):
            reward, tf, target, known = min(choices, key=lambda candidate: (candidate[1] != "D", candidate[0]))
        else:
            reward, tf, target, known = min(choices)
        source = f"{tf} unswept swing wick"
    elif swept(original, order.get("level_known_at", active)):
        target = story_target
        reward = abs(price - target)
        known = None
        source = "story target; earlier TP1 already reached"
    else:
        return order
    return {**order, "tp1": target, "R_tp1": round(reward / risk, 2),
            "prior_tp1": original, "tp1_source": source,
            "tp1_known_at": _s(known) if known is not None else None}


def _ranked_entry(px, story, sell, t_bo, t_conf, t_end, base):
    """Select a visible level and keep its order until fill, expiry or story end."""
    from dataclasses import replace

    from .kk_level_audit import Level, rank_levels

    cfg = px.cfg
    models = cfg.get("entry_models") or MODELS
    mode = cfg.get("alignment") or "off"
    routes = cfg.get("entry_confirmation_routes", {}).get(story["story"], {})
    if routes:
        px._confirmation_bars = {}
    candidates = []
    px._ranking_inventory = []
    try:
        for tf in cfg["entry_tfs"][story["story"]]:
            if tf not in ("H4", "H2"):
                continue
            if "continuation" in models:
                found, _ = _candidates(px, tf, story, sell, t_bo, t_conf, t_end)
                candidates.extend(found)
                if cfg.get("linked_rejection_entries", False):
                    from .kk_level_audit import scl_candidates
                    found, _ = scl_candidates(px, tf, story, sell, t_bo, t_conf, t_end)
                    candidates.extend(found)
            if "qmr" in models:
                found, _ = _qmr_candidates(px, tf, story, sell, t_conf, t_end)
                candidates.extend(found)
        inventory = px._ranking_inventory
    finally:
        del px._ranking_inventory

    def key(plan):
        return (plan["tf"], plan["model"], plan["entry"], plan["level_known_at"], plan.get("c1_time"),
                plan.get("level_kind"))

    def aligned(plan):
        return plan["model"] != "continuation" or mode == "off" or px.aligned(sell, plan["active"], mode)

    accepted = {key(plan): plan for plan in candidates if aligned(plan)}
    by_key = {key(plan): plan for plan in inventory + candidates if plan["tf"] in ("H4", "H2")}
    rejected_alignment = {key(plan) for plan in by_key.values() if not aligned(plan)}
    last_close = px.h1["end"][-1]
    daily_support = _ranked_daily_support(px, sell) if by_key else []
    selected = []
    last = None
    resume = t_conf
    clocks = {clock for plan in by_key.values() for clock in (plan["active"], plan["expires"])
              if clock <= last_close}
    while clocks:
        now = min(clocks)
        clocks.remove(now)
        if now < resume or now >= t_end:
            continue
        idx = np.searchsorted(px.h1["end"], now, "right") - 1
        if idx < 0:
            continue
        market_close = px.h1["close"][idx]
        visible = [plan for plan in by_key.values() if plan["active"] <= now < plan["expires"]]
        exposures = {}
        reasons = []
        for plan in visible:
            if key(plan) in rejected_alignment:
                reasons.append({"tf": plan["tf"], "entry": float(plan["entry"]),
                                "reason": f"continuation is not aligned ({mode})"})
                continue
            bars = px.bars(plan["tf"])
            window = (bars["end"] > plan["level_known_at"]) & (bars["end"] <= now)
            crossed = bars["close"] > plan["entry"] if sell else bars["close"] < plan["entry"]
            breaches = bars["end"][window & crossed]
            kind = "qmr" if plan["model"] == "qmr" else plan.get("level_kind", "breakout")
            level = Level(plan["tf"], kind, plan["entry"], plan["level_known_at"],
                          plan["model"] != "qmr" or plan["bo_candle"] != 0, plan["stop"],
                          reclaimed_at=breaches[0] if breaches.size else None)
            if level not in exposures or key(plan) in accepted:
                exposures[level] = plan
        valid_support = [
            level for level in exposures if level.third_candle_rejection and level.reclaimed_at is None
            and key(exposures[level]) in accepted
            and (market_close <= level.price if sell else market_close >= level.price)
        ]
        with_support = {}
        for level, plan in exposures.items():
            same_price = lambda price: np.isclose(price, level.price, rtol=0, atol=px.P / 100)
            supporting = {other.tf for other in valid_support if other.tf != level.tf and same_price(other.price)}
            if any(same_price(price) and known <= now and (reclaimed is None or reclaimed > now)
                   for price, known, reclaimed in daily_support):
                supporting.add("D")
            with_support[replace(level, supporting_timeframes=tuple(sorted(supporting)))] = plan
        exposures = with_support
        ranked, excluded = rank_levels(exposures, sell, market_close, story["target"], cfg["min_rr_tp2"])
        reasons.extend({"tf": level.tf, "entry": float(level.price), "reason": reason} for level, reason in excluded)
        for level in ranked:
            plan = exposures[level]
            if key(plan) not in accepted:
                reasons.append({"tf": level.tf, "entry": float(level.price),
                                "reason": "entry stop, target or timing rejected by the scanner"})
                continue
            candidate = {**accepted[key(plan)], "active": now}
            break
        else:
            selected.append({"at": _s(now), "status": "NO_ELIGIBLE_LEVEL", "excluded": reasons})
            continue
        alternatives = []
        for other in ranked:
            if other == level or key(exposures[other]) not in accepted or (other.kind == "qmr") == (level.kind == "qmr"):
                continue
            qmr, breakout = (level, other) if level.kind == "qmr" else (other, level)
            qmr_plan, breakout_plan = accepted[key(exposures[qmr])], accepted[key(exposures[breakout])]
            qmr_entry, qmr_stop = qmr_plan["entry"], qmr_plan["stop"]
            bo_entry, bo_stop = breakout_plan["entry"], breakout_plan["stop"]
            covers = bo_entry <= qmr_entry <= qmr_stop <= bo_stop if sell else bo_entry >= qmr_entry >= qmr_stop >= bo_stop
            if covers:
                alternatives.append({"breakout_entry": float(bo_entry), "breakout_stop": float(bo_stop),
                                     "qmr_entry": float(qmr_entry), "qmr_stop": float(qmr_stop),
                                     "breakout_rr": float(breakout_plan["R_tp2"])})
        selection = {"at": _s(now), "status": "SELECTED", "tf": level.tf, "level_kind": level.kind,
                     "entry": float(level.price), "known_at": _s(level.known_at),
                     "confluence": level.supporting_timeframes, "excluded": reasons}
        if alternatives:
            selection["breakout_stop_covers_qmr"] = alternatives
        selected.append(selection)
        expires = min(candidate["expires"], t_end)
        route = routes.get(candidate["tf"])
        order = _confirm_entry(px, candidate, sell, route, t_end) if route else candidate
        if order is None:
            status = "WAITING_CONFIRMATION" if expires > last_close else "NO_CONFIRMATION"
            last = {**base, "status": status, "note": "Selected level has no qualifying confirmation"}
            selection["status"] = status
        else:
            if cfg.get("refresh_ranked_tp1", False):
                order = _refresh_ranked_tp1(px, order, sell)
            order, filled = _walk(px, [order], sell, t_end)
            last = {**base, **{k: v for k, v in order.items() if k not in ("active", "expires", "level_known_at")},
                    "created_time": _s(order["active"]), "candidates": len(accepted)}
            if filled is not None:
                selection["status"] = "TRIGGERED"
                return {**last, "status": "TRIGGERED", "fill_time": _s(px.h1["start"][filled]),
                        "_fill": filled, "level_selection": selected}
            last["status"] = "PENDING" if expires > last_close else "MISSED"
            selection["status"] = last["status"]
        if expires > last_close or expires >= t_end:
            break
        resume = expires
        clocks.add(expires)
    return {**(last or {**base, "status": "NO_SETUP", "note": "No eligible ranked level"}),
            "level_selection": selected}


def find_entry(px, story):
    cfg = px.cfg
    sell = story["side"] == "SELL"
    base = {"pair": px.pair, "story": story["story"], "side": story["side"], "tap_time": story["tap_time"],
            "confirm_time": story["confirm_time"], "story_target": story["target"]}
    if px.pair in cfg["avoid_pairs"]:
        return {**base, "status": "SKIPPED", "note": "avoided pair (spread)"}
    t_conf, t_bo = _t(story["confirm_time"]), _t(story["breakout_time"])
    t_end = _story_end(px, story, sell, t_conf, cfg["story_cfg"], cfg)
    if cfg.get("ranked_entry_selection", False) and story["story"] == "D":
        return _ranked_entry(px, story, sell, t_bo, t_conf, t_end, base)
    notes = []
    models = cfg.get("entry_models") or MODELS
    mode = cfg.get("alignment") or "off"
    routes = cfg.get("entry_confirmation_routes", {}).get(story["story"], {})
    if routes:
        px._confirmation_bars = {}
    for tf in cfg["entry_tfs"][story["story"]]:
        cands = []
        for m in models:
            got, why = (_candidates(px, tf, story, sell, t_bo, t_conf, t_end) if m == "continuation"
                        else _qmr_candidates(px, tf, story, sell, t_conf, t_end))
            if m == "continuation" and mode != "off":
                n0 = len(got)
                got = [c for c in got if px.aligned(sell, c["active"], mode)]
                if n0 > len(got):
                    notes.append(f"{tf}: {n0 - len(got)} continuation not aligned ({mode})")
            cands += got
            if why:
                notes.append(f"{tf}{'' if m == 'continuation' else ' ' + m}: wide_stop {why['wide_stop']}, no_room {why['no_room']}")
        if not cands:
            continue
        if routes:
            confirmed = []
            for candidate in cands:
                route = routes.get(candidate["tf"])
                selected = _confirm_entry(px, candidate, sell, route, t_end) if route else candidate
                if selected is not None:
                    confirmed.append(selected)
            if not confirmed:
                return {**base, "status": "NO_SETUP", "note": f"{tf}: no qualifying entry confirmation"}
            cands = confirmed
        c, f = _walk(px, cands, sell, t_end)
        row = {**base, **{k: v for k, v in c.items() if k not in ("active", "expires")},
               "created_time": _s(c["active"]), "candidates": len(cands)}
        if f is not None:
            row.update(status="TRIGGERED", fill_time=_s(px.h1["start"][f]), _fill=f)
        elif min(c["expires"], t_end) > px.h1["end"][-1]:
            row.update(status="PENDING")
        else:
            row.update(status="MISSED")
        return row
    return {**base, "status": "NO_SETUP", "note": "; ".join(notes)}


def _horizon(H, f, tf, cfg):
    """(last H1 index of the holding time, still_open) for a fill on H1 bar f: the trade is held
    max_trade_bars bars of its entry TF; still_open = the data ends before that time (no timeout yet)."""
    t_cap = H["start"][f] + np.timedelta64(int(cfg["max_trade_bars"] * (168 if tf=="W" and UTC_MARKET.get() else TF_HOURS[tf])), "h")
    j = int(np.searchsorted(H["start"], t_cap, "left"))  # first H1 bar past the holding time
    last = min(j, len(H["close"])) - 1
    return last, bool(j >= len(H["close"]) and H["end"][last] < t_cap)


def _leg(H, f, last, sell, e, s, tp, sp):
    """One take-profit variant on H1 bars f..last: (R, "win" / "loss", exit index), or (None, "timeout", last).
    Same bar stop+TP = loss; the fill bar can only stop out. sp = spread added to a SELL's bid (stop/TP on ASK)."""
    risk = abs(s - e)
    for k in range(f, last + 1):
        stop_hit = H["high"][k] + sp >= s if sell else H["low"][k] <= s
        tp_hit = (H["low"][k] + sp <= tp if sell else H["high"][k] >= tp) and k > f
        if stop_hit:
            return -1.0, "loss", k
        if tp_hit:
            return abs(tp - e) / risk, "win", k
    return None, "timeout", last


def _close_r(H, last, sell, e, s, sp):
    """R of a market close at the close of H1 bar `last` (timeout)."""
    return ((e - H["close"][last] - sp) if sell else (H["close"][last] - e)) / abs(s - e)


def simulate(row, px):
    """TP1 and TP2 variants on H1 bars from the fill. Same bar stop+TP = loss; fill bar can only stop out.
    Bars are BID: a SELL's stop and TP trigger on the ASK = bid + spread_pips (a BUY's on the bid)."""
    if row.get("status") != "TRIGGERED":
        return row
    cfg, H = px.cfg, px.h1
    sell = row["side"] == "SELL"
    f = row.pop("_fill")
    e, s = row["entry"], row["stop"]
    sp = cfg.get("spread_pips", 0.0) * px.P if sell else 0.0
    last, still_open = _horizon(H, f, row["tf"], cfg)
    for v in ("tp1", "tp2"):
        res, out, k_exit = _leg(H, f, last, sell, e, s, row[v], sp)
        if res is None:
            res = _close_r(H, last, sell, e, s, sp)
            if still_open:  # data ends before the holding time
                out = "open"
        row[f"{v}_outcome"], row[f"{v}_R"] = out, round(float(res), 2)
        row[f"{v}_exit_time"] = _s(H["start"][k_exit])
    return row


def paper_track(row, h1, cfg=None):
    """Paper outcome of one filled entry (live tracking of bot signals; no broker). Same rules as `simulate`:
    two take-profit variants on H1 bars from the fill bar, same-bar stop+TP = loss, the fill bar can only stop out,
    held max_trade_bars entry-TF bars, no breakeven (the backtest has none).

    row: side, tf, entry, stop, tp1, tp2, filled_at (start of the H1 bar that filled; UTC), pair (for spread).
    h1: CLOSED H1 bars only (the caller cuts the forming hour: no look-ahead); bars before filled_at are ignored.
    Returns None while nothing is known (no fill bar yet), else a dict:
      status       TRIGGERED (open) | SL_HIT (stop before TP1) | TP1_HIT (TP1 reached, TP2 not) | TP2_HIT | EXPIRED
      result_r     TP1 variant R (exit at TP1 / stop / timeout close) - final once status != TRIGGERED
      result_r_tp2 TP2 variant R (hold for TP2), None until that leg is resolved
      hit_price    price of the level the status names (stop, TP1, TP2, or the timeout close)
      tp1_at, closed_at  H1 bar starts (closed_at None while the TP2 leg is still open)
      events       subset of TP1, TP2, SL (stop before TP1), SL_AFTER_TP1, in order
    """
    cfg = {**DEFAULT, **(cfg or {})}
    if row.get("filled_at") is None or h1 is None or len(h1) == 0:
        return None
    H = _arrays(resample(h1, "H1"))
    f = int(np.searchsorted(H["start"], _t(row["filled_at"]), "left"))
    if f >= len(H["close"]):
        return None
    sell = row["side"] == "SELL"
    e, s = float(row["entry"]), float(row["stop"])
    sp = cfg.get("spread_pips", 0.0) * pip(row["pair"]) if sell and row.get("pair") else 0.0
    last, still_open = _horizon(H, f, row["tf"], cfg)
    r1, o1, k1 = _leg(H, f, last, sell, e, s, float(row["tp1"]), sp)
    r2, o2, k2 = _leg(H, f, last, sell, e, s, float(row["tp2"]), sp)
    t = lambda k: pd.Timestamp(H["start"][k]).to_pydatetime()  # noqa: E731
    out = {"status": "TRIGGERED", "result_r": None, "result_r_tp2": None, "hit_price": None, "tp1_at": None,
           "closed_at": None, "events": []}
    if o1 == "loss":  # stop before (or in the same bar as) TP1: TP2 is further away, so that leg lost too
        out.update(status="SL_HIT", result_r=-1.0, result_r_tp2=-1.0, hit_price=s, closed_at=t(k1), events=["SL"])
    elif o1 == "win":
        out.update(status="TP1_HIT", result_r=round(r1, 2), hit_price=float(row["tp1"]), tp1_at=t(k1), events=["TP1"])
        if o2 == "win":
            out.update(status="TP2_HIT", result_r_tp2=round(r2, 2), hit_price=float(row["tp2"]), closed_at=t(k2),
                       events=["TP1", "TP2"])
        elif o2 == "loss":  # the TP2 leg came back to the stop after TP1
            out.update(result_r_tp2=-1.0, closed_at=t(k2), events=["TP1", "SL_AFTER_TP1"])
        elif not still_open:  # TP2 leg closed at the end of the holding time
            out.update(result_r_tp2=round(_close_r(H, last, sell, e, s, sp), 2), closed_at=t(last))
    elif not still_open:  # nothing hit within max_trade_bars: closed at market (TP2 leg identical)
        r = round(_close_r(H, last, sell, e, s, sp), 2)
        out.update(status="EXPIRED", result_r=r, result_r_tp2=r, hit_price=float(H["close"][last]), closed_at=t(last))
    return out


@market_function(lambda a,k:a[0] if a else k["pair"])
def find_entries(pair, h1, stories, cfg=None, story_cfg=None, sim=True):
    """Entry row per story (only CONFIRMED story rows, as from slk.story.find_stories)."""
    cfg = {**DEFAULT, "entry_tfs": ENTRY_TFS, **(cfg or {})}
    cfg["story_cfg"] = {**STORY_DEFAULT, **(story_cfg or {})}
    px = _Pair(pair, h1, cfg)
    out = []
    for st in stories:
        r = find_entry(px, st)
        r = simulate(r, px) if sim else r
        r.pop("_fill", None)
        out.append(r)
    return out





