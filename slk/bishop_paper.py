"""Separate Bishop paper runner; reads the existing selected-market candle store.

No broker connection, token refresh, live order or Kevin-table writes. One bounded
child per market isolates expensive source-engine work from the KK live scan.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

UTC=timezone.utc
ENTRY_TFS=('H4','H3','H2','H1')
TARGET_REVISION='local_erl_or_h4_kl_v2'
TERMINAL={'WIN','LOSS','BREAK_EVEN','EXPIRED','CANCELLED','REPLACED'}
SCHEMA='''
CREATE TABLE IF NOT EXISTS bishop_app_entries (
 user_id BIGINT NOT NULL, signal_id VARCHAR(64) NOT NULL, pair VARCHAR(16) NOT NULL,
 status VARCHAR(24) NOT NULL, created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL,
 payload MEDIUMTEXT NOT NULL, PRIMARY KEY(user_id,signal_id),
 KEY ix_bishop_user_time(user_id,created_at), KEY ix_bishop_pair(user_id,pair)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS bishop_app_state (
 user_id BIGINT NOT NULL, pair VARCHAR(16) NOT NULL, activated_at BIGINT NOT NULL,
 checked_at BIGINT NOT NULL DEFAULT 0, note VARCHAR(200) NOT NULL DEFAULT '',
 PRIMARY KEY(user_id,pair)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS bishop_app_outbox (
 user_id BIGINT NOT NULL, event_id VARCHAR(128) NOT NULL, payload TEXT NOT NULL,
 sent_at BIGINT NULL, lease_until BIGINT NOT NULL DEFAULT 0, lease_token VARCHAR(32) NULL,
 PRIMARY KEY(user_id,event_id), KEY ix_bishop_delivery(sent_at,lease_until)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS bishop_app_episode_claims (
 user_id BIGINT NOT NULL, episode_id VARCHAR(64) NOT NULL,
 signal_id VARCHAR(64) NOT NULL, created_at BIGINT NOT NULL,
 PRIMARY KEY(user_id,episode_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
'''


def iso(stamp):return datetime.fromtimestamp(int(stamp),UTC).isoformat()
def encode(value):return json.dumps(value,separators=(',',':'),sort_keys=True,allow_nan=False)


def feed_from_store(pair, now):
    """Read the primary store directly: never append the Dukascopy overlay."""
    from slk import store,instruments,settings
    from bishop.v2.types import Instrument,Bar
    from bishop.v2.aggregation import expected_slots
    saved=store.Pair(pair)
    continuous=instruments.deriv_continuous(pair)
    if saved.src=='deriv' and continuous:
        calendar,anchor,venue='24x7_utc_v1','utc_epoch_v1','Deriv'
    elif saved.src=='ctrader' and pair in settings.PAIRS:
        calendar,anchor,venue='fx_ny_v1','ny17_wall_v2','IC Markets cTrader'
    else:
        raise ValueError('Bishop needs primary cTrader FX or continuous Deriv data; this market/calendar is not supported yet')
    digits=(saved.sym or {}).get('digits')
    if digits is None:raise ValueError('Broker price precision unavailable')
    tick=Decimal(1).scaleb(-int(digits))
    inst=Instrument(pair,str(tick),str(instruments.pip(pair)),calendar,anchor,'MID' if saved.src=='deriv' else 'BID',saved.src+':'+pair,venue)
    clock=datetime.fromisoformat(now)
    lower=clock-timedelta(days=180)
    h=saved.frame(int(lower.timestamp()))
    bars=[]
    for at,row in h.iterrows():
        start=at.to_pydatetime();end=start+timedelta(hours=1)
        if end>clock:continue
        prices=[]
        for name in ('open','high','low','close'):
            raw=Decimal(str(row[name]));rounded=raw.quantize(tick)
            if abs(raw-rounded)>tick/Decimal('1000'):raise ValueError('Material off-grid broker price')
            prices.append(inst.to_ticks(rounded))
        bars.append(Bar(pair,'H1',start,end,*prices,end,inst.source_id,'0'))
    if len(bars)<240:raise ValueError('Insufficient closed H1 history for Bishop context')
    if next(expected_slots(bars[-1].end,clock.replace(minute=0,second=0,microsecond=0),'H1',calendar),None) is not None:
        raise ValueError('Latest closed broker hour is missing; Bishop scan deferred')
    return {'instrument':inst,'bars':tuple(bars),'manifest':{'calendar':calendar,'base_tf':'H1'},'hashes':{}}


def thaw_order(raw):
    from bishop.v2.types import Order,Clock
    return Order(**{**raw,'clock':Clock(**raw['clock'])})


def history_hash(bars,order,until):
    import hashlib
    return hashlib.sha256(encode([(b.start.isoformat(),b.end.isoformat(),b.open_ticks,b.high_ticks,b.low_ticks,b.close_ticks)
        for b in bars if b.start>=order.available_at and b.available_at<=until]).encode()).hexdigest()



def confirmed_web_biases(rows, vals, now):
    """Latest watched web bias per timeframe; ended rows cannot revive older ones."""
    def clock(value):
        if isinstance(value,datetime):
            return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        parsed=datetime.fromisoformat(str(value).replace('Z','+00:00'))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    seen=set();out=[]
    for row in rows:
        key=(row['pair'],row['story'])
        if key in seen:continue
        seen.add(key)
        if (row['status']!='CONFIRMED' or row.get('no_trade') or not row.get('confirm_time')
            or row['story'] not in vals['stories'] or row['pair'] in vals['avoid_pairs']):continue
        at=clock(row['confirm_time'])
        if at>now:continue
        out.append({'id':row['id'],'pair':row['pair'],'timeframe':row['story'],
                    'side':row['side'],'confirmed_at':at.isoformat(),
                    'target':str(row['target']) if row.get('target') is not None else None})
    return out


def web_bias_gate(biases, proofs):
    """Require an actual H4 sponsor after the visible web bias was confirmed."""
    from bishop.v2.types import utc,jsonable
    def gate(setup, structures):
        matching=[b for b in biases if b['pair']==setup.instrument and utc(b['confirmed_at'])<=setup.available_at]
        if not matching:return 'WEB_BIAS_MISSING_OR_NOT_YET_CONFIRMED'
        if any(b['side']!=setup.side for b in matching):return 'WEB_BIAS_DIRECTION_CONFLICT'
        h4=structures.get('H4')
        sponsors=[e for e in (h4.events if h4 else ()) if e.id in setup.evidence_ids
            and e.kind in ('BREAKOUT','BOS','SWEEP_BOS','EXTERNAL_BREAK')
            and e.side==setup.side and e.evidence_status=='KNOWN' and e.available_at<=setup.available_at]
        links=[(b,e) for b in matching for e in sponsors if utc(b['confirmed_at'])<=e.available_at]
        if not links:return 'WEB_BIAS_REQUIRES_SUBSEQUENT_H4_SEQUENCE'
        b,e=max(links,key=lambda be:(utc(be[0]['confirmed_at']),str(be[0]['id']),be[1].id))
        proofs[setup.id]={'bias':b,'h4_sponsor':jsonable(e),'policy':'confirmed_web_bias_then_h4_v1'}
        return None
    return gate

def compute(payload):
    """Independent standalone and KK-aligned streams over one primary feed."""
    feed=feed_from_store(payload['pair'],payload['now'])
    entries=[];notes=[]
    for mode in ('standalone','aligned'):
        own={**payload,'existing':[r for r in payload.get('existing',[]) if notification_mode(r)==mode]}
        if mode=='standalone':own['since']=payload.get('standalone_since',payload['since'])
        result=_compute_mode(own,mode,feed)
        entries.extend(result['entries']);notes.append(mode+': '+result['status']+(' (KK gate)' if mode=='aligned' else ' (independent)'))
    return {'entries':entries,'note':'; '.join(notes)+'; 35-day context; H1/H2/H3/H4 only; zero-cost paper'}


def standalone_order_ids(result):
    """Keep independent simulations distinct without changing any price or clock."""
    import copy
    from bishop.v2.types import stable_id
    result=copy.deepcopy(result)
    mapping={o['id']:stable_id('bishop_standalone',o['id']) for o in result['orders']}
    for order in result['orders']:order['id']=mapping[order['id']]
    for observation in result['observations']:
        if observation['id'] in mapping:observation['id']=mapping[observation['id']]
    for action in result.get('actions',[]):
        if action.get('order_id') in mapping:
            action['order_id']=mapping[action['order_id']]
            if action.get('id'):action['id']=stable_id('bishop_standalone_action',action['id'])
    for event in result['execution_events']:
        if event.get('reference_id') in mapping:
            event['reference_id']=mapping[event['reference_id']]
            if event.get('id'):event['id']=stable_id('bishop_standalone_event',event['id'])
    return result


def _compute_mode(payload,mode,feed):
    """Original Bishop engine; only aligned admission depends on a KK bias."""
    from bishop.v2.engine import run
    from bishop.v2.types import StrategyPolicy,Instrument,jsonable,utc
    from bishop.v2.simulation import simulate,Costs
    policy=StrategyPolicy(source_profile='bishop_remodel' if mode=='standalone' else 'bishop_confirmation',
                          risk_profile='confirmation_wick' if mode=='standalone' else 'context_liquidity',
                          entry_tfs=ENTRY_TFS)
    costs=Costs()  # explicit zero-cost hypothesis, shown on every paper result
    detection={**feed,'bars':tuple(b for b in feed['bars'] if b.start>=utc(payload['now'])-timedelta(days=35))}
    proofs={}
    result=run(detection,as_of=payload['now'],scan_start=payload['since'],policy=policy,costs=costs,compact_story_diagnostics=True,
               entry_gate=web_bias_gate(payload.get('confirmed_biases',[]),proofs) if mode=='aligned' else None)
    if mode=='standalone':result=standalone_order_ids(result)
    setups={s['id']:s for s in result['setups']}
    observations={o['id']:o for o in result['observations']}
    events=result['execution_events']
    incoming={o['id']:dict(order=o,setup=setups[o['setup_id']],observation=observations[o['id']],
                  actions=[a for a in result['actions'] if a['order_id']==o['id']],
                  instrument=result['instrument'],costs=result['costs'],calendar=feed['manifest']['calendar'],
                  policy_id=policy.id,source_status=result['status'],target_revision=TARGET_REVISION,web_bias=proofs.get(o['setup_id'],{})) for o in result['orders'] if mode=='standalone' or o['setup_id'] in proofs}
    # Geometry and policy for already published entries are immutable. A rolling
    # context losing a setup is not a cancellation and must not replace its plan.
    if not payload.get('new_entries',True):incoming={}
    for saved in payload.get('existing',[]):
        saved=dict(saved);saved.pop('tracking_suspended',None)
        order=thaw_order(saved['order']);inst=Instrument(**saved['instrument'])
        if inst!=feed['instrument']:raise ValueError('Frozen Bishop source/price metadata changed')
        if saved['observation']['outcome']=='CENSORED':
            incoming[order.id]=saved; continue
        if order.available_at<feed['bars'][0].start:
            saved={**saved,'observation':{**saved['observation'],'outcome':'CENSORED','net_r':None,'censor_reason':'Original active history is outside retained window'}}
        elif saved.get('history_hash') and history_hash(feed['bars'],order,utc(saved['history_to']))!=saved['history_hash']:
            saved={**saved,'observation':{**saved['observation'],'outcome':'CENSORED','net_r':None,'censor_reason':'Previously observed broker candles changed; original paper evidence retained'}}
        else:
            actions={encode(a):a for a in saved.get('actions',[])}
            parent=saved.get('web_bias',{}).get('bias')
            if mode=='aligned' and (not parent or not any(b['id']==parent['id'] and b['side']==parent['side'] for b in payload.get('confirmed_biases',[]))):
                a=dict(order_id=order.id,kind='CANCEL',available_at=payload['now'],reason='WEB_BIAS_NO_LONGER_ELIGIBLE')
                actions[encode(a)]=a

            for event in result['story_events']:
                if (event['reference_id']==order.details.get('story_id') and utc(event['clock']['available_at'])>=order.available_at
                    and (event['kind'] in ('STORY_INVALIDATED','STORY_DESTINATION_REACHED','STORY_CANCELLED','STORY_FLIPPED') or event.get('details',{}).get('pending_action')=='CANCEL_DEPENDENT')):
                    a=dict(order_id=order.id,kind='CANCEL',available_at=event['clock']['available_at'],reason=event['kind'])
                    actions[encode(a)]=a
            if mode=='standalone':
                from bishop.v2.opportunities import first_objective_cancellation
                action=first_objective_cancellation(order,feed['bars'],inst,Costs(**saved['costs']),
                    utc(payload['now']),tuple(actions.values()),calendar=saved['calendar'])
                if action is not None:
                    action=jsonable(action)
                    actions[encode(action)]=action
            replay=simulate((order,),feed['bars'],inst,Costs(**saved['costs']),utc(payload['now']),tuple(actions.values()),calendar=saved['calendar'])
            saved={**saved,'observation':jsonable(replay['observations'][0]),'actions':list(actions.values())}
            events.extend(jsonable(replay['events']))
        incoming[order.id]=saved
    for row in incoming.values():
        if row['observation']['outcome']!='CENSORED':
            row['history_to']=payload['now']
            row['history_hash']=history_hash(feed['bars'],thaw_order(row['order']),utc(payload['now']))
        row['evaluated_at']=payload['now']
        ident=row['order']['id'];own=[e for e in events if e['reference_id']==ident]
        row['filled_at']=next((e['clock']['available_at'] for e in own if e['kind']=='ORDER_FILLED'),row.get('filled_at'))
        row['closed_at']=next((e['clock']['available_at'] for e in reversed(own) if e['kind'].startswith('POSITION_') and row['observation']['outcome'] in TERMINAL),row.get('closed_at'))
    return {'entries':list(incoming.values()),'status':result['status'],'note':result['status']+('; independent Bishop confirmation' if mode=='standalone' else '; confirmed web bias gate' if payload.get('confirmed_biases') else '; no eligible confirmed web bias: aligned entries blocked')+'; 35-day context; H1/H2/H3/H4 only; zero-cost paper'}


def display_status(row):
    if row.get('tracking_suspended'):return 'SUSPENDED'
    obs=row['observation'];outcome=obs['outcome']
    if outcome=='CENSORED':return 'UNKNOWN'
    if outcome=='OPEN':return 'TRIGGERED' if obs['status']=='FILLED' else 'PENDING'
    return outcome



def notification_mode(row):
    return 'aligned' if row.get('web_bias',{}).get('bias',{}).get('id') is not None else 'standalone'


def notification_modes(vals):
    if not vals['alert_entry']:return set()
    return {mode for mode in ('aligned','standalone') if vals['alert_bishop_'+mode]}

def public_entry(row):
    order=row['order'];obs=row['observation'];tick=Decimal(row['instrument']['tick_size'])
    price=lambda v:float(Decimal(v)*tick) if v is not None else None
    target_plan=row.get('setup',{}).get('details',{}).get('target_plan',{})
    proofs=target_plan.get('selected_objective_proofs',[])
    target_sources=sorted({(p.get('tf'),p.get('objective_kind')) for p in proofs if p.get('tf') and p.get('objective_kind')})
    destination=target_plan.get('story_destination',{})
    return dict(target_sources=[{'timeframe':tf,'kind':kind} for tf,kind in target_sources],
                model_revision=order.get('details',{}).get('selection_policy','legacy'),
                story_target=price(destination.get('price_ticks')),story_target_timeframe=destination.get('tf'),
                id='bishop:'+order['id'],strategy='bishop',strategy_label='Bishop + KK · Paper' if notification_mode(row)=='aligned' else 'Bishop Standalone · Paper',bishop_mode=notification_mode(row),pair=order['instrument'],
                tf=order['tf'],side=order['side'],model=order['model'],entry=price(order['entry_ticks']),
                stop=price(order['stop_ticks']),tp1=None,tp2=price(order['target_ticks']),status=display_status(row),
                result_r=float(obs['net_r']) if obs.get('net_r') is not None else None,result_r_tp2=None,
                created_at=order['clock']['available_at'],filled_at=row.get('filled_at'),closed_at=row.get('closed_at'),
                bias_id=row.get('web_bias',{}).get('bias',{}).get('id'),bias_alignment='Confirmed web bias → H4' if row.get('web_bias') else 'Independent Bishop confirmation; no KK bias filter',paper_only=True,cost_note='Zero-cost paper estimate',
                note=row.get('tracking_suspended') or obs.get('censor_reason') or 'Bishop confirmation profile · H4/H3/H2/H1',
                evaluated_at=row.get('evaluated_at'),policy_id=row['policy_id'],source=row['instrument']['source_id'])


def message(row):
    e=public_entry(row)
    lines=[f"{e['strategy_label'].replace('Paper','PAPER')} | {e['pair']} | {e['tf']} | {e['side']} | {e['model']} | {e['status']}",
           f"Entry {e['entry']}  Stop {e['stop']}  Target {e['tp2']}",
           f"Setup {e['created_at']}"]
    lines.append(e['bias_alignment']+(f" · Bias #{e['bias_id']}" if e['bias_id'] is not None else ''))
    if e['target_sources']:lines.append('Trade target: '+', '.join(p['timeframe']+' '+('key level' if p['kind']=='KL' else 'external liquidity') for p in e['target_sources']))
    if e['story_target'] is not None:lines.append(f"Larger story objective ({e['story_target_timeframe']}): {e['story_target']}")
    if e['result_r'] is not None:lines.append(f"Paper result {e['result_r']:+.2f}R")
    lines.append(e['note'])
    lines.append('Zero-cost paper estimate · no broker order')
    return '\n'.join(lines)


class Repository:
    """Shared tables always use explicit recipient ownership."""
    def __init__(self,db):self.db=db
    def apply_schema(self):
        for stmt in SCHEMA.split(';'):
            if stmt.strip():self.db.execute(stmt)
    def rows(self,uid,pair=None,active=False):
        sql='SELECT payload FROM bishop_app_entries WHERE user_id=%s';args=[int(uid)]
        from .trading_session import started_at
        since=started_at(self.db)
        if since:sql+=' AND created_at>=%s';args.append(since)
        if pair:sql+=' AND pair=%s';args.append(pair)
        if active:sql+=" AND status NOT IN ('WIN','LOSS','BREAK_EVEN','EXPIRED','CANCELLED','REPLACED')"
        sql+=' ORDER BY created_at DESC LIMIT 500'
        return [json.loads(r['payload']) for r in self.db.query(sql,args)]
    def states(self,uid):return self.db.query('SELECT pair,activated_at,checked_at,note FROM bishop_app_state WHERE user_id=%s ORDER BY checked_at,pair',(int(uid),))
    def activate(self,uid,pair,stamp):
        self.db.execute('INSERT IGNORE INTO bishop_app_state(user_id,pair,activated_at,checked_at,note) VALUES(%s,%s,%s,0,%s)',(int(uid),pair,stamp,'Activated; waiting for a new completed setup'))
    def note(self,uid,pair,stamp,note):
        self.db.execute('UPDATE bishop_app_state SET checked_at=%s,note=%s WHERE user_id=%s AND pair=%s',(stamp,note[:200],int(uid),pair))
    def persist(self,uid,pair,rows,stamp,alerts=True):
        # Workflow and manual runs share the existing feed lock; writes additionally
        # hold row locks so web reads and delivery never see half-written evidence.
        conn=self.db.connect()
        try:
            conn.begin()
            with conn.cursor() as cur:
                for row in rows:
                    ident=row['order']['id'];status=display_status(row)
                    cur.execute('SELECT payload,status,updated_at FROM bishop_app_entries WHERE user_id=%s AND signal_id=%s FOR UPDATE',(int(uid),ident))
                    found=cur.fetchone()
                    if found:
                        if int(found['updated_at'])>stamp or found['status'] in TERMINAL:continue
                        old=json.loads(found['payload'])
                        if old['order']!=row['order'] or old['instrument']!=row['instrument'] or old['costs']!=row['costs']:
                            raise ValueError('Published Bishop geometry/source/costs cannot change')
                        if found['status'] in TERMINAL:continue
                    else:
                        from .trading_session import started_at
                        since=started_at(self.db)
                        cur.execute("SELECT payload FROM bishop_app_entries WHERE user_id=%s AND pair=%s AND status IN ('PENDING','TRIGGERED','UNKNOWN','SUSPENDED') AND created_at>=%s",(int(uid),pair,since))
                        active=[json.loads(r['payload']) for r in cur.fetchall()]
                        remodel=row['order'].get('details',{}).get('selection_policy')=='bishop_episode_v1'
                        if sum(notification_mode(r)==notification_mode(row) and (not remodel or r['order'].get('details',{}).get('selection_policy')=='bishop_episode_v1') for r in active)>=10:continue
                        episode=row['order'].get('details',{}).get('bishop_episode')
                        if notification_mode(row)=='standalone' and episode:
                            cur.execute('INSERT IGNORE INTO bishop_app_episode_claims (user_id,episode_id,signal_id,created_at) VALUES(%s,%s,%s,%s)',
                                        (int(uid),episode['id'],ident,stamp))
                            cur.execute('SELECT signal_id FROM bishop_app_episode_claims WHERE user_id=%s AND episode_id=%s FOR UPDATE',
                                        (int(uid),episode['id']))
                            claim=cur.fetchone()
                            if not claim or claim['signal_id']!=ident:continue
                    created=int(datetime.fromisoformat(row['order']['clock']['available_at']).timestamp())
                    cur.execute('INSERT INTO bishop_app_entries(user_id,signal_id,pair,status,created_at,updated_at,payload) VALUES(%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE status=VALUES(status),updated_at=VALUES(updated_at),payload=VALUES(payload)',(int(uid),ident,pair,status,created,stamp,encode(row)))
                    if (alerts(row) if callable(alerts) else alerts) and (not found or found['status']!=status):
                        event=ident+':'+status
                        cur.execute('INSERT IGNORE INTO bishop_app_outbox(user_id,event_id,payload) VALUES(%s,%s,%s)',(int(uid),event,message(row)))
            conn.commit()
        except Exception:conn.rollback();raise
        finally:conn.close()
    def deliver(self,uid,sender,stamp,deadline=None,allowed_modes=None):
        import secrets
        conn=self.db.connect()
        try:
            for row in self.db.query('SELECT event_id,payload FROM bishop_app_outbox WHERE user_id=%s AND sent_at IS NULL AND lease_until<=%s LIMIT 20',(int(uid),stamp)):
                if deadline is not None and time.monotonic()+25>=deadline:break
                token=secrets.token_hex(16)
                with conn.cursor() as cur:
                    won=cur.execute('UPDATE bishop_app_outbox SET lease_token=%s,lease_until=%s WHERE user_id=%s AND event_id=%s AND sent_at IS NULL AND lease_until<=%s',(token,stamp+600,int(uid),row['event_id'],stamp))
                if not won:continue
                if allowed_modes is not None:
                    signal_id=row['event_id'].rsplit(':',1)[0]
                    records=self.db.query('SELECT payload FROM bishop_app_entries WHERE user_id=%s AND signal_id=%s',(int(uid),signal_id))
                    permitted=bool(records) and notification_mode(json.loads(records[0]['payload'])) in allowed_modes
                    if not permitted:
                        # Drop muted queued events; unmuting must not replay old popups.
                        self.db.execute('DELETE FROM bishop_app_outbox WHERE user_id=%s AND event_id=%s AND sent_at IS NULL AND lease_token=%s',(int(uid),row['event_id'],token))
                        continue
                try:ok=sender(row['payload'],chat=int(uid))
                except Exception:ok=False
                if ok:
                    self.db.execute('UPDATE bishop_app_outbox SET sent_at=%s,lease_until=0 WHERE user_id=%s AND event_id=%s AND lease_token=%s',(stamp,int(uid),row['event_id'],token))
        finally:conn.close()


def scan(*,budget=360,timeout=30,now=None,worker=None):
    from slk import db,tenancy,settings
    from slk.live import send_telegram,weekend_paused
    clock=now or datetime.now(UTC);stamp=int(clock.timestamp());deadline=time.monotonic()+budget
    repo=Repository(db);repo.apply_schema()
    users=sorted({tenancy.owner_id(),*(int(r['user_id']) for r in db.query('SELECT user_id FROM app_users'))})
    cursor=int(db.get_setting('bishop_scan_user_cursor','0') or '0')
    users=[u for u in users if u>cursor]+[u for u in users if u<=cursor]
    done=errors=deferred=0
    for uid in users:
        if time.monotonic()+timeout+2>=deadline:break
        with tenancy.scope(uid):
            stored=db.get_settings();vals=settings.load(stored)
            revision_since=int(stored.get('bishop_web_bias_v1_since') or stamp)
            if not stored.get('bishop_web_bias_v1_since') or not vals['bishop_paper_entries']:
                revision_since=stamp
                db.set_setting('bishop_web_bias_v1_since',str(stamp))
            standalone_since=int(stored.get('bishop_standalone_v1_since') or stamp)
            if not stored.get('bishop_standalone_v1_since') or not vals['bishop_paper_entries']:
                standalone_since=stamp
                db.set_setting('bishop_standalone_v1_since',str(stamp))
            episode_since=int(stored.get('bishop_standalone_episode_since') or stamp)
            if not stored.get('bishop_standalone_episode_since'):
                db.set_setting('bishop_standalone_episode_since',str(stamp))
            standalone_since=max(standalone_since,episode_since)
        pairs=vals['pairs'] or (settings.PAIRS if uid==tenancy.owner_id() else tenancy.STARTER['pairs'].split(','))
        preference_selected=set(pairs)
        if weekend_paused(clock) and os.environ.get('GITHUB_EVENT_NAME')=='schedule':
            from slk import instruments
            pairs=[p for p in pairs if instruments.deriv_continuous(p)]
        selected=preference_selected
        # Removing a market stops data acquisition. Show its outstanding paper
        # positions as suspended, rather than manufacturing a close or leaving
        # an apparently current result on the web app.
        active_pairs=[r['pair'] for r in db.query("SELECT DISTINCT pair FROM bishop_app_entries WHERE user_id=%s AND status NOT IN ('WIN','LOSS','BREAK_EVEN','EXPIRED','CANCELLED','REPLACED')",(int(uid),))]
        for removed in set(active_pairs)-selected:
            for row in repo.rows(uid,removed,active=True):
                row['tracking_suspended']='Tracking suspended: this market is no longer selected'
                db.execute('UPDATE bishop_app_entries SET status=%s,payload=%s WHERE user_id=%s AND signal_id=%s',('SUSPENDED',encode(row),int(uid),row['order']['id']))
        if not vals['bishop_paper_entries']:pairs=[p for p in pairs if p in active_pairs]
        states={r['pair']:r for r in repo.states(uid)}
        for pair in pairs:
            if pair not in states:repo.activate(uid,pair,stamp)
        # Previously checked markets rotate behind deferred markets. A persisted
        # account cursor also rotates users when the overall budget is reached.
        pairs=sorted(pairs,key=lambda p:(states.get(p,{}).get('checked_at',0),p))
        for pair in pairs:
            if pair not in states:continue  # activation never backfills old entries
            if time.monotonic()+timeout+2>=deadline:deferred+=1;continue
            existing=repo.rows(uid,pair,active=True)
            since=max(int(states[pair]['activated_at']),revision_since,stamp-7*86400)
            with tenancy.scope(uid):
                bias_rows=db.query('SELECT * FROM bias WHERE pair=%s ORDER BY COALESCE(confirm_time,tap_time) DESC, id DESC',(pair,))
            biases=confirmed_web_biases(bias_rows,vals,clock)
            payload={'standalone_since':iso(max(int(states[pair]['activated_at']),standalone_since,stamp-7*86400)),'confirmed_biases':biases,'pair':pair,'now':iso(stamp),'since':iso(since),'existing':existing,'new_entries':vals['bishop_paper_entries']}
            try:
                if worker:result=worker(payload)
                else:
                    proc=subprocess.run([sys.executable,'-m','slk.bishop_paper','--compute'],input=encode(payload),text=True,capture_output=True,timeout=timeout,check=True)
                    result=json.loads(proc.stdout)
                if 'error' in result:raise ValueError(result['error'])
                repo.persist(uid,pair,result['entries'],stamp,alerts=lambda row:notification_mode(row) in notification_modes(vals))
                repo.note(uid,pair,stamp,result['note']);done+=1
            except subprocess.TimeoutExpired:
                repo.note(uid,pair,stamp,'Deferred: Bishop computation reached its time budget');deferred+=1
            except Exception as exc:
                # Only controlled error text is stored; subprocess stderr may
                # contain broker library output and is never echoed.
                note=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                repo.note(uid,pair,stamp,('Bishop unavailable: '+note)[:200]);errors+=1
        with tenancy.scope(uid):
            delivery_vals=settings.load(db.get_settings())
        repo.deliver(uid,send_telegram,stamp,deadline=deadline,allowed_modes=notification_modes(delivery_vals))
        db.set_setting('bishop_scan_user_cursor',str(uid))
    db.execute("DELETE FROM bishop_app_outbox WHERE sent_at IS NOT NULL AND sent_at<%s",(stamp-30*86400,))
    db.execute("DELETE FROM bishop_app_entries WHERE status IN ('WIN','LOSS','BREAK_EVEN','EXPIRED','CANCELLED','REPLACED') AND updated_at<%s",(stamp-30*86400,))
    print(encode({'strategy':'Bishop','paper_only':True,'markets_ok':done,'unavailable':errors,'deferred':deferred}),flush=True)
    return 0  # Bishop availability must never turn a successful KK scan red


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compute',action='store_true')
    args=parser.parse_args()
    if args.compute:
        try:print(encode(compute(json.load(sys.stdin))))
        except ValueError as exc:print(encode({'error':str(exc)}))
        return 0
    from slk import db
    from slk.jobs import feed_lock
    with feed_lock(db,wait=0) as acquired:
        if not acquired:
            print('Bishop paper scan deferred: shared scanner is busy');return 0
        return scan()


if __name__=='__main__':raise SystemExit(main())

