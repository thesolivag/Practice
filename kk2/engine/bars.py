"""Resampling H1 -> 4H / D / 3D / W / M with NO lookahead.

Boundary rule (verified on the data, spec/03 s0.2 / spec/01 s9): FX trading day rolls at 17:00 America/New_York
(21:00 UTC in US summer time, 22:00 UTC in winter - the H1 files open Sunday at exactly that hour and the last
Friday bar starts 20:00/21:00 UTC).  We shift local NY wall-clock by +7h so a trading day is a calendar day
[00:00, 24:00) of the shifted clock; the Sunday-evening session therefore belongs to Monday.
  4H : floor of shifted clock to 4h (bars start 17,21,01,05,09,13 NY).
  D  : shifted calendar day.      W : Monday-labelled shifted week (Sun 17:00 NY .. Fri 17:00 NY).
  3D : consecutive groups of 3 weekday labels (ordinal anchored 1970-01-05, TradingView-like; optional).
  M  : shifted calendar month; closes with the last weekday of the month.
Every bar carries `end` = nominal close time (UTC, from the calendar, not from data presence).  A bar is visible
only when end <= current time; bars whose nominal end lies beyond the last H1 bar in the data are dropped, so
truncating the data never alters earlier bars.  [spec/01 s0 "bar still forming is never a break"]
"""
import numpy as np
import pandas as pd

NY = "America/New_York"
SHIFT = pd.Timedelta(hours=7)
H1 = pd.Timedelta(hours=1)
TFS = ("1H", "2H", "4H", "D", "3D", "W", "M")
TF_ORDER = {"M": 0, "W": 1, "3D": 2, "D": 3, "4H": 4, "2H": 5, "1H": 6}   # higher TF first at equal close time


def load_h1(path) -> pd.DataFrame:
    d = pd.read_csv(path)
    d["time"] = pd.to_datetime(d["time"], utc=True)
    d = d.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    return d[["time", "open", "high", "low", "close"]]


def _shift_clock(times: pd.Series):
    utc = times.dt.tz_convert("UTC")
    loc = utc.dt.tz_convert(NY)
    off = loc.dt.tz_localize(None) - utc.dt.tz_localize(None)
    return loc.dt.tz_localize(None) + SHIFT, off


def _ord_to_date(o: int):
    """weekday ordinal -> Monday-based date (anchor 1970-01-05)."""
    return pd.Timestamp("1970-01-05") + pd.Timedelta(days=int(o // 5) * 7 + int(o % 5))


def resample(h1: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Return closed bars of `tf` as DataFrame[start,end,open,high,low,close,n] (UTC tz-aware start/end)."""
    if tf not in TFS:
        raise ValueError(tf)
    t = h1["time"]
    last_end = t.iloc[-1] + H1
    if tf == "1H":
        out = pd.DataFrame({"start": t, "end": t + H1, "open": h1["open"], "high": h1["high"],
                            "low": h1["low"], "close": h1["close"], "n": 1})
        return out.reset_index(drop=True)
    S, off = _shift_clock(t)
    day = S.dt.floor("D")
    if tf == "4H":
        key = S.dt.floor("4h")
        end_s = key + pd.Timedelta(hours=4)
    elif tf == "2H":                                         # spec/05 B: two 2H bars per 4H bar, same shifted clock
        key = S.dt.floor("2h")
        end_s = key + pd.Timedelta(hours=2)
    elif tf == "D":
        key = day
        end_s = key + pd.Timedelta(days=1)
    elif tf == "W":
        key = day - pd.to_timedelta(day.dt.dayofweek, unit="D")
        end_s = key + pd.Timedelta(days=5)
    elif tf == "3D":
        days = (day - pd.Timestamp("1970-01-05")).dt.days
        wd = (days // 7) * 5 + np.minimum(days % 7, 4)      # weekend labels cannot occur; clamp defensively
        g = wd // 3
        key = g.map(lambda x: _ord_to_date(x * 3))
        end_s = g.map(lambda x: _ord_to_date(x * 3 + 2) + pd.Timedelta(days=1))
    else:  # M
        key = day - pd.to_timedelta(day.dt.day - 1, unit="D")
        def month_end(k):
            nxt = (k + pd.offsets.MonthBegin(1))
            e = nxt - pd.Timedelta(days=1)
            while e.dayofweek >= 5:
                e -= pd.Timedelta(days=1)
            return e + pd.Timedelta(days=1)
        uniq = {k: month_end(k) for k in key.unique()}
        end_s = key.map(uniq)
    df = pd.DataFrame({"key": key.values, "end_s": end_s.values, "time": t.values, "off": off.values,
                       "o": h1["open"].values, "h": h1["high"].values, "l": h1["low"].values,
                       "c": h1["close"].values})
    g = df.groupby("key", sort=True)
    agg = pd.DataFrame({
        "start": g["time"].first(), "end_s": g["end_s"].first(), "off": g["off"].last(),
        "open": g["o"].first(), "high": g["h"].max(), "low": g["l"].min(), "close": g["c"].last(),
        "n": g["o"].size()})
    agg["start"] = pd.to_datetime(agg["start"], utc=True)
    end = pd.to_datetime(agg["end_s"]) - SHIFT - pd.to_timedelta(agg["off"])
    agg["end"] = end.dt.tz_localize("UTC")
    agg = agg[agg["end"] <= last_end]
    return agg[["start", "end", "open", "high", "low", "close", "n"]].reset_index(drop=True)


class TFBars:
    """numpy view of closed bars of one TF."""
    def __init__(self, tf, df):
        self.tf = tf
        self.df = df
        self.start = df["start"].values.astype("datetime64[ns]")
        self.end = df["end"].values.astype("datetime64[ns]")
        self.o = df["open"].values.astype(float)
        self.h = df["high"].values.astype(float)
        self.l = df["low"].values.astype(float)
        self.c = df["close"].values.astype(float)
        self.n = len(df)

    def visible(self, t) -> int:
        """number of bars closed at or before time t (no lookahead)."""
        return int(np.searchsorted(self.end, np.datetime64(pd.Timestamp(t).tz_convert("UTC").tz_localize(None)), side="right"))

    def count_ended_before(self, t64) -> int:
        return int(np.searchsorted(self.end, t64, side="left"))


def build_mtf(h1: pd.DataFrame, tfs=("1H", "4H", "D", "W", "M")) -> dict:
    return {tf: TFBars(tf, resample(h1, tf)) for tf in tfs}
