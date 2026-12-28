"""Verified encrypted backup; recovery keys never enter logs or public artifacts."""
import json,os,secrets,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from slk import db,tenancy
from scripts.postgres_backup import create_backup


def backup_key():
    supplied=os.environ.get('DB_BACKUP_PASSPHRASE','').strip()
    if supplied:return supplied
    conn=db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK('slk-backup-key',60) AS ok")
            if cur.fetchone()['ok']!=1:raise RuntimeError('Backup key initialization is busy')
        key=db.get_setting('postgres_backup_recovery_key_v1')
        if not key:
            key=secrets.token_urlsafe(32)
            db.set_setting('postgres_backup_recovery_key_v1',key)
        if db.get_setting('postgres_backup_key_delivered_v1')!='yes':
            import requests
            token=os.environ.get('TELEGRAM_BOT_TOKEN','')
            if not token:raise RuntimeError('Owner Telegram delivery is required before creating a recovery key')
            response=requests.post('https://api.telegram.org/bot'+token+'/sendMessage',json={
                'chat_id':tenancy.owner_id(),
                'text':'Solivag database backup recovery key\n\n'+key+
                    '\n\nSave this in your password manager outside the database. It decrypts your encrypted PostgreSQL backups. Keep it private.'},timeout=20)
            if not response.ok or not response.json().get('ok'):
                raise RuntimeError('Private backup-key delivery failed; reset will not proceed')
            db.set_setting('postgres_backup_key_delivered_v1','yes')
            print('Backup recovery key delivered privately to owner Telegram',flush=True)
        return key
    finally:
        try:
            with conn.cursor() as cur:cur.execute("SELECT RELEASE_LOCK('slk-backup-key')")
        finally:conn.close()


if __name__=='__main__':
    try:
        source=dict(os.environ);source['DB_BACKUP_PASSPHRASE']=backup_key()
        result=create_backup(Path('backup-output'),source)
        print(json.dumps({'backup_verified':True,'encrypted_file':result.name}),flush=True)
    except Exception as exc:
        # Network exceptions can contain a Telegram URL; never print exception text.
        print('Backup stopped: '+type(exc).__name__,flush=True)
        raise SystemExit(1)
