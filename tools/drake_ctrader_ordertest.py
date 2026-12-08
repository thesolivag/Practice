#!/usr/bin/env python3
"""DEMO ONLY: prove the Drake executor can trade the IC demo account, through the bot's own code.

 1. Executor.test_order: BUY LIMIT 0.01 far below price, then delete it (what /account_test does).
 2. Real fill: BUY LIMIT 0.01 just above the ask (fills at once) with SL/TP, move the SL, close at market.
 3. Read the closed trade back with Executor._history (how the bot sees fills and net P&L).
The fill uses label DRKTEST, not DRAKE, so the live bot never counts it as one of its trades.
Run from a claude-kevin-king checkout with drake_paper/paper on PYTHONPATH.
"""
import sys
import time

import ic_trader as T
from ctrader import TradingRefused  # noqa: F401  (import check)

login = sys.argv[1]
a = dict(login=int(login), env="demo", on=True, live_ok=False)
ex = T.Executor(send=print)
c = ex.client("test", a)
assert c.env == "demo" and not c.account_is_live, "not a demo account"
print("kill_switch setting:", ex.settings.get("kill_switch", "off") or "off")

print("1)", ex.test_order("test", a))

bid, ask = c.get_spot(T.SYMBOL)
t0 = int(time.time() * 1000) - 60_000
px = round(ask + 1.0, 2)
cid = f"drkfill-{int(time.time())}"
r = c.place_limit_order(T.SYMBOL, "BUY", 100, px, stop_loss=round(ask - 10, 2), take_profit=round(ask + 10, 2),
                        client_order_id=cid, label="DRKTEST")
print(f"2) placed BUY LIMIT 0.01 at {px:.2f} (bid {bid:.2f} ask {ask:.2f}): {r}")
pos = []
for _ in range(20):
    pos = [p for p in c.get_positions() if p["label"] == "DRKTEST"]
    if pos:
        break
    time.sleep(1)
try:
    if not pos:
        print("   NOT FILLED; open orders:", [o for o in c.get_orders() if o["label"] == "DRKTEST"])
        for o in c.get_orders():
            if o["label"] == "DRKTEST":
                print("   deleted:", c.cancel_order(o["order_id"]))
    else:
        p = pos[0]
        print(f"   FILLED: position {p['position_id']} BUY {p['volume'] / 10000:.2f} lot at {p['price']:.2f}, "
              f"SL {p['stop_loss']}, TP {p['take_profit']}")
        c.amend_position_sltp(p["position_id"], stop_loss=round(ask - 12, 2), digits=2)
        p2 = [q for q in c.get_positions() if q["position_id"] == p["position_id"]][0]
        print(f"   SL moved: {p['stop_loss']} -> {p2['stop_loss']}")
        print("   closed:", c.close_position(p["position_id"]))
finally:
    for q in c.get_positions():  # never leave a test trade open
        if q["label"] == "DRKTEST":
            print("   cleanup close:", c.close_position(q["position_id"]))

time.sleep(3)
T.LABEL = "DRKTEST"  # read our test trade the way the bot reads its DRAKE trades
h = ex._history(c, t0, int(time.time() * 1000) + 60_000)
print("3) bot history view:", h or "EMPTY")
print(f"   left over: positions {len(c.get_positions())}, orders {len(c.get_orders())}")
ex.close_all()
