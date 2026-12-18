#!/usr/bin/env python3
"""Read-only: today's gold M1 from Deriv (paper-bot feed) next to IC Markets cTrader, to explain fill-time
differences. Writes findings-drake/feeds_<day>.csv (UTC). Run from a claude-kevin-king checkout (cTrader client)."""
import csv, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drake_paper" / "paper"))
import gold_signals as G
from ctrader import CTraderClient
day = sys.argv[1]
d0 = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
d1 = d0 + timedelta(hours=18)
dv = G.deriv_m1(int(d0.timestamp()), int(d1.timestamp()))
dv = {int(t.timestamp()): r for t, r in zip(dv.time.dt.tz_localize("UTC"), dv.itertuples())}
with CTraderClient() as c:
    ct = {int(r[0]): r for r in c.trendbar_rows("XAUUSD", "M1", d0, d1)}
out = Path(sys.argv[2]); out.parent.mkdir(parents=True, exist_ok=True)
with open(out, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["utc", "deriv_o", "deriv_h", "deriv_l", "deriv_c", "ic_o", "ic_h", "ic_l", "ic_c"])
    for ts in sorted(set(dv) | set(ct)):
        a, b = dv.get(ts), ct.get(ts)
        w.writerow([datetime.fromtimestamp(ts, timezone.utc).strftime("%H:%M")]
                   + ([a.open, a.high, a.low, a.close] if a else [""] * 4) + (list(b[1:5]) if b else [""] * 4))
print(f"deriv {len(dv)} bars, ic {len(ct)} bars -> {out}")
