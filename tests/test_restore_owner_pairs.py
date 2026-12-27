import json
from contextlib import nullcontext
from unittest.mock import patch
from slk import restore_owner_pairs as restore
from slk import alignment_web as web
from slk import alignment_bot as bot


def test_original_preset_has_28_forex_pairs_and_metals():
    assert len(restore.PAIRS)==28
    assert len(set(restore.PRESET))==30
    pairs=restore.merge_bias('EURUSD,BTCUSD,DVR75,DVR25,DVCRYETHUSD')
    assert set(restore.PRESET).issubset(pairs)
    assert {'BTCUSD','DVR75','DVR25','DVCRYETHUSD'}.issubset(pairs)
    assert pairs==restore.merge_bias(','.join(pairs))


def test_alignment_merge_preserves_timeframes_pause_and_manual_selections():
    original={**bot.initial(),'pairs':{'BTCUSD':'D H4','EURUSD':'W D'},'paused':True,'last':{'BTCUSD':{'status':'UP'}},'offset':123}
    merged=restore.merge_alignment(original)
    assert len(merged['pairs'])==31
    assert merged['pairs']['BTCUSD']=='D H4'
    assert merged['pairs']['EURUSD']=='W D'
    assert merged['last']==original['last'] and merged['offset']==123
    assert merged['paused'] and not merged['refresh']
    assert original['pairs']=={'BTCUSD':'D H4','EURUSD':'W D'}
    assert merged==restore.merge_alignment(merged)


def test_next_menu_does_not_reduce_explicitly_restored_preset_to_three():
    state=restore.merge_alignment(bot.initial())
    users={'7':state}
    update={'message':{'chat':{'id':7,'type':'private'},'from':{'id':7},'text':'/pairs'}}
    bot.handle(users,update)
    assert set(users['7']['pairs'])==set(restore.PRESET)


class Conn:
    def __init__(self,rows):self.rows=rows
    def close(self):pass
    def cursor(self):return self
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def execute(self,*args):pass
    def fetchall(self):return self.rows


def test_scheduled_alignment_tick_selects_restored_watchlist():
    state=restore.merge_alignment(bot.initial())
    state['pairs']['BTCUSD']='D H4'
    users={'7':state}
    rows=[{'uid':7,'prefs':json.dumps(state),'last_update':42}]
    result={('EURUSD','W D H4'):('UP','test')}
    with patch.object(web,'initialize'),patch.object(web,'migrate_default_watchlists'),patch.object(web.db,'connect',return_value=Conn(rows)),patch.object(web,'locked',return_value=nullcontext((users,{'update':42}))),patch.object(bot,'batch',return_value=result) as batch,patch.object(bot,'deliver') as deliver:
        web.tick()
    targets=batch.call_args.args[0]
    assert len(targets['7'][1])==31
    assert targets['7'][1]['BTCUSD']=='D H4'
    assert targets['7'][2] is True
    assert users['7']['refresh'] is False
    assert deliver.call_count==1


def test_paused_subscriptions_without_manual_refresh_are_not_scanned():
    state=restore.merge_alignment({**bot.initial(),'paused':True})
    rows=[{'uid':7,'prefs':json.dumps(state),'last_update':42}]
    with patch.object(web,'initialize'),patch.object(web,'migrate_default_watchlists'),patch.object(web.db,'connect',return_value=Conn(rows)),patch.object(bot,'batch') as batch:
        web.tick()
    batch.assert_not_called()
