#!/usr/bin/env python3
"""Research plan ideas 1-4, 6, 8 on cTrader H1 history (findings/RESEARCH_PLAN.md).

Everything is measured as daily % returns of a volatility-sized position (10% annual vol target per
market), after costs. Parameters are fixed in advance or chosen on BUILD only.
Usage: python tools/research2.py [data_dir]   (expects <SYM>_H1.csv.gz)
Writes findings/research2_*.csv and prints the tables.
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "h1")
OUT = os.path.join(ROOT, "findings")
COST = {"EURUSD": 0.00008, "GBPUSD": 0.00012, "USDJPY": 0.012, "AUDUSD": 0.0001, "USDCAD": 0.00012,
        "USDCHF": 0.00012, "NZDUSD": 0.00012, "XAUUSD": 0.25, "XAGUSD": 0.03, "US500": 0.6, "USTEC": 2.0,
        "US30": 2.5, "DE40": 1.5, "UK100": 1.2, "JP225": 8.0, "XTIUSD": 0.04}
INDICES = ["US500", "USTEC", "US30", "DE40", "UK100", "JP225"]
SPLITS = {"build": ("2015-01-01", "2021-01-01"), "validate": ("2021-01-01", "2024-01-01"),
          "holdout": ("2024-01-01", "2026-12-05")}
VOL_TGT = 0.10


# ----------------------------------------------------------------------------- data
def load(sym):
    p = os.path.join(DATA, f"{sym}_H1.csv.gz")
    if not os.path.exists(p):
        return None
    h = pd.read_csv(p, usecols=["time", "open", "high", "low", "close"], parse_dates=["time"]).set_index("time")
    h = h[~h.index.duplicated()].sort_index()
    d = h.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    d = d[d.index.dayofweek < 5]
    return h, d


def vol_weight(d):
    """Position size (fraction of equity per unit of exposure) for a 10% annual vol target, from
    the previous 60 days only; capped at 5x."""
    r = d.close.pct_change()
    v = r.rolling(60, min_periods=40).std().shift(1) * np.sqrt(252)
    return (VOL_TGT / v).clip(upper=5.0)


def run_position(d, pos, sym):
    """Daily strategy return for a target position pos (in {-1,0,1} or fractional), decided at the
    previous close and held over the day; costs on every change of position."""
    r = d.close.pct_change().fillna(0)
    w = vol_weight(d)
    expo = (pos.shift(1) * w.shift(0)).fillna(0)  # pos decided at t-1 close, size from data to t-1
    turn = expo.diff().abs().fillna(expo.abs())
    cost = turn * COST[sym] / d.close.shift(1).bfill()
    return expo * r - cost


# ----------------------------------------------------------------------------- ideas
def tsmom(d, look):
    m = d.close / d.close.shift(look) - 1
    return np.sign(m)


def donchian(d, n):
    hi, lo = d.high.rolling(n).max().shift(1), d.low.rolling(n).min().shift(1)
    xhi, xlo = d.high.rolling(n // 2).max().shift(1), d.low.rolling(n // 2).min().shift(1)
    pos, p = np.zeros(len(d)), 0
    c = d.close.values
    for i in range(len(d)):
        if p == 1 and c[i] < xlo.iloc[i]:
            p = 0
        elif p == -1 and c[i] > xhi.iloc[i]:
            p = 0
        if p <= 0 and c[i] > hi.iloc[i]:
            p = 1
        elif p >= 0 and c[i] < lo.iloc[i]:
            p = -1
        pos[i] = p
    return pd.Series(pos, d.index)


def rsi(c, n):
    ch = c.diff()
    up, dn = ch.clip(lower=0).ewm(alpha=1 / n).mean(), (-ch.clip(upper=0)).ewm(alpha=1 / n).mean()
    return 100 - 100 / (1 + up / dn)


def mean_rev(d, thr=10):
    """Connors RSI(2): long when RSI2 < thr and close > SMA200; exit when close > SMA5."""
    r2, s200, s5 = rsi(d.close, 2), d.close.rolling(200).mean(), d.close.rolling(5).mean()
    pos, p = np.zeros(len(d)), 0
    for i in range(len(d)):
        if p and d.close.iloc[i] > s5.iloc[i]:
            p = 0
        if not p and r2.iloc[i] < thr and d.close.iloc[i] > s200.iloc[i]:
            p = 1
        pos[i] = p
    return pd.Series(pos, d.index)


def turn_of_month(d):
    """Long over the last trading day of the month and the first 3 of the next. The position held
    over day t is decided at t-1, so mark the days to be held."""
    idx = d.index
    ym = idx.year * 12 + idx.month
    s = pd.Series(ym, idx)
    first_rank = s.groupby(s).cumcount()  # 0 = first trading day
    last_rank = s.groupby(s).cumcount(ascending=False)  # 0 = last trading day
    hold = ((last_rank == 0) | (first_rank <= 2)).astype(float)
    return hold.shift(-1).fillna(0)  # run_position shifts by one day


def dow(d, build_end):
    """Sign of the average weekday return on BUILD, then trade that sign every day."""
    r = d.close.pct_change()
    b = r[r.index < build_end]
    sign = np.sign(b.groupby(b.index.dayofweek).mean())
    held = pd.Series(d.index.dayofweek, d.index).map(sign).fillna(0)
    return held.shift(-1).fillna(0)


# ----------------------------------------------------------------------------- metrics
def metrics(r):
    r = r.dropna()
    if len(r) < 20 or r.std() == 0:
        return dict(days=len(r))
    eq = (1 + r).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    wk = (1 + r).resample("W").prod() - 1
    mo = (1 + r).resample("ME").prod() - 1
    active = r[r != 0]
    return dict(days=len(r), ann=round(r.mean() * 252 * 100, 2), vol=round(r.std() * np.sqrt(252) * 100, 1),
                sharpe=round(r.mean() / r.std() * np.sqrt(252), 2), t=round(r.mean() / r.std() * np.sqrt(len(r)), 2),
                green_d=round(100 * (active > 0).mean(), 1) if len(active) else np.nan,
                green_w=round(100 * (wk[wk != 0] > 0).mean(), 1), green_m=round(100 * (mo[mo != 0] > 0).mean(), 1),
                worst_d=round(r.min() * 100, 2), maxdd=round(dd * 100, 1))


def split_rows(name, sym, r):
    rows = []
    for k, (a, b) in SPLITS.items():
        rows.append(dict(idea=name, market=sym, split=k, **metrics(r[(r.index >= a) & (r.index < b)])))
    return rows


def yearly(r):
    return ((1 + r).groupby(r.index.year).prod() - 1).mul(100).round(1)


# ----------------------------------------------------------------------------- main
def main():
    data = {s: load(s) for s in COST}
    data = {s: v for s, v in data.items() if v is not None}
    print("markets:", {s: f"{v[1].index.min():%Y-%m}..{v[1].index.max():%Y-%m}" for s, v in data.items()})
    build_end = SPLITS["build"][1]
    rows, series = [], {}
    for sym, (h, d) in data.items():
        ideas = {f"tsmom_{L}": tsmom(d, L) for L in (21, 63, 126, 252)}
        ideas.update({f"donchian_{n}": donchian(d, n) for n in (20, 55)})
        ideas["dow"] = dow(d, build_end)
        if sym in INDICES:
            ideas["meanrev_rsi2"] = mean_rev(d)
            ideas["turn_of_month"] = turn_of_month(d)
        for name, pos in ideas.items():
            r = run_position(d, pos, sym)
            series[(name, sym)] = r
            rows += split_rows(name, sym, r)
    T = pd.DataFrame(rows)
    os.makedirs(OUT, exist_ok=True)
    T.to_csv(os.path.join(OUT, "research2_by_market.csv"), index=False)
    # equal-weight portfolio per idea across the markets it applies to
    port = {}
    for name in sorted({k[0] for k in series}):
        S = pd.DataFrame({k[1]: v for k, v in series.items() if k[0] == name}).fillna(0)
        port[name] = S.mean(axis=1) * np.sqrt(S.shape[1])  # ~ keep 10% vol if markets uncorrelated
    P = pd.DataFrame([row for n, r in port.items() for row in split_rows(n, "PORTFOLIO", r)])
    P.to_csv(os.path.join(OUT, "research2_portfolio.csv"), index=False)
    pd.set_option("display.width", 220)
    print("\n=== Portfolio per idea (all markets, equal risk) ===")
    print(P.drop(columns=["market"]).to_string(index=False))
    print("\n=== Per market: Sharpe build / validate / holdout ===")
    W = T.pivot_table(index=["idea", "market"], columns="split", values="sharpe").reindex(columns=["build", "validate", "holdout"])
    print(W.to_string())
    print("\n=== Portfolio per idea, % per year ===")
    print(pd.DataFrame({n: yearly(r) for n, r in port.items()}).T.to_string())
    pd.to_pickle(port, os.path.join(OUT, "research2_port.pkl"))


if __name__ == "__main__":
    main()
