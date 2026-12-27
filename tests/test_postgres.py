"""Real PostgreSQL contract checks. Only SLK_TEST_POSTGRES disposable databases."""
import json
import os
import time
from datetime import datetime
import pytest
from slk import postgres


def test_translation_is_explicit_and_values_stay_bound():
    sql,identity=postgres.translate('INSERT INTO tenant_bias (user_id,pair,story,tap_time,side,status) VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE id=LAST_INSERT_ID(id),side=VALUES(side)')
    assert 'ON CONFLICT (user_id,pair,story,tap_time)' in sql
    assert 'RETURNING id' in sql and identity
    assert sql.count('%s')==6
    with pytest.raises(ValueError,match='Unmapped'):
        postgres.translate('INSERT INTO unknown_table (k,v) VALUES (%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)')


@pytest.fixture
def pg(monkeypatch):
    url=os.environ.get('SLK_TEST_POSTGRES')
    if not url:pytest.skip('requires disposable PostgreSQL')
    monkeypatch.setenv('DATABASE_URL',url)
    monkeypatch.delenv('DATABASE_CA',raising=False)
    from slk import db
    if db._conn:db._conn.close()
    db._conn=None
    db.apply_schema()
    yield db
    if db._conn:db._conn.close()
    db._conn=None


def test_advisory_lock_connection_ownership_rollback_and_disconnect(pg):
    a=pg.connect();b=pg.connect()
    name='pg-test-'+str(time.time_ns())
    try:
        with a.cursor() as x,b.cursor() as y:
            assert x.execute('SELECT GET_LOCK(%s,0) AS ok',(name,))==1
            assert x.fetchone()['ok']==1
            y.execute('SELECT GET_LOCK(%s,%s) AS ok',(name,0));assert y.fetchone()['ok']==0
            a.begin();x.execute('INSERT INTO settings(k,v) VALUES(%s,%s)',(name,'never commit'));a.rollback()
            y.execute('SELECT v FROM settings WHERE k=%s',(name,));assert y.fetchone() is None
        a.close()
        with b.cursor() as y:
            y.execute('SELECT GET_LOCK(%s,0) AS ok',(name,));assert y.fetchone()['ok']==1
            y.execute('SELECT RELEASE_LOCK(%s)',(name,));assert y.fetchone()['release_lock']==1
    finally:a.close();b.close()


def test_upsert_identity_null_safe_match_and_update_timestamp(pg):
    row=dict(pair='EURUSD',story='D',side='BUY',status='TAPPED',tap_time=datetime.now())
    ident=pg.upsert_bias(row)
    before=pg.query('SELECT updated_at FROM bias WHERE id=%s',(ident,))[0]['updated_at']
    assert pg.upsert_bias(row)==ident
    assert pg.query('SELECT updated_at FROM bias WHERE id=%s',(ident,))[0]['updated_at']==before
    row['status']='CONFIRMED';assert pg.upsert_bias(row)==ident
    after=pg.query('SELECT updated_at FROM bias WHERE id=%s',(ident,))[0]['updated_at']
    assert after>=before
    entry=dict(bias_id=ident,pair='EURUSD',tf=None,side=None,entry=1.2,status='PENDING')
    eid=pg.upsert_entry(entry);assert pg.upsert_entry(entry)==eid
    assert pg.update_entry_result(eid,'PENDING',{'status':'CANCELLED'})==1
    assert pg.update_entry_result(eid,'PENDING',{'status':'CANCELLED'})==0


