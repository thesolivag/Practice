#!/usr/bin/env python3
"""Read-only: today's DRAKE trades on the demo account, from IC's own records (no orders)."""
import sys, time
from datetime import datetime, timezone
import ic_trader as T

a = dict(login=int(sys.argv[1]), env="demo", on=True, live_ok=False)
ex = T.Executor(send=print)
c = ex.client("x", a)
day0 = int(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000) - 3600_000
h = ex._history(c, day0, int(time.time() * 1000) + 60_000)
f = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%H:%M:%S UTC") if ms else "-"
for pid, p in sorted(h.items(), key=lambda kv: kv[1]["open_t"]):
    print(f"pos {pid}: {p['side']} entry {p['entry']} opened {f(p['open_t'])} -> "
          + (f"closed {f(p['close_t'])} at {p.get('exit')} net ${p['net']:.2f}" if p["closed"] else "OPEN"))
for q in c.get_positions():
    print(f"open now: {q['position_id']} {q['side']} {q['volume']/10000:.2f} lot at {q['price']} SL {q['stop_loss']} TP {q['take_profit']} label {q['label']}")
for o in c.get_orders():
    print(f"pending: {o['side']} {o['type']} {o['volume']/10000:.2f} lot at {o['limit_price']} SL {o['stop_loss']} TP {o['take_profit']} label {o['label']}")
from ctrader.framing import oa, model
for o in sorted(c.request(oa.ProtoOAOrderListReq(ctidTraderAccountId=c.account_id, fromTimestamp=day0,
                                                 toTimestamp=int(time.time() * 1000) + 60_000)).order,
                key=lambda o: o.utcLastUpdateTimestamp):
    if o.tradeData.label != T.LABEL:
        continue
    print(f"order {o.orderId}: {model.ProtoOATradeSide.Name(o.tradeData.tradeSide)} {model.ProtoOAOrderType.Name(o.orderType)} "
          f"{o.tradeData.volume/10000:.2f} lot limit {o.limitPrice if o.HasField('limitPrice') else '-'} "
          f"SL {o.stopLoss if o.HasField('stopLoss') else '-'} -> {model.ProtoOAOrderStatus.Name(o.orderStatus)} "
          f"at {f(o.utcLastUpdateTimestamp)} opened {f(o.tradeData.openTimestamp)}")
print(f"balance {c.get_trader()['balance']:.2f}")
ex.close_all()
