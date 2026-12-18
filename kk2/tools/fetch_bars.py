"""Pull bars from the bot's cTrader Open API account (IC Markets, bid, UTC) for the kk2 replay.

Runs inside GitHub Actions (kk2-fetch-bars.yml), with the bot's `ctrader` package on PYTHONPATH (checked out from the
claude-kevin-king branch) and its CTRADER_* / DATABASE_* secrets, so refreshed OAuth tokens are written back to the
bot's DB and the live bot keeps working.

    python kk2/tools/fetch_bars.py kk2/data/fetch_request.json OUT_DIR

Request file: {"full": {"periods": ["M15"], "start": "2022-12-01", "pairs": [...]},
               "windows": {"period": "M1", "trades": "kk2/telegram/kevin_trades.json", "before_days": 3, "after_days": 10}}
Writes OUT_DIR/<PAIR>_<PERIOD>.csv.gz (time,open,high,low,close,volume) and OUT_DIR/manifest.json.
"""
import gzip
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ctrader.client import CTraderClient


def day(s):
    return datetime.fromisoformat(str(s)[:10]).replace(tzinfo=timezone.utc)


def merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def write(path, rows):
    with gzip.open(path, "wt") as f:
        f.write("time,open,high,low,close,volume\n")
        for t, o, h, l, c, v in rows:
            f.write(f"{datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d %H:%M},{o},{h},{l},{c},{v}\n")


def main(req_path, out):
    req = json.loads(Path(req_path).read_text())
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    manifest = {"fetched_at": now.isoformat(), "source": "cTrader Open API, bid", "files": {}, "errors": {}}
    jobs = []  # (pair, period, [(start, end)])
    fulls = req.get("full") or {}
    for full in (fulls if isinstance(fulls, list) else [fulls]):
        for per in full.get("periods", []):
            for p in full.get("pairs", []):
                jobs.append((p, per, [(day(full["start"]), now)]))
    win = req.get("windows")
    if win:
        trades = json.loads(Path(win["trades"]).read_text())
        if isinstance(trades, dict):  # {"trades": [...]} or {trade_id: {...}}
            trades = trades.get("trades") or list(trades.values())
        trades = [t for t in trades if isinstance(t, dict)]
        spans = {}
        for t in trades:
            if not t.get("pair") or not t.get("first_post_time"):
                continue
            d = day(t["first_post_time"])
            spans.setdefault(t["pair"], []).append(
                (d - timedelta(days=win["before_days"]), min(now, d + timedelta(days=win["after_days"]))))
        for p, s in sorted(spans.items()):
            jobs.append((p, win["period"], [tuple(x) for x in merge(s)]))
    with CTraderClient() as c:
        for pair, per, spans in jobs:
            try:
                rows = {}
                for a, b in spans:
                    for r in c.trendbar_rows(pair, per, a, b):
                        rows[r[0]] = r
                rows = [rows[k] for k in sorted(rows)]
                name = f"{pair}_{per}{req.get('suffix', '')}.csv.gz"
                write(out / name, rows)
                manifest["files"][name] = {"bars": len(rows), "spans": len(spans),
                                           "first": rows[0][0] if rows else None, "last": rows[-1][0] if rows else None}
                print(f"::notice title={name}::{len(rows)} bars", flush=True)
            except Exception as e:  # keep going: one bad symbol must not lose the rest
                manifest["errors"][f"{pair}_{per}"] = f"{type(e).__name__}: {e}"[:300]
                print(f"::warning title={pair} {per}::{type(e).__name__}: {str(e)[:200]}", flush=True)
    (out / f"manifest{req.get('suffix', '')}.json").write_text(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