def test_optional_schemas_json_reports_and_bytea(pg):
    from slk import bishop_rr,bishop_flow,ai_review,research_archive
    from webapp import demo_review
    for ddl in [bishop_rr.SCHEMA,bishop_flow.SCHEMA,research_archive.DDL,*demo_review.SCHEMA.split(';')]:
        if ddl.strip():pg.execute(ddl)
    ai_review.init_db()
    uid=time.time_ns()
    payload={'status':'READY','stop_proof':{'status':'READY'},'variants':{'1':{'observation':{'outcome':'WIN','net_r':1},'closed_at':'2026-01-01'}}}
    pg.execute('INSERT INTO bishop_rr_studies(user_id,study_id,pair,created_at,updated_at,payload) VALUES(%s,%s,%s,%s,%s,%s)',(uid,'one','EURUSD',1,1,json.dumps(payload)))
    # Exercise nested numeric JSON keys and MySQL JSON_OBJECT text contract.
    stats,latest=bishop_rr.report(pg,uid)
    assert latest[0]==payload
    assert pg.query("SELECT JSON_UNQUOTE(JSON_EXTRACT(payload,'$.status')) AS status FROM bishop_rr_studies WHERE user_id=%s",(uid,))[0]['status']=='READY'
    pg.execute('INSERT INTO replay_candles(pair,month,payload,provider,bytes,covered_until,updated_at) VALUES(%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload)',('PGTEST','2026-01',b'\x00\xff\x01','test',3,1,1))
    assert pg.query("SELECT payload FROM replay_candles WHERE pair='PGTEST'")[0]['payload']==b'\x00\xff\x01'


def test_bounded_event_retention_and_duplicate_noop(pg):
    uid=time.time_ns();sql='INSERT IGNORE INTO manual_alert_events(user_id,watch_id,pair,event_time,model,timeframe,side,event_payload,sent_at) VALUES(%s,1,%s,%s,%s,%s,%s,%s,%s)'
    with pg.connect() as conn,conn.cursor() as c:
        for n in range(3):assert c.execute(sql,(uid,'EURUSD',n,'breakout','H1','BUY','{}',1))==1
        assert c.execute(sql,(uid,'EURUSD',0,'breakout','H1','BUY','{}',1))==0
        assert c.lastrowid==0
        assert c.execute('DELETE FROM manual_alert_events WHERE user_id=%s ORDER BY id LIMIT %s',(uid,2))==2
        c.execute('SELECT event_time FROM manual_alert_events WHERE user_id=%s',(uid,));assert c.fetchall()==[{'event_time':2}]


def test_recovery_is_persistent_and_fails_closed(pg,monkeypatch):
    from slk import recovery
    old=pg.get_setting('recovery_pending')
    try:
        pg.set_setting('recovery_pending','on');assert recovery.active()
        pg.apply_schema();assert recovery.active()
        pg.set_setting('recovery_pending','off');pg.apply_schema();assert not recovery.active()
        def unavailable():raise RuntimeError('unavailable')
        monkeypatch.setattr(pg,'connect',unavailable);assert recovery.active()
    finally:pg.set_setting('recovery_pending',old or 'on')


def test_missing_column_migration_twice_keeps_data(pg):
    # Disposable table in a separate schema, never mutate application tables.
    name='slk_migrate_'+str(time.time_ns())
    with pg.connect() as conn:
        try:
            conn.raw.execute('CREATE SCHEMA '+name)
            conn.raw.execute('SET search_path TO '+name)
            conn.raw.execute('CREATE TABLE manual_alerts(id BIGINT PRIMARY KEY,note VARCHAR(300))')
            with conn.cursor() as c:
                pg.migrate_global_cursor(c);pg.migrate_global_cursor(c)
                c.execute('INSERT INTO manual_alerts(id,note,options_json) VALUES(1,%s,%s)',('preserved','{}'))
                pg.migrate_global_cursor(c)
                c.execute('SELECT note,options_json FROM manual_alerts WHERE id=1')
                assert c.fetchone()=={'note':'preserved','options_json':'{}'}
        finally:conn.raw.execute('DROP SCHEMA IF EXISTS '+name+' CASCADE')


