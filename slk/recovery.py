"""Fresh PostgreSQL recovery starts muted; only explicit completion lifts the gate."""
import os
import time
from contextlib import contextmanager
from . import postgres


DRAKE_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS drake_paper_state (
        id INTEGER PRIMARY KEY,
        payload LONGTEXT NOT NULL,
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS drake_paper_ledger (
        day VARCHAR(10) PRIMARY KEY,
        filter_dir SMALLINT NOT NULL DEFAULT 0,
        filt_side SMALLINT NOT NULL DEFAULT 0,
        filt_r_1to1 DOUBLE NULL,
        filt_r_1to2 DOUBLE NULL,
        his_attempts INTEGER NOT NULL DEFAULT 0,
        his_units DOUBLE NOT NULL DEFAULT 0
    )""",
)


@contextmanager
def schema_guard(conn):
    if not isinstance(conn,postgres.Connection):
        yield
        return
    conn.begin()
    try:
        # Serialize web/worker bootstrap, including indexes and update triggers.
        conn.raw.execute('SELECT pg_advisory_xact_lock(724611909)')
        yield
        with conn.cursor() as cur:
            created=cur.execute("INSERT IGNORE INTO settings(k,v) VALUES('recovery_pending','on')")
            if created:
                cur.executemany('INSERT INTO settings(k,v) VALUES(%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)',[
                    ('kill_switch','on'),('auto_trade','off'),('demo_execution_enabled','off'),
                    ('recovery_started_at',str(int(time.time()))),('display_tz','Africa/Lagos'),
                    ('pairs','EURUSD,GBPUSD,USDJPY')])
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def active():
    if not postgres.enabled():return False
    from . import db
    try:
        conn=db.connect()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT v FROM settings WHERE k='recovery_pending'")
                row=cur.fetchone()
            return not row or row['v']!='off'
        finally:conn.close()
    except Exception:
        # Never turn a failed recovery-status lookup into permission to broadcast.
        return True


def complete():
    """Operator command after a silent successful live scan; never auto-completed."""
    from . import db
    if not postgres.enabled():raise ValueError('Recovery completion is PostgreSQL only')
    conn=db.connect()
    try:
        conn.begin()
        with conn.cursor() as cur:
            cur.execute("SELECT v FROM settings WHERE k='recovery_pending' FOR UPDATE")
            row=cur.fetchone()
            if not row or row['v']!='on':raise ValueError('No pending initialized recovery')
            cur.execute("SELECT v FROM settings WHERE k='recovery_started_at'")
            started=int(cur.fetchone()['v'])
            from datetime import datetime,timezone
            cur.execute("SELECT id FROM runs WHERE job='live' AND ok=1 AND finished_at IS NOT NULL AND started_at>=%s LIMIT 1",
                        (datetime.fromtimestamp(started,timezone.utc).replace(tzinfo=None),))
            if not cur.fetchone():raise ValueError('Complete a successful silent live scan before enabling notifications')
            # Never release queued events that formed while delivery was suspended.
            cur.execute("UPDATE manual_alerts SET status='EXPIRED',error='Recreate after database recovery' WHERE status IN ('ACTIVE','TRIGGERED')")
            cur.execute("DELETE FROM bishop_app_outbox WHERE sent_at IS NULL")
            cur.execute("SELECT COUNT(*) AS n FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='ai_review_runs'")
            if cur.fetchone()['n']:
                cur.execute('UPDATE ai_review_runs SET notified=-1 WHERE notified=0')
            cur.execute("UPDATE settings SET v='off' WHERE k='recovery_pending'")
        conn.commit()
    except Exception:
        conn.rollback();raise
    finally:conn.close()


def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['init','status','complete']);args=parser.parse_args()
    if args.action=='init':
        from . import db
        db.apply_schema()
        from slk import bishop_rr,bishop_flow,ai_review,demo_execution
        from webapp.demo_review import SCHEMA
        from webapp.alignment_routes import SCHEMA as ALIGNMENT_SCHEMA
        for statement in [bishop_rr.SCHEMA,bishop_flow.SCHEMA,demo_execution.REGISTRY,
                          *SCHEMA.split(';'),*ALIGNMENT_SCHEMA,*DRAKE_SCHEMA]:
            if statement.strip():db.execute(statement)
        ai_review.init_db()
        print('Schema initialized. Recovery is muted; settings and broker access still need verification.')
    elif args.action=='complete':
        complete();print('Recovery notifications enabled. Auto trading remains off; kill switch remains on.')
    else:print('Recovery muted' if active() else 'Recovery gate inactive')


if __name__=='__main__':main()
