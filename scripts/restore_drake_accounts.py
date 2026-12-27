"""Restore a missing Drake account registry using broker label AND saved position evidence."""
import json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from datetime import datetime,timedelta,timezone
from ctrader import tokens
from ctrader.client import CTraderClient
from ctrader.framing import oa
KNOWN = {"demo1":[706255080,706256329,706264279,706295070,706907716,706908425,706937400,706949755,707531475,708260595,708741014,708765378,708775939,709244897,709247880,709822670,709827982,709830720,709847324,710338987,711316824]}

def main():
    settings=tokens.default_settings(strict=True)
    if settings.get("drake_accounts"):
        print("Drake account registry already present; preserving its configuration",flush=True)
        return 0
    if settings.get("recovery_pending","off")!="off":
        raise RuntimeError("Database recovery must be complete before restoring Drake")
    access=tokens.load_tokens(settings)["access_token"]
    probe=CTraderClient(env="demo",settings=settings)
    try:
        probe.connect();probe.app_auth()
        accounts=probe.get_accounts(access)
    finally:probe.close()
    recovered={}
    now=datetime.now(timezone.utc)
    reserved={os.environ.get(key,"").strip() for key in (
        "CTRADER_KK_ACCOUNT_ID","CTRADER_BISHOP_STANDALONE_ACCOUNT_ID","CTRADER_BISHOP_ALIGNED_ACCOUNT_ID")}
    for account in accounts:
        if account["is_live"] or str(account["ctid"]) in reserved or str(account["login"]) in reserved:continue
        c=CTraderClient(env="demo",account_id=str(account["ctid"]),settings=settings)
        try:
            with c:
                labelled=set()
                for week in range(4):
                    upper=now-timedelta(days=7*week);lower=upper-timedelta(days=7)
                    result=c.request(oa.ProtoOAOrderListReq(ctidTraderAccountId=c.account_id,
                        fromTimestamp=int(lower.timestamp()*1000),toTimestamp=int(upper.timestamp()*1000)))
                    if getattr(result,"hasMore",False):
                        raise RuntimeError("Broker history is truncated; cannot identify Drake safely")
                    labelled.update(int(o.positionId) for o in result.order
                                    if o.tradeData.label=="DRAKE" and o.positionId)
                for name,known in KNOWN.items():
                    matched=labelled.intersection(known)
                    if not matched:continue
                    if name in recovered:raise RuntimeError("More than one account matches Drake history")
                    recovered[name]={"login":int(account["login"]),"env":"demo","on":True,"live_ok":False,
                                     "risk":None,"maxlot":1.0,"daylimit":None}
                    print("Recovered "+name+" from "+str(len(matched))+" DRAKE-labelled known positions",flush=True)
        finally:c.close()
    if set(recovered)!=set(KNOWN):raise RuntimeError("Drake broker identity not conclusively recovered")
    # Preserve any account configuration concurrently changed by Telegram commands.
    with tokens._oauth_lock(settings) as conn:
        try:
            conn.begin()
            with conn.cursor() as cur:
                cur.execute("SELECT v FROM settings WHERE k=%s FOR UPDATE",("drake_accounts",))
                existing=cur.fetchone()
                if existing and existing["v"]:
                    conn.rollback();print("Existing concurrent Drake configuration preserved",flush=True);return 0
                cur.execute("INSERT INTO settings(k,v) VALUES(%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)",
                            ("drake_accounts",json.dumps(recovered)))
            conn.commit()
        except Exception:conn.rollback();raise
    print("Drake demo registry restored. Risk inherits saved bot risk; default maximum is 1 lot. No orders submitted.",flush=True)
    return 0

if __name__=="__main__":
    try:sys.exit(main())
    except Exception as exc:
        print("Drake recovery stopped: "+type(exc).__name__,flush=True);sys.exit(1)