def test_recovery_complete_requires_scan_and_expires_queued_watches(pg,monkeypatch):
    from slk import recovery,user_alerts
    # Future start makes all earlier successful test runs ineligible.
    started=int(time.time())+1000
    pg.set_setting('recovery_pending','on');pg.set_setting('recovery_started_at',str(started))
    try:
        with pytest.raises(ValueError,match='silent live scan'):recovery.complete()
        with user_alerts.Repository(pg) as repo:
            watch=repo.create(time.time_ns(),user_alerts.validate({'pair':'DVR75','condition':'close_above','level':10},started))
        stamp=datetime.fromtimestamp(started+1)
        run=pg.start_run('live',stamp,stamp);pg.finish_run(run,True)
        recovery.complete()
        assert not recovery.active()
        assert pg.query('SELECT status FROM manual_alerts WHERE id=%s',(watch['id'],))[0]['status']=='EXPIRED'
        assert pg.get_setting('auto_trade')=='off'
        assert pg.get_setting('kill_switch')=='on'
    finally:
        pg.set_setting('recovery_pending','on')
        pg.set_setting('recovery_started_at',str(int(time.time())))


def test_postgres_url_does_not_use_stale_mysql_password(monkeypatch):
    import psycopg
    captured={}
    monkeypatch.setenv('DATABASE_PASSWORD','old-mysql-password')
    monkeypatch.delenv('DATABASE_CA',raising=False)
    monkeypatch.setattr(psycopg,'connect',lambda **kwargs:captured.update(kwargs) or object())
    postgres.connect('postgresql://user:new%40password@example.invalid:12345/defaultdb?sslmode=require')
    assert captured['password']=='new@password'
    assert captured['port']==12345 and captured['sslmode']=='require'


def test_demo_account_position_state_cannot_collide_across_accounts(pg):
    from webapp.demo_review import SCHEMA
    for statement in SCHEMA.split(';'):
        if statement.strip():pg.execute(statement)
    position='routing-'+str(time.time_ns())
    sql=('INSERT INTO demo_account_review_state(user_id,account_id,broker_position_id,payload,updated_at) '
         'VALUES(%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload),updated_at=VALUES(updated_at)')
    pg.execute(sql,(7,'account-a',position,'{"status":"OPEN"}',1))
    pg.execute(sql,(7,'account-b',position,'{"status":"CLOSED"}',2))
    pg.execute(sql,(7,'account-a',position,'{"status":"CLOSED","outcome":"TP"}',3))
    rows=pg.query('SELECT account_id,payload FROM demo_account_review_state WHERE user_id=%s AND broker_position_id=%s',(7,position))
    assert {row['account_id']:json.loads(row['payload']) for row in rows}=={
        'account-a':{'status':'CLOSED','outcome':'TP'},'account-b':{'status':'CLOSED'}}


def test_bishop_modes_have_independent_durable_ids_and_capacity(pg):
    from slk import bishop_paper as B
    from tests.test_bishop_paper import saved
    import copy
    repo=B.Repository(pg);repo.apply_schema()
    uid=int(time.time_ns()//1000);stamp=int(time.time())
    # A full standalone book must not occupy aligned paper admission slots.
    for index in range(10):
        row=copy.deepcopy(saved());row['order']['id']='standalone-'+str(index)
        repo.persist(uid,'EURUSD',[row],stamp,alerts=False)
    blocked=copy.deepcopy(saved());blocked['order']['id']='standalone-eleven'
    repo.persist(uid,'EURUSD',[blocked],stamp,alerts=False)
    aligned=copy.deepcopy(saved());aligned['order']['id']='aligned-one';aligned['web_bias']={'bias':{'id':7}}
    repo.persist(uid,'EURUSD',[aligned],stamp,alerts=False)
    rows=repo.rows(uid,'EURUSD')
    assert len(rows)==11
    assert sum(B.notification_mode(r)=='aligned' for r in rows)==1
    assert sum(B.notification_mode(r)=='standalone' for r in rows)==10
