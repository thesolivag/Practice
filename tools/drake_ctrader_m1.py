#!/usr/bin/env python3
"""Read-only: IC XAUUSD M1 bars (bid) for a UTC day -> findings-drake/ic_m1_<day>.csv. No orders."""
# rerun 2026-12-11: compare with Drake trade of the day
import sys
from datetime import datetime, timezone, timedelta
from ctrader import CTraderClient

day = sys.argv[2] if len(sys.argv) > 2 else datetime.now(timezone.utc).strftime("%Y-%m-%d")
s = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
with CTraderClient(env="demo", account_id=sys.argv[1]) as c:
    rows = c.trendbar_rows("XAUUSD", "M1", s, min(s + timedelta(days=1), datetime.now(timezone.utc)))
    bid, ask = c.get_spot("XAUUSD")
out = f"../self/findings-drake/ic_m1_{day}.csv"
with open(out, "w") as f:
    f.write("time,open,high,low,close,volume\n")
    for r in rows:
        t = r[0] if isinstance(r[0], (int, float)) else int(r[0].timestamp())
        f.write(",".join(str(x) for x in (int(t),) + tuple(r[1:6])) + "\n")
print(f"{len(rows)} bars -> {out}; spread now {ask - bid:.2f}")
