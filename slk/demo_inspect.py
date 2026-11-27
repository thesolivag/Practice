"""Read existing demo execution configuration. No orders or credential output."""
import json
from slk import db
from ctrader.client import CTraderClient

def main():
 report={'settings':{k:db.get_setting(k) for k in ('risk_pct','max_open_trades','max_positions','kill_switch','auto_trade','max_stop_pips','qmr_entry')}}
 try:
  with CTraderClient(env='demo') as c:
   t=c.get_trader()
   report.update(demo_verified=c.account_is_live is False,expected_login_matches=str(t['login'])=='10124283',positions=len(c.get_positions()),pending=len(c.get_orders()))
 except Exception as e: report['broker_error_type']=type(e).__name__
 print(json.dumps(report))
if __name__=='__main__':main()
