"""Chart pictures of the kk2 engine's OWN setups, to judge by eye against the SLK course.

Config: ENGINE_M15 primary taught model (TAUGHT: 4H + 2H entries, M15 data and execution, target_mode='story') with the FORENSICS
graded alignment (gate_mode='grade', min_align_score=2: at least 2 of M/W/D/4H agree with the storyline).

Run:  python -m kk2.viz.plot_setups [--seed 20261207] [--bars DIR] [--out kk2/viz/setups]
  1. runs the engine on every <PAIR>_M15.csv.gz in --bars (4 processes, cached in the scratchpad), recording for each order the
     entry-TF break that armed it, the origin pivot of its zone and the M/W/D/4H directions at that moment (instrumentation only:
     the engine's decisions are untouched);
  2. draws 12 winners + 12 losers (M15 outcome r > 0 / r <= 0) at random with a fixed seed, one per pair where possible and
     spread over the years 2023-2026;
  3. writes NN_<pair>_<date>_<win|loss>.png (1600x900) and INDEX.md.
"""
import argparse
import textwrap
import os
import pickle
import random
import sys
from collections import Counter
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from kk2.engine.bars import load_bars                       # noqa: E402
from kk2.engine.engine import Engine                         # noqa: E402
from kk2.engine.entry import pip_size                        # noqa: E402
from kk2.engine.params import TAUGHT                         # noqa: E402

CONFIG = replace(TAUGHT, gate_mode="grade", min_align_score=2)
BARS = os.environ.get("KK2_BARS", "/tmp/claude-0/s/439278906345/scratchpad/bars")
CACHE = os.environ.get("KK2_VIZ_CACHE", "/tmp/claude-0/s/439278906345/scratchpad/viz_cache")
SEED = 20261207
TFN = {"M": "Monthly", "W": "Weekly", "D": "Daily", "4H": "4H", "2H": "2H", "1H": "1H"}
KIND = {"A": "A-shape", "V": "V-shape", "OC_BEAR": "open-close (bearish)", "OC_BULL": "open-close (bullish)"}
PIV = {"H": "A-shape", "L": "V-shape"}
UP, DN = "#26a69a", "#ef5350"


# ------------------------------------------------------------------ engine run with instrumentation
def _instrument(e):
    ent, viz = e.entry, {}
    orig_cm, orig_bo, orig_make = ent._cm, ent._bo_retest, ent._make

    def cm(tf_e, i, m, bias, brk, long):
        ent._viz_brk = brk
        return orig_cm(tf_e, i, m, bias, brk, long)

    def bo(tf_e, i, m, bias, brk, long):
        ent._viz_brk = brk
        return orig_bo(tf_e, i, m, bias, brk, long)

    def make(tf_e, i, m, bias, model, entry, far, zone_h, zone, long, immediate=False, pv=None):
        o = orig_make(tf_e, i, m, bias, model, entry, far, zone_h, zone, long, immediate, pv)
        if o is not None:
            b = getattr(ent, "_viz_brk", None)
            viz[o.id] = dict(tf_e=tf_e, i=i, far=far, zone=zone, pv_idx=(pv.idx if pv is not None else None),
                             brk=(dict(level=b.level, level_idx=b.level_idx, idx=b.idx, kind=b.kind) if b is not None and b.idx == i else None),
                             dirs={tf: e.mrb[tf].direction for tf in ("M", "W", "D", "4H")})
        return o

    ent._cm, ent._bo_retest, ent._make = cm, bo, make
    return viz


def _mach(m):
    K = m.K
    piv = lambda p: None if p is None else dict(idx=p.idx, kind=p.kind, price=p.price)
    return dict(id=m.id, B=m.B, L=m.L, dir=m.dir, K=dict(tf=K.tf, kind=K.kind, price=K.price, form_idx=K.form_idx, t_form=K.t_form),
                rej_idx=m.rej_idx, rej_end=m.rej_end, rej_range=m.rej_range, tap_idx=m.tap_idx, R=piv(m.R), R2=piv(m.R2),
                same_candle=m.same_candle, confirm_idx=m.confirm_idx, confirm_end=m.confirm_end, broken_level=m.broken_level,
                grade=m.grade, periods_after=m.periods_after, flags=dict(m.flags), targets=list(m.targets))


