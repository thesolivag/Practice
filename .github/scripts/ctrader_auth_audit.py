"""Read-only cTrader credential audit. Never refreshes, writes tokens, or sends orders."""
import json
import os
import re
import sys
from ctrader import tokens
from ctrader.client import CTraderClient, CTraderError

ROUTES = (
    ("Kevin King", "CTRADER_KK_ACCOUNT_ID"),
    ("Bishop standalone", "CTRADER_BISHOP_STANDALONE_ACCOUNT_ID"),
    ("Bishop aligned", "CTRADER_BISHOP_ALIGNED_ACCOUNT_ID"),
)

def emit(**data):
    print(json.dumps(data), flush=True)

def error_code(exc):
    # Do not log exception strings, network URLs, token values or account numbers.
    code = str(exc.code) if isinstance(exc, CTraderError) else type(exc).__name__
    return code if re.fullmatch(r"[A-Za-z0-9_]+", code) else "ERROR"

def main():
    env_access = os.environ.get("CTRADER_ACCESS_TOKEN")
    sources = [("GitHub secrets", env_access)]
    db_values = {}
    drake = {}
    try:
        from slk import db, tenancy
        with tenancy.scope(None):
            conn = db.connect()
            try:
                keys = ("ctrader_access_token", "ctrader_refresh_token",
                        "ctrader_token_expiry", "drake_accounts")
                with conn.cursor() as cur:
                    cur.execute("SELECT k,v FROM settings WHERE k IN (%s,%s,%s,%s)", keys)
                    db_values = {row["k"]: row["v"] for row in cur.fetchall()}
            finally:
                conn.close()
        drake = json.loads(db_values.get("drake_accounts") or "{}")
        sources.insert(0, ("PostgreSQL", db_values.get("ctrader_access_token")))
        emit(stage="database", connected=True,
             stored_access_present=bool(db_values.get("ctrader_access_token")),
             stored_refresh_present=bool(db_values.get("ctrader_refresh_token")),
             stored_expiry_present=bool(db_values.get("ctrader_token_expiry")),
             drake_accounts=len(drake),
             stored_access_matches_github=bool(env_access and db_values.get("ctrader_access_token") == env_access),
             stored_refresh_matches_github=bool(os.environ.get("CTRADER_REFRESH_TOKEN") and
                 db_values.get("ctrader_refresh_token") == os.environ.get("CTRADER_REFRESH_TOKEN")))
    except Exception as exc:
        emit(stage="database", connected=False, error=error_code(exc))
    checks = [(label, os.environ.get(key)) for label, key in ROUTES]
    for index, account in enumerate(drake.values(), 1):
        if isinstance(account, dict) and account.get("env") == "demo":
            checks.append(("Drake demo " + str(index), str(account.get("login") or "")))
    successes = set()
    for source, access in sources:
        if not access:
            emit(source=source, stage="access", result="missing")
            continue
        c = CTraderClient(env="demo", settings=tokens.MemorySettings())
        try:
            c.connect()
            c.app_auth()
            emit(source=source, stage="application_auth", result="accepted")
            accounts = c.get_accounts(access)
            emit(source=source, stage="access", result="accepted",
                 authorized_demo_accounts=sum(not a["is_live"] for a in accounts))
            for label, configured in checks:
                if not configured:
                    emit(source=source, route=label, result="account_id_missing")
                    continue
                account = next((a for a in accounts if str(configured).strip() in
                               (str(a["ctid"]), str(a["login"]))), None)
                if account is None:
                    emit(source=source, route=label, result="account_not_authorized")
                elif account["is_live"]:
                    emit(source=source, route=label, result="live_account_refused")
                else:
                    try:
                        c.account_id_cfg = configured
                        c._account_auth(access)
                        c.get_trader()
                        emit(source=source, route=label, result="demo_authenticated")
                        successes.add(label)
                    except Exception as exc:
                        emit(source=source, route=label, result="auth_failed", error=error_code(exc))
        except Exception as exc:
            emit(source=source, stage="auth", result="rejected", error=error_code(exc))
        finally:
            c.close()
    complete = all(label in successes for label, _ in ROUTES)
    emit(stage="summary", all_strategy_demo_accounts_authenticated=complete,
         orders_submitted=0, tokens_refreshed=0)
    return 0 if complete else 1

if __name__ == "__main__":
    sys.exit(main())
