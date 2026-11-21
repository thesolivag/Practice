"""Bounded, resumable owner study recovery after the existing hourly scan."""
import hashlib,json,os,time
from pathlib import Path
from dataclasses import replace
from bishop.v2.types import Instrument
from slk.bishop_rr_recover import recover,fetch_h1,commit
from slk.bishop_unknown_jobs import MinuteLoader,validate_minutes
from slk import bishop_year_replay as Y

class CachedMinutes(MinuteLoader):
    def __call__(self,coarse):
        if time.monotonic()>self.deadline:raise ValueError('JOB_TIME_BUDGET')
        path=self.root/(coarse.start.strftime('%Y%m%dT%H%M')+'.json.gz')
        if path.exists():
            saved=Y.load(path)
            if saved.get('validation')=='60_MINUTES_EXACT_H1_ROLLUP':
                fine=validate_minutes(coarse,saved['m1_rows'],self.inst)
                self.cache[coarse.id]=fine
                return fine
        return super().__call__(coarse)


def fingerprint(s):
    frozen={k:s.get(k) for k in ('source_order','stop_proof','instrument','costs','calendar')}
    frozen['unknowns']={k:v['observation'] for k,v in s.get('variants',{}).items() if v['observation']['outcome']=='CENSORED'}
    frozen['reason']=s.get('reason')
    return hashlib.sha256(json.dumps(frozen,sort_keys=True).encode()).hexdigest()


def retry_delay(audits):
    # Partial cache progresses hourly; missing prices/irreducible ambiguity daily.
    return 3600 if any(a.get('reason')=='JOB_TIME_BUDGET' for a in audits) else 86400


def main():
    from slk import db,jobs
    if not os.environ.get('TELEGRAM_CHAT_ID'):raise RuntimeError('Owner identity required')
    uid=int(os.environ['TELEGRAM_CHAT_ID']);deadline=time.monotonic()+180
    out=Path('reports/rr-recovery-cron');out.mkdir(parents=True,exist_ok=True)
    with jobs.feed_lock(db,wait=0,name='slk_rr_recovery_cron') as acquired:
        if not acquired:print('Recovery already active; deferred');return
        rows=[json.loads(r['payload']) for r in db.query('SELECT payload FROM bishop_rr_studies WHERE user_id=%s ORDER BY created_at',(uid,))]
        pending=[];now=int(time.time())
        for s in rows:
            if s.get('status')!='UNKNOWN' and not any(v['observation']['outcome']=='CENSORED' for v in s.get('variants',{}).values()):continue
            key='rr_recovery_'+s['id'];state=json.loads(db.get_setting(key,'{}'));sig=fingerprint(s)
            if state.get('fingerprint')==sig and state.get('next_at',0)>now:continue
            pending.append((state.get('attempted_at',0),s,key,sig))
        pending.sort(key=lambda x:(x[0],x[1]['created_at']))
        audits=[]
        for _,s,key,sig in pending[:3]:
            if time.monotonic()>deadline:break
            # Persist before network work so killed jobs do not hot-loop.
            state={'fingerprint':sig,'attempted_at':now,'next_at':now+3600}
            db.set_setting(key,json.dumps(state))
            result={'study_id':s['id'],'pair':s['pair']}
            try:
                if s.get('status')=='UNKNOWN':
                    detail=[{'reason':'STUDY_HISTORY_QUARANTINE_REQUIRES_SEPARATE_REVIEW'}];new=s
                else:
                    bars=fetch_h1(s)
                    inst=replace(Instrument(**s['instrument']),venue='ctrader')
                    loader=CachedMinutes(s['pair'],inst,Path('data/rr-recovery-minutes')/s['pair'],deadline)
                    new,detail=recover(s,bars,loader)
                result['variants']=detail
                result['write']=commit(db,uid,s,new)
                state['next_at']=int(time.time())+retry_delay(detail)
                # Original observations are also retained in updated DB variants.
                result['before']=s;result['after']=new
            except Exception:
                result['reason']='RECOVERY_DEFERRED';state['next_at']=int(time.time())+3600
            state['last_result']={k:v for k,v in result.items() if k not in ('before','after')}
            db.set_setting(key,json.dumps(state))
            audits.append(result)
            (out/'audit.json').write_text(json.dumps(audits,indent=2,default=str))
        report={'eligible_now':len(pending),'processed':len(audits),'applied':sum(a.get('write')=='APPLIED' for a in audits),'bounded_seconds':180}
        (out/'summary.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))

if __name__=='__main__':main()
