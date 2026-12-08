"""Proof check for the 8 Dec feed bug: does Deriv return an off-minute (partial) first candle when
`start` is not on a minute boundary? Then replay 8 Dec on clean Deriv data."""
import json
import sys

import websocket

ws = websocket.create_connection("wss://api.derivws.com/trading/v1/options/ws/public", timeout=30)
t = 1796713200 + 3 * 60 + 5  # 2026-12-08 07:03:05 UTC (off-minute start)
ws.send(json.dumps({"ticks_history": "frxXAUUSD", "style": "candles", "granularity": 60,
                    "start": t, "end": str(t + 300), "count": 1000, "req_id": 1}))
r = json.loads(ws.recv())
print("candle epochs for an off-minute start:", [(c["epoch"], c["epoch"] % 60) for c in r.get("candles", [])][:4])
sys.exit(0)
