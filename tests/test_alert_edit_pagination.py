import sys
from pathlib import Path
from unittest.mock import Mock
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'webapp'))
from slk.user_alerts import Repository


def row(ident=5, **changes):
    return dict(id=ident,user_id=7,pair='EURUSD',condition='crossing',timeframe='H1',side='BUY',level=1.1,status='ACTIVE',expires_at=2000,created_at=500,last_checked=600,options_json=None,lease_until=0,**changes)


def test_keyset_query_is_bounded_and_scoped():
    repo=Repository(None);repo.query=Mock(return_value=[row(5),row(4),row(3)])
    page=repo.list_page(7,2,6,'EURUSD','ACTIVE',now=1000)
    sql,args=repo.query.call_args.args
    assert 'user_id=%s' in sql and 'id<%s' in sql and 'pair=%s' in sql
    assert args==(7,6,'EURUSD','ACTIVE',1000,3)
    assert [x['id'] for x in page['items']]==[5,4]
    assert page['next_before']==4
    assert 'event_json' not in sql


def test_edit_is_owned_and_resets_price_baseline():
    repo=Repository(None);repo.conn=Mock();repo.query=Mock(side_effect=[[row()],[{**row(),'level':1.2}] ]);repo.execute=Mock()
    assert repo.update_level(7,5,1.2,now=1000)['level']==1.2
    assert repo.query.call_args_list[0].args[1]==(5,7)
    sql,args=repo.execute.call_args.args
    assert 'last_quote=NULL' in sql and 'quote_time=NULL' in sql and 'last_checked=GREATEST' in sql
    assert args[-2:]==(5,7)
    repo.conn.commit.assert_called_once()


def test_other_user_cannot_edit_missing_owned_row():
    repo=Repository(None);repo.conn=Mock();repo.query=Mock(return_value=[]);repo.execute=Mock()
    assert repo.update_level(8,5,1.2,now=1000) is None
    repo.execute.assert_not_called()


@pytest.mark.parametrize('change',[{'status':'PAUSED'},{'expires_at':900},{'lease_until':1100}])
def test_noneditable_or_inflight_alert_rejected(change):
    repo=Repository(None);repo.conn=Mock();repo.query=Mock(return_value=[{**row(),**change}]);repo.execute=Mock()
    with pytest.raises(ValueError):repo.update_level(7,5,1.2,now=1000)
    repo.execute.assert_not_called();repo.conn.rollback.assert_called_once()
