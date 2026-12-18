"""Read-only export of the live bot's KK paper entries (owner tables `entries` + their `bias` rows).
Opens its own connection in a READ ONLY transaction: it cannot write to the bot's database.
Usage: PYTHONPATH=bot python kk2/tools/export_paper.py out/kk_paper_export.json"""
import json, sys, datetime as dt
from slk import db

def conv(v):
    if isinstance(v, (dt.datetime, dt.date)): return v.isoformat()
    if isinstance(v, bytes): return v.decode("utf8", "replace")
    if hasattr(v, "__float__") and not isinstance(v, (int, float, bool)): return float(v)
    return v

def rows(cur, sql, args=None):
    cur.execute(sql, args); return [{k: conv(v) for k, v in r.items()} for r in cur.fetchall()]

c = db.connect()
with c.cursor() as cur:
    cur.execute("SET SESSION TRANSACTION READ ONLY"); cur.execute("START TRANSACTION READ ONLY")
    ent = rows(cur, "SELECT * FROM entries ORDER BY id")
    ids = sorted({e["bias_id"] for e in ent if e.get("bias_id")})
    bias = rows(cur, "SELECT * FROM bias WHERE id IN (%s)" % ",".join(str(int(i)) for i in ids)) if ids else []
    cur.execute("ROLLBACK")
out = {"exported_at": dt.datetime.utcnow().isoformat() + "Z", "entries": ent, "bias": bias}
json.dump(out, open(sys.argv[1], "w"), indent=1, default=str)
print(len(ent), "entries", len(bias), "bias rows")
