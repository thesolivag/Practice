#!/usr/bin/env python3
"""Read-only: is the new IC cTrader demo login visible to the existing cTrader token, and can we read it?
No orders. Run from a claude-kevin-king checkout (cTrader client)."""
import sys
from ctrader import CTraderClient

want = sys.argv[1]
with CTraderClient() as c:
    accs = c.get_accounts()
    print(f"token sees {len(accs)} account(s): " + ", ".join(f"{a['login']} ({'live' if a['is_live'] else 'demo'})" for a in accs))
    hit = [a for a in accs if str(a["login"]) == want]
    print(f"login {want}: " + ("FOUND, " + ("live" if hit and hit[0]["is_live"] else "demo") if hit else "NOT visible to this token"))
if hit and not hit[0]["is_live"]:
    with CTraderClient(env="demo", account_id=want) as c:
        t = c.get_trader()
        print(f"read OK: broker {t['broker']}, balance {t['balance']:.2f}, leverage 1:{t['leverage']:g}")
        print("XAUUSD:", {k: v for k, v in c.symbol("XAUUSD").items() if k in ("min_volume", "step_volume", "lot_size", "digits")})
        print(f"open positions {len(c.get_positions())}, pending orders {len(c.get_orders())}")
