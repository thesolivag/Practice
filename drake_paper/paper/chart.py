"""TradingView-style 3-minute chart of one trade, with the long/short position box (entry, SL zone, TP zone).

trade_png(D, ...) -> PNG bytes, or None if matplotlib is missing or there are no bars. D is the live engine's
research.Data (M1 bars, t in chart minutes, D.bars[3] = 3-minute bars). Times passed in are chart minutes.
"""
from __future__ import annotations

import io

import numpy as np

BG, GRID, TXT = "#131722", "#1e222d", "#b2b5be"
UP, DOWN = "#089981", "#f23645"
TP_FILL, SL_FILL = "#089981", "#f23645"


def _hhmm(m):
    m = int(m) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def trade_png(D, side, entry, sl, tp, t_fill, t_close=None, exit_px=None, title="", subtitle="",
              before=90, after=30, tf=3, pending=False):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Rectangle
    except Exception:
        return None
    B = D.bars[tf]
    t_end_trade = t_close if t_close is not None else int(D.t[-1]) + 1
    if pending:  # order not filled yet: box starts at the last bar and points 30 min ahead
        t_fill = int(D.t[-1]) + 1
        t_end_trade = t_fill + 30
    lo_t = t_fill - before
    hi_t = min(int(D.t[-1]) + 1, t_end_trade + after) if t_close is not None else int(D.t[-1]) + 1
    k = (B["t"] >= lo_t // tf * tf) & (B["t"] <= hi_t)
    if k.sum() < 3:
        return None
    t, o, h, l, c = B["t"][k], B["o"][k], B["h"][k], B["l"][k], B["c"][k]

    fig, ax = plt.subplots(figsize=(11, 6), dpi=110)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    w = tf * 0.7
    for ti, oi, hi, li, ci in zip(t, o, h, l, c):
        col = UP if ci >= oi else DOWN
        ax.vlines(ti + tf / 2, li, hi, color=col, linewidth=1)
        ax.add_patch(Rectangle((ti + tf / 2 - w / 2, min(oi, ci)), w, max(abs(ci - oi), 0.02), color=col, linewidth=0))

    # position tool box
    x0, x1 = t_fill, max(t_end_trade, t_fill + 2 * tf)
    ax.add_patch(Rectangle((x0, min(entry, tp)), x1 - x0, abs(tp - entry), color=TP_FILL, alpha=0.22, linewidth=0))
    ax.add_patch(Rectangle((x0, min(entry, sl)), x1 - x0, abs(sl - entry), color=SL_FILL, alpha=0.22, linewidth=0))
    ls = "--" if pending else "-"
    ax.hlines(entry, x0, x1, color="#d1d4dc", linewidth=1.2, linestyles=ls)
    ax.hlines([tp], x0, x1, color=TP_FILL, linewidth=0.8, linestyles=ls)
    ax.hlines([sl], x0, x1, color=SL_FILL, linewidth=0.8, linestyles=ls)
    if pending:
        last = c[-1]
        ax.hlines(last, t[0], x1, color="#2962ff", linewidth=0.7, linestyles=":")
        ax.text(t[0], last, f" price {last:.2f}", color="#2962ff", fontsize=8, va="bottom")
    rr = abs(tp - entry) / abs(entry - sl) if entry != sl else 0
    lab = dict(fontsize=8, color="white", va="center", ha="left",
               bbox=dict(boxstyle="round,pad=0.25", linewidth=0))
    ax.text(x1 + 1, tp, f"TP {tp:.2f}  ({abs(tp - entry):.2f})", **{**lab, "bbox": {**lab["bbox"], "fc": TP_FILL}})
    ax.text(x1 + 1, entry, f"{'BUY' if side == 1 else 'SELL'}{' LIMIT' if pending else ''} {entry:.2f}  R:R {rr:.2f}",
            **{**lab, "bbox": {**lab["bbox"], "fc": "#2a2e39"}})
    ax.text(x1 + 1, sl, f"SL {sl:.2f}  ({abs(entry - sl):.2f})", **{**lab, "bbox": {**lab["bbox"], "fc": SL_FILL}})
    if not pending:
        ax.plot([t_fill], [entry], marker="^" if side == 1 else "v", color="#2962ff", markersize=9, zorder=5)
    if t_close is not None and exit_px is not None:
        ax.plot([t_close], [exit_px], marker="X", color="white", markersize=8, zorder=5)

    ylo = min(l.min(), sl, tp, entry)
    yhi = max(h.max(), sl, tp, entry)
    pad = (yhi - ylo) * 0.06 + 0.2
    ax.set_ylim(ylo - pad, yhi + pad)
    ax.set_xlim(t[0] - tf, max(t[-1] + tf, x1) + (max(hi_t, x1) - lo_t) * 0.18)
    ticks = np.arange((t[0] // 30 + 1) * 30, ax.get_xlim()[1], 30)
    ax.set_xticks(ticks)
    ax.set_xticklabels([_hhmm(x) for x in ticks])
    ax.yaxis.tick_right()
    ax.grid(color=GRID, linewidth=0.8)
    ax.tick_params(colors=TXT, labelsize=8)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.set_title(title, color="#d1d4dc", fontsize=11, loc="left")
    if subtitle:
        ax.text(0.0, -0.09, subtitle, transform=ax.transAxes, color=TXT, fontsize=8, ha="left")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()
