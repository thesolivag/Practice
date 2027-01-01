#!/usr/bin/env python3
"""Read-only: export M1 trendbars from the IC Markets cTrader account for the
Drake study. Uses the existing ctrader.CTraderClient (run from a checkout of
the claude-kevin-king branch) and ONLY calls history endpoints; it never
places, amends or closes anything.

Writes <out>/<SYMBOL>_M1.csv.gz with columns time,open,high,low,close,spread,ticks
(time = UTC bar open, bid prices; spread left empty; ticks = tick volume).
"""
import argparse
import gzip
import sys
from datetime import datetime, timezone
from pathlib import Path

from ctrader import CTraderClient

JOBS_DEFAULT = "EURUSD:2024-12-01:2026-12-05,GBPUSD:2024-12-01:2026-12-05,USDJPY:2024-12-01:2026-12-05,XAGUSD:2024-12-01:2026-12-05,US500:2024-12-01:2026-12-05,USTEC:2024-12-01:2026-12-05"


def d(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", default=JOBS_DEFAULT, help="SYMBOL:from:to,... (UTC dates, to exclusive)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tf", default="M1", help="trendbar period, e.g. M1, H1")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows_by_sym = {}
    rc = 0
    with CTraderClient() as c:
        for job in a.jobs.split(","):
            sym, f, t = job.strip().split(":")
            try:
                rows = c.trendbar_rows(sym, a.tf, d(f), d(t))
            except Exception as e:  # report and continue with the other jobs
                print(f"::warning::{sym} {f}..{t} failed: {type(e).__name__}: {str(e)[:200]}")
                rc = 1
                continue
            print(f"{sym} {f}..{t}: {len(rows)} {a.tf} bars")
            rows_by_sym.setdefault(sym, {}).update({int(r[0]): r for r in rows})
    for sym, m in rows_by_sym.items():
        p = out / f"{sym}_{a.tf}.csv.gz"
        with gzip.open(p, "wt") as fh:
            fh.write("time,open,high,low,close,spread,ticks\n")
            for ts in sorted(m):
                r = m[ts]
                iso = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
                vol = r[5] if len(r) > 5 else ""
                fh.write(f"{iso},{r[1]},{r[2]},{r[3]},{r[4]},,{vol}\n")
        first = datetime.fromtimestamp(min(m), timezone.utc)
        last = datetime.fromtimestamp(max(m), timezone.utc)
        print(f"wrote {p} ({len(m)} bars, {first:%Y-%m-%d} .. {last:%Y-%m-%d})")
    return rc


if __name__ == "__main__":
    sys.exit(main())