def run_pair(pair):
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, f"{pair}.pkl")
    if os.path.exists(f):
        return pickle.load(open(f, "rb"))
    e = Engine(pair, load_bars(os.path.join(BARS, f"{pair}_M15.csv.gz")), CONFIG)
    viz = _instrument(e)
    r = e.run()
    tr = r.trades
    sids = set(tr["story"]) if len(tr) else set()
    out = {"trades": tr, "viz": {k: v for k, v in viz.items() if len(tr) and k in set(tr["order"])},
           "mach": {m.id: _mach(m) for m in r.machines if m.id in sids}}
    pickle.dump(out, open(f, "wb"))
    return out


# ------------------------------------------------------------------ sampling
def pick(trades, seed, n_each=12):
    """n_each winners + n_each losers: shuffled with `seed`, greedy with caps (distinct pairs across the whole set, <= ceil(n/4) per year
    per outcome); caps are relaxed only if the pool runs dry."""
    rng = random.Random(seed)
    rows = trades.to_dict("records")
    rng.shuffle(rows)
    used_pairs, chosen = Counter(), []
    for want_win in (True, False):
        pool = [r for r in rows if (r["r"] > 0) == want_win]
        years, got = Counter(), []
        for max_pair, max_year in ((1, 3), (1, 4), (2, 4), (9, 99)):
            for r in pool:
                if len(got) >= n_each:
                    break
                y = r["entry_time"].year
                if r in got or used_pairs[r["pair"]] >= max_pair or years[y] >= max_year:
                    continue
                got.append(r); used_pairs[r["pair"]] += 1; years[y] += 1
        chosen += got
    chosen.sort(key=lambda r: r["entry_time"])
    return chosen


# ------------------------------------------------------------------ drawing helpers
def fmt(pair):
    d = 2 if pair == "XAUUSD" else 3 if "JPY" in pair else 5
    return lambda x: f"{x:.{d}f}"


def ts(t64):
    return pd.Timestamp(t64).tz_localize("UTC") if pd.Timestamp(t64).tzinfo is None else pd.Timestamp(t64)


def day(t64, tf=None):
    t = ts(t64)
    return t.strftime("%d %b %Y") if tf in ("D", "W", "M", None) else t.strftime("%d %b %Y %H:%M")


def idx_at(bars, t):
    """index of the bar of `bars` containing time t (start <= t < end)."""
    t = np.datetime64(ts(t).tz_convert("UTC").tz_localize(None))
    return int(np.clip(np.searchsorted(bars.end, t, side="right"), 0, bars.n - 1))


def candles(ax, bars, a, b):
    xs = np.arange(a, b)
    o, h, l, c = bars.o[a:b], bars.h[a:b], bars.l[a:b], bars.c[a:b]
    col = np.where(c >= o, UP, DN)
    ax.vlines(xs, l, h, colors=col, linewidth=1.0, zorder=2)
    body = np.maximum(np.abs(c - o), (h - l).max() * 0.002 if len(h) else 0)
    ax.bar(xs, body, bottom=np.minimum(o, c), width=0.68, color=col, edgecolor=col, linewidth=0.6, zorder=3)


def date_ticks(ax, bars, a, b, tf):
    n = b - a
    step = max(1, n // (6 if tf in ("D", "W", "M") else 8))
    ticks = list(range(a, b, step))
    f = "%d %b\n%Y" if tf in ("D", "W", "M") else "%d %b\n%H:%M"
    ax.set_xticks(ticks)
    ax.set_xticklabels([ts(bars.end[k] if tf in ("D", "W", "M") else bars.start[k]).strftime(f) for k in ticks], fontsize=8.5, rotation=0)


def tag(ax, x, y, s, color, ha="left", va="center", size=9, weight="normal"):
    ax.text(x, y, s, color=color, fontsize=size, ha=ha, va=va, weight=weight, zorder=9,
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=color, lw=0.8, alpha=0.93))


def style(ax):
    ax.set_facecolor("white")
    ax.grid(True, color="#eceff1", linewidth=0.7, zorder=0)
    for s in ax.spines.values():
        s.set_color("#b0bec5")
    ax.yaxis.tick_right()
    ax.tick_params(colors="#263238", labelsize=8.5)


