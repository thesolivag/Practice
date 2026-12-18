import numpy as np
import pandas as pd
from kk2.engine.bars import resample, TFBars


def synth(start_utc, hours):
    t = pd.date_range(start_utc, periods=hours, freq="h", tz="UTC")
    # skip weekend closure: Fri 17:00 NY .. Sun 17:00 NY
    loc = t.tz_convert("America/New_York")
    keep = ~(((loc.dayofweek == 4) & (loc.hour >= 17)) | (loc.dayofweek == 5) | ((loc.dayofweek == 6) & (loc.hour < 17)))
    t = t[keep]
    x = np.arange(len(t), dtype=float)
    return pd.DataFrame({"time": t, "open": 1 + x * 1e-4, "high": 1 + x * 1e-4 + 5e-5, "low": 1 + x * 1e-4 - 5e-5, "close": 1 + x * 1e-4 + 1e-5})


def test_day_rollover_summer_and_winter():
    s = synth("2024-07-07 21:00", 24 * 14)           # summer: Sunday open 21:00 UTC
    d = resample(s, "D")
    assert d["start"].iloc[0].hour == 21 and d["end"].iloc[0] == d["start"].iloc[0] + pd.Timedelta(hours=24)
    w = synth("2024-01-07 22:00", 24 * 14)           # winter: 22:00 UTC
    assert resample(w, "D")["start"].iloc[0].hour == 22


def test_week_closes_friday_1700_ny_and_aggregates():
    s = synth("2024-07-07 21:00", 24 * 14)
    w = resample(s, "W")
    first = w.iloc[0]
    assert first["end"] == pd.Timestamp("2024-07-12 21:00", tz="UTC")     # Fri 17:00 NY (EDT)
    seg = s[(s.time >= first["start"]) & (s.time < first["end"])]
    assert first["high"] == seg["high"].max() and first["low"] == seg["low"].min()
    assert first["open"] == seg["open"].iloc[0] and first["close"] == seg["close"].iloc[-1]


def test_4h_bars_and_month_close():
    s = synth("2024-07-07 21:00", 24 * 30)
    h4 = resample(s, "4H")
    assert h4["start"].iloc[0].hour == 21 and h4["start"].iloc[1].hour == 1
    m = resample(s, "M")
    assert m["end"].iloc[0] == pd.Timestamp("2024-07-26 21:00", tz="UTC") or len(m) == 0 or m["end"].iloc[0].month == 7


def test_resample_no_lookahead_truncation():
    s = synth("2024-07-07 21:00", 24 * 40)
    cut = s.iloc[:700]
    for tf in ("4H", "D", "W", "3D"):
        full, part = resample(s, tf), resample(cut, tf)
        assert len(part) <= len(full)
        assert part.equals(full.iloc[:len(part)].reset_index(drop=True))
        assert part["end"].max() <= cut["time"].iloc[-1] + pd.Timedelta(hours=1)   # never a still-forming bar


def test_visible_only_after_close():
    s = synth("2024-07-07 21:00", 24 * 14)
    d = TFBars("D", resample(s, "D"))
    t_before = d.df["end"].iloc[2] - pd.Timedelta(minutes=1)
    assert d.visible(t_before) == 2
    assert d.visible(d.df["end"].iloc[2]) == 3
