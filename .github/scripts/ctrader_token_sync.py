"""Validate all configured demo accounts before installing the supplied OAuth pair."""
import os
import json
import sys
from ctrader import tokens
from ctrader.client import CTraderClient, CTraderError

KEYS = ("CTRADER_KK_ACCOUNT_ID", "CTRADER_BISHOP_STANDALONE_ACCOUNT_ID",
        "CTRADER_BISHOP_ALIGNED_ACCOUNT_ID")

def main():
    access = os.environ.get("CTRADER_ACCESS_TOKEN")
    refresh = os.environ.get("CTRADER_REFRESH_TOKEN")
    accounts = [os.environ.get(key, "").strip() for key in KEYS]
    if not access or not refresh or not all(accounts):
        print("Complete token pair and all three demo accounts are required", flush=True)
        return 1
    settings = tokens.default_settings(strict=True)
    if not isinstance(settings, tokens.DbSettings):
        print("A durable database is required", flush=True)
        return 1
    observed = tokens.load_tokens(settings)
    c = CTraderClient(env="demo", settings=tokens.MemorySettings())
    try:
        c.connect()
        c.app_auth()
        c.get_accounts(access)
        if c.permission_scope != "SCOPE_TRADE":
            print("Authorization does not include TRADE permission. Reauthorize with scope=trading. Database tokens unchanged.", flush=True)
            return 1
        drake = json.loads(settings.get("drake_accounts") or "{}")
        for account in drake.values():
            if account.get("env") == "demo" and str(account["login"]) not in accounts:
                accounts.append(str(account["login"]))
        for index, account in enumerate(accounts, 1):
            c.account_id_cfg = account
            c._account_auth(access)
            if c.account_is_live is not False:
                raise RuntimeError("Demo identity verification failed")
            c.get_trader()
            print("Demo account %s verified" % index, flush=True)
        with tokens._oauth_lock(settings) as conn:
            current = tokens._read_pair(conn)
            if (current["access_token"], current["refresh_token"]) == (access, refresh):
                print("Verified token pair already stored", flush=True)
                return 0
            if (current["access_token"], current["refresh_token"]) != (observed["access_token"], observed["refresh_token"]):
                print("Tokens changed during validation; synchronization stopped to preserve rotation", flush=True)
                return 1
            tokens._persist_pair(conn, {"accessToken": access, "refreshToken": refresh}, current)
        # Confirm persistence after the transaction, without logging any token.
        saved = tokens.load_tokens(settings)
        if saved["access_token"] != access or saved["refresh_token"] != refresh:
            print("Token persistence verification failed", flush=True)
            return 1
        print("Verified GitHub token pair saved atomically in PostgreSQL. No orders submitted.", flush=True)
        return 0
    except Exception as exc:
        # Never print provider descriptions, exception messages, request URLs or credentials.
        print("Token synchronization failed: " + (str(exc.code) if isinstance(exc, CTraderError) else type(exc).__name__), flush=True)
        return 1
    finally:
        c.close()

if __name__ == "__main__":
    sys.exit(main())