# ------------------------------------------------------------------ one chart
def describe(t, m, v, pair, F):
    pip = pip_size(pair)
    long = t["dir"] > 0
    K = m["K"]
    B, L, E = m["B"], m["L"], t["tf_e"]
    side = "above" if long else "below"
    lines = []
    fresh = "fresh" if not m["flags"].get("not_fresh") else "already used"
    lines.append(f"1. {TFN[B]} {KIND[K['kind']]} key level {F(K['price'])} (formed {day(K['t_form'])}, {fresh}) was tapped by the {TFN[B].lower()} "
                 f"candle of {day(m['rej_end'])}, which closed back {side} it (rejection close).")
    ref = m["R2"] if (m["same_candle"] and m["R2"] and abs(m["R2"]["price"] - m["broken_level"]) < 1e-12) else m["R"]
    pa = m["periods_after"]
    when = "the same period as the rejection" if pa == 0 else "the next period" if pa == 1 else f"{pa} periods after the rejection"
    lines.append(f"2. {L} broke the last {PIV[ref['kind']]} {F(m['broken_level'])} before the tap with a close on {day(m['confirm_end'], L)} UTC "
                 f"({when} -> storyline grade {m['grade']}" + (", CHoCH seen first" if m["flags"].get("choch_first") else "")
                 + (", sweep before break" if m["flags"].get("sweep_before_break") else "") + ").")
    b = v["brk"]
    z = v["zone"]
    if b is not None:
        lines.append(f"3. {E} close broke {E} swing {F(b['level'])} ({b['kind']}) -> continuation zone = body of the last {E} "
                     f"{'V' if long else 'A'}-shape origin {F(z[0])}-{F(z[1])}; limit order at its {'top' if long else 'bottom'} edge {F(z[1] if long else z[0])}.")
    stop_p = abs(t["entry"] - t["stop"]) / pip
    tgt_p = abs(t["target"] - t["entry"]) / pip
    tk = {"story": "storyline final target", "nearest": "nearest un-swept liquidity", "further": "first liquidity paying min RR"}.get(t.get("f_target_kind"), "target")
    lim = z[1] if long else z[0]
    if abs(lim - t["entry"]) > 1e-9:
        lines.append(f"   Price was already through the limit when the order went live: filled at that M15 bar's open {F(t['entry'])}.")
    lines.append(f"4. SL {'below' if long else 'above'} the zone wick + buffer: {F(t['stop'])} ({stop_p:.1f} pips).  TP = {tk} {F(t['target'])} "
                 f"(+{tgt_p:.1f} pips).  RR {tgt_p / stop_p:.1f}" + (f" from the fill (planned {t['planned_rr']:.1f} from the limit)." if abs(lim - t["entry"]) > 1e-9 else "."))
    dirs = v["dirs"]
    agree = [tf for tf in ("M", "W", "D", "4H") if dirs.get(tf) == t["dir"]]
    dd = ", ".join(f"{tf} {'up' if dirs.get(tf, 0) > 0 else 'down' if dirs.get(tf, 0) < 0 else 'flat'}" for tf in ("M", "W", "D", "4H"))
    extra = [s for k, s in (("f_inducement", "inducement swept"), ("f_entry_on_htf_kl", "entry on higher-TF level"), ("f_overlap", "level overlap"),
                            ("f_counter_monthly", "counter monthly")) if t.get(k)]
    lines.append(f"5. Alignment {len(agree)}/4 ({dd}).  Entry grade {t['grade']} (score {t['score']})" + (f"; {', '.join(extra)}" if extra else "") + ".")
    why = {"target": "TP hit", "stop": "SL hit", "breakeven": "BE stop"}[t["reason"]]
    lines.append(f"6. Filled {day(t['entry_time'], '4H')} UTC at {F(t['entry'])}; {why} {day(t['exit_time'], '4H')} UTC at {F(t['exit'])} -> {t['r']:+.2f} R"
                 + ("  (stop and target inside one M15 bar: booked stop-first)" if t.get("ambiguous") else "") + ".")
    return lines, agree


def draw(t, m, v, mtf, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    pair = t["pair"]
    F, pip = fmt(pair), pip_size(pair)
    long = t["dir"] > 0
    B, L, E = m["B"], m["L"], t["tf_e"]
    K = m["K"]
    win = t["r"] > 0
    lines, agree = describe(t, m, v, pair, F)

    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor="white")
    gs = fig.add_gridspec(2, 2, width_ratios=[1, 1.55], height_ratios=[3.0, 1.12], left=0.02, right=0.955, top=0.9, bottom=0.025, hspace=0.2, wspace=0.11)
    axL, axR, axT = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1]), fig.add_subplot(gs[1, :])
    nd = "yes" if m["flags"].get("next_period") else "no (same period)" if m["periods_after"] == 0 else "no (late)"
    why = {"target": "TP", "stop": "SL", "breakeven": "BE"}[t["reason"]]
    fig.suptitle(f"{pair}  {'LONG' if long else 'SHORT'}   {B} storyline -> {E} entry   grade {t['grade']} (story {m['grade']})   "
                 f"align {len(agree)}/4 [{' '.join(agree) or '-'}]   next-day: {nd}   outcome {why} {t['r']:+.2f} R",
                 fontsize=14, weight="bold", color="#1b5e20" if win else "#b71c1c", x=0.02, ha="left", y=0.965)

    # ---------------- left: origin TF
    Bb = mtf[B]
    rj = m["rej_idx"]
    xe = idx_at(Bb, t["exit_time"])
    b1 = min(Bb.n, max(rj + 10, xe + 3))
    a1 = max(0, b1 - 60)
    style(axL)
    candles(axL, Bb, a1, b1)
    kx = max(K["form_idx"] - 1, a1)
    axL.hlines(K["price"], kx, b1 - 0.5, colors="#1565c0", linewidth=1.8, zorder=4)
    if K["form_idx"] - 1 >= a1:
        axL.axvspan(K["form_idx"] - 1.45, K["form_idx"] + 0.45, color="#1565c0", alpha=0.07, zorder=1)
    tag(axL, a1 + 0.5, K["price"], f"{TFN[B]} {KIND[K['kind']]} KL {F(K['price'])}\nformed {day(K['t_form'])}" + (" (off chart)" if K["form_idx"] - 1 < a1 else ""),
        "#1565c0", va="bottom" if long else "top", size=9)
    axL.axvspan(rj - 0.5, rj + 0.5, color="#fbc02d", alpha=0.28, zorder=1)
    ext = Bb.l[rj] if long else Bb.h[rj]
    axL.annotate(f"tap + rejection close\n{F(Bb.c[rj])}  ({day(m['rej_end'])})", xy=(rj, ext), xytext=(rj - 0.5, ext - (1 if long else -1) * 0.06 * (Bb.h[a1:b1].max() - Bb.l[a1:b1].min())),
                 fontsize=9, ha="right", va="top" if long else "bottom", color="#e65100", zorder=9,
                 arrowprops=dict(arrowstyle="->", color="#e65100", lw=1.2), bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#e65100", lw=0.8))
    xi = idx_at(Bb, t["entry_time"])
    axL.axvspan(xi - 0.5, xe + 0.5, color="#90a4ae", alpha=0.18, zorder=1)
    axL.text(xi, axL.get_ylim()[1], " trade", fontsize=8.5, color="#455a64", va="top", ha="left")
    axL.hlines(t["target"], xi - 0.5, xe + 0.5, colors=UP, linewidth=1.4, linestyles="--", zorder=4)
    axL.hlines(t["stop"], xi - 0.5, xe + 0.5, colors=DN, linewidth=1.4, linestyles="--", zorder=4)
    ylo = min(Bb.l[a1:b1].min(), t["stop"], t["target"], K["price"])
    yhi = max(Bb.h[a1:b1].max(), t["stop"], t["target"], K["price"])
    pad = (yhi - ylo) * 0.05
    axL.set_ylim(ylo - pad, yhi + pad)
    axL.set_xlim(a1 - 1, b1 + 0.5)
    date_ticks(axL, Bb, a1, b1, B)
    axL.set_title(f"{TFN[B]} (origin TF): key level, tap and rejection close", fontsize=11, loc="left", color="#263238")

    # ---------------- right: entry TF
    Eb, Lb = mtf[E], mtf[L]
    ref_idx = m["R"]["idx"] if not (m["R2"] and abs(m["R2"]["price"] - m["broken_level"]) < 1e-12) else m["R2"]["idx"]
    ref = m["R"] if ref_idx == m["R"]["idx"] else m["R2"]
    lend = lambda j: Lb.end[j] - np.timedelta64(1, "m")          # last entry-TF bar inside L bar j (its close)
    r_x = idx_at(Eb, lend(ref_idx))
    c_x = idx_at(Eb, lend(m["confirm_idx"]))
    tap_x = idx_at(Eb, Lb.start[min(m["tap_idx"], Lb.n - 1)])
    rej_a, rej_b = idx_at(Eb, Bb.start[rj]), idx_at(Eb, Bb.end[rj] - np.timedelta64(1, "m"))
    sig_x = v["i"]
    pv_x = v["pv_idx"] if v["pv_idx"] is not None else sig_x
    ent_x, ex_x = idx_at(Eb, t["entry_time"]), idx_at(Eb, t["exit_time"])
    MAXP = 70                                                   # entry-TF candles shown after the entry; a later exit is marked at the right edge
    far_exit = ex_x > ent_x + MAXP
    x_vis = min(ex_x, ent_x + MAXP)
    a2, b2 = min(r_x, tap_x, pv_x, c_x) - 6, max(x_vis, ent_x + 8) + 6
    if b2 - a2 < 80:
        need = 80 - (b2 - a2)
        a2 -= int(need * 0.55); b2 += need - int(need * 0.55)
    if b2 - a2 > 170:
        a2 = min(max(a2, b2 - 170), pv_x - 5)
    a2, b2 = max(0, a2), min(Eb.n, b2)
    style(axR)
    candles(axR, Eb, a2, b2)
    span = Eb.h[a2:b2].max() - Eb.l[a2:b2].min()
    # rejection candle window and key level
    axR.axvspan(max(rej_a, a2) - 0.5, rej_b + 0.5, color="#fbc02d", alpha=0.16, zorder=1, label=f"{TFN[B].lower()} rejection candle ({day(m['rej_end'])})")
    axR.hlines(K["price"], a2 - 0.5, b2 - 0.5, colors="#1565c0", linewidth=1.3, linestyles=(0, (6, 3)), zorder=4,
               label=f"{TFN[B]} {KIND[K['kind']]} key level {F(K['price'])}")
    # storyline breakout reference (L TF) and breakout close
    axR.hlines(m["broken_level"], max(r_x, a2) - 0.4, c_x + 0.4, colors="#ef6c00", linewidth=2.2, zorder=5,
               label=f"{L} breakout reference: last {PIV[ref['kind']]} {F(m['broken_level'])}" + (" (formed off chart)" if r_x < a2 else ""))
    cy = Lb.c[m["confirm_idx"]]
    axR.plot([c_x], [cy], ls="none", marker="*", markersize=16, color="#ef6c00", markeredgecolor="black", markeredgewidth=0.6, zorder=8,
             label=f"{L} breakout close {F(cy)} ({day(m['confirm_end'], L)})" + (" (off chart)" if c_x < a2 else ""))
    # entry-TF BOS that armed the zone (when it is not the storyline breakout itself)
    b = v["brk"]
    if b is not None and not (E == L and b["idx"] == m["confirm_idx"]):
        axR.hlines(b["level"], max(b["level_idx"], a2) - 0.4, sig_x + 0.4, colors="#6a1b9a", linewidth=1.6, linestyles="-.", zorder=5,
                   label=f"{E} swing {F(b['level'])} broken ({b['kind']})")
        axR.plot([sig_x], [Eb.c[sig_x]], ls="none", marker="D", markersize=8, color="#6a1b9a", markeredgecolor="white", zorder=8,
                 label=f"{E} break close {F(Eb.c[sig_x])}: zone armed, order placed")
    # entry zone
    z = v["zone"]
    axR.add_patch(Rectangle((pv_x - 0.45, z[0]), max(ent_x, sig_x) - pv_x + 0.9, max(z[1] - z[0], 1e-9), fc="#42a5f5", ec="#1565c0", alpha=0.3, lw=1.2, zorder=3,
                            label=f"{E} entry zone (origin body) {F(z[0])}-{F(z[1])}"))
    ylo = min(Eb.l[a2:b2].min(), t["stop"], t["target"], m["broken_level"])
    yhi = max(Eb.h[a2:b2].max(), t["stop"], t["target"], m["broken_level"])
    if Eb.l[a2:b2].min() - (yhi - ylo) * 0.3 < K["price"] < Eb.h[a2:b2].max() + (yhi - ylo) * 0.3:
        ylo, yhi = min(ylo, K["price"]), max(yhi, K["price"])
    pad = (yhi - ylo) * 0.06
    axR.set_ylim(ylo - pad, yhi + pad)
    yr = yhi - ylo + 2 * pad
    # position box
    x0, x1 = ent_x - 0.45, max(x_vis, ent_x + 8) + 0.45
    w = x1 - x0
    axR.add_patch(Rectangle((x0, min(t["entry"], t["target"])), w, abs(t["target"] - t["entry"]), fc=UP, alpha=0.16, ec=UP, lw=1, zorder=2))
    axR.add_patch(Rectangle((x0, min(t["entry"], t["stop"])), w, abs(t["stop"] - t["entry"]), fc=DN, alpha=0.22, ec=DN, lw=1, zorder=2))
    axR.hlines(t["entry"], x0, x1, colors="#37474f", linewidth=1.2, zorder=6)
    tp_p, sl_p = abs(t["target"] - t["entry"]) / pip, abs(t["stop"] - t["entry"]) / pip
    xl = x1 + 0.6
    tag(axR, xl, t["target"], f"TP {F(t['target'])}  +{tp_p:.1f} pips", "#1b5e20", size=9, weight="bold")
    lim = v["zone"][1] if long else v["zone"][0]
    etxt = f"Entry {F(t['entry'])}   RR {tp_p / sl_p:.1f}" + (f"\n(limit {F(lim)}: RR {t['planned_rr']:.1f})" if abs(lim - t["entry"]) > 1e-9 else "")
    stxt = f"SL {F(t['stop'])}  -{sl_p:.1f} pips"
    sgn = 1 if long else -1                                       # target side
    if abs(t["stop"] - t["entry"]) < 0.07 * yr:                   # stop too close to the entry for two tags: stack them on the stop side
        tag(axR, xl, t["entry"] + sgn * 0.004 * yr, etxt, "#37474f", size=9, weight="bold", va="bottom" if long else "top")
        tag(axR, xl, t["stop"] - sgn * 0.004 * yr, stxt, "#b71c1c", size=9, weight="bold", va="top" if long else "bottom")
    else:
        tag(axR, xl, t["entry"], etxt, "#37474f", size=9, weight="bold")
        tag(axR, xl, t["stop"], stxt, "#b71c1c", size=9, weight="bold")
    axR.plot([ent_x], [t["entry"]], marker="^" if long else "v", markersize=11, color="#37474f", zorder=8)
    axR.axvline(sig_x + 0.5, color="#78909c", linestyle=":", linewidth=1, zorder=1)
    axR.text(sig_x + 0.6, 0.0, " order placed", transform=axR.get_xaxis_transform(), fontsize=8, color="#546e7a", va="bottom")
    ec = "#1b5e20" if t["reason"] == "target" else "#b71c1c" if t["reason"] == "stop" else "#f57f17"
    up = t["exit"] > t["entry"]
    if far_exit:
        axR.plot([x1 - 0.2], [t["exit"]], marker=">", markersize=13, color=ec, zorder=9)
        tag(axR, x1 - 1.2, t["exit"] - (1 if up else -1) * 0.02 * yr, f"{why} hit later: {day(t['exit_time'], '4H')}\n"
            f"{ex_x - ent_x} {E} candles after entry (off chart)  {t['r']:+.2f} R", ec, ha="right", va="top" if up else "bottom", size=9, weight="bold")
    else:
        axR.plot([ex_x], [t["exit"]], marker="X", markersize=14, color=ec, markeredgecolor="white", zorder=9)
        tag(axR, ex_x - 0.8, t["exit"] + (1 if up else -1) * 0.025 * yr,
            f"{why} {day(t['exit_time'], '4H')}  {t['r']:+.2f} R", ec, ha="right", va="bottom" if up else "top", size=9, weight="bold")
    axR.set_xlim(a2 - 1, b2 + 0.1 * (b2 - a2) + 12)
    date_ticks(axR, Eb, a2, b2, E)
    axR.legend(loc="best", fontsize=8.6, framealpha=0.93, edgecolor="#b0bec5", borderpad=0.5, labelspacing=0.45)
    axR.set_title(f"{E} (entry TF): breakout, entry zone, position and exit  -  times UTC", fontsize=11, loc="left", color="#263238")

    # ---------------- storyline text
    axT.axis("off")
    axT.add_patch(Rectangle((0, 0), 1, 1, transform=axT.transAxes, fc="#f5f7f8", ec="#b0bec5", lw=1))
    axT.text(0.008, 0.93, "Storyline the engine saw", fontsize=10.5, weight="bold", va="top", color="#263238", transform=axT.transAxes)
    axT.text(0.008, 0.78, "\n".join(textwrap.fill(x, 205, subsequent_indent="   ") for x in lines), fontsize=9.6, va="top", color="#263238", transform=axT.transAxes, linespacing=1.32)
    fig.savefig(path, dpi=100, facecolor="white")
    plt.close(fig)
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", default=os.path.join(HERE, "setups"))
    ap.add_argument("--n", type=int, default=12, help="winners and losers each")
    a = ap.parse_args()
    pairs = sorted(f[:6] for f in os.listdir(BARS) if f.endswith("_M15.csv.gz"))
    with Pool(4) as pool:
        res = dict(zip(pairs, pool.map(run_pair, pairs)))
    allt = pd.concat([r["trades"] for r in res.values() if len(r["trades"])], ignore_index=True)
    print(f"{len(allt)} trades, {int((allt.r > 0).sum())} winners, on {allt.pair.nunique()} pairs")
    sel = pick(allt, a.seed, a.n)
    os.makedirs(a.out, exist_ok=True)
    for f in os.listdir(a.out):
        if f.endswith(".png"):
            os.remove(os.path.join(a.out, f))
    mtf_cache, rows = {}, []
    for k, t in enumerate(sel, 1):
        pair = t["pair"]
        if pair not in mtf_cache:
            mtf_cache.clear()
            mtf_cache[pair] = Engine(pair, load_bars(os.path.join(BARS, f"{pair}_M15.csv.gz")), CONFIG).mtf
        m, v = res[pair]["mach"][t["story"]], res[pair]["viz"][t["order"]]
        name = f"{k:02d}_{pair}_{t['entry_time']:%Y-%m-%d}_{'win' if t['r'] > 0 else 'loss'}.png"
        draw(t, m, v, mtf_cache[pair], os.path.join(a.out, name))
        agree = [tf for tf in ("M", "W", "D", "4H") if v["dirs"].get(tf) == t["dir"]]
        rows.append(f"| {k:02d} | [{name}]({name}) | {pair} | {'long' if t['dir'] > 0 else 'short'} | {m['B']} -> {t['tf_e']} | {t['grade']} / {m['grade']} | "
                    f"{len(agree)}/4 {' '.join(agree)} | {'yes' if m['flags'].get('next_period') else 'no'} | {t['planned_rr']:.1f} | "
                    f"{ {'target': 'TP', 'stop': 'SL', 'breakeven': 'BE'}[t['reason']]} | {t['r']:+.2f} |")
        print(name)
    with open(os.path.join(a.out, "INDEX.md"), "w") as f:
        f.write(f"# kk2 engine setups: {len(sel)} random trades ({a.n} winners, {a.n} losers)\n\n"
                f"Engine: `TAUGHT` (4H + 2H entries, M15 data and execution, target_mode='story') with graded alignment "
                f"(gate_mode='grade', min_align_score=2). {len(allt)} trades on {allt.pair.nunique()} symbols, 2022-12 .. 2026-12.\n"
                f"Random draw: seed {a.seed}, 12 winners and 12 losers by M15 outcome, one pair per chart where possible, at most 3 per year per outcome "
                f"(`python -m kk2.viz.plot_setups --seed {a.seed}`). Times UTC. Grade = entry grade / storyline grade.\n\n"
                "| # | chart | pair | dir | story -> entry TF | grade | alignment (agreeing TFs) | next-day | planned RR | exit | R |\n"
                "|---|---|---|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")


if __name__ == "__main__":
    main()
