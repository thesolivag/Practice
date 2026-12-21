"""Bounded journal/source reads retain legacy list responses and tenant scope."""
import sys
from pathlib import Path
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'webapp'))
import journal_replay


def client_for(db):
    app = FastAPI()
    journal_replay.register_routes(app, lambda: {'id': 42}, db)
    return TestClient(app)


def test_journal_keyset_page_is_scoped_and_bounded():
    db = Mock()
    db.query.return_value = [{'id': 98, 'pair': 'EURUSD'}]
    result = client_for(db).get('/api/journal?limit=20&before=100')
    assert result.status_code == 200
    assert result.json() == [{'id': 98, 'pair': 'EURUSD'}]
    sql, args = db.query.call_args.args
    assert 'user_id=%s AND id<%s ORDER BY id DESC LIMIT %s' in sql
    assert args == (42, 100, 20)


def test_legacy_journal_limit_and_shape_are_unchanged():
    db = Mock()
    db.query.return_value = []
    assert client_for(db).get('/api/journal').json() == []
    assert db.query.call_args.args[1] == (42, 200)


@pytest.mark.parametrize('query', ['limit=0', 'limit=51', 'before=0', 'before=-4', 'limit=word'])
def test_invalid_journal_page_does_not_query(query):
    db = Mock()
    assert client_for(db).get('/api/journal?' + query).status_code == 422
    db.query.assert_not_called()


def test_source_limit_applies_to_each_query_and_merged_result():
    db = Mock()
    db.query.side_effect = [
        [{'id': 3, 'watch_id': 8, 'pair': 'EURUSD', 'event_time': 1700000003}],
        [{'id': 4, 'pair': 'GBPUSD', 'confirm_time': 1700000004}],
        [{'id': 5, 'pair': 'USDJPY', 'created_at': 1700000005}],
        [{'id': 8, 'pair': 'EURUSD', 'event_time': 1700000003}],
    ]
    response = client_for(db).get('/api/replay/sources?limit=2')
    assert response.status_code == 200
    assert [(r['kind'], r['id']) for r in response.json()] == [('entry', 5), ('bias', 4)]
    for call in db.query.call_args_list:
        sql, args = call.args
        assert sql.endswith('LIMIT %s')
        assert args[-1] == 2
    assert db.query.call_args_list[0].args[1][0] == 42
    assert db.query.call_args_list[3].args[1][0] == 42


def test_sources_legacy_bounds_and_invalid_limit():
    db = Mock()
    db.query.return_value = []
    client = client_for(db)
    assert client.get('/api/replay/sources').json() == []
    assert all(call.args[1][-1] == 50 for call in db.query.call_args_list)
    db.query.reset_mock()
    assert client.get('/api/replay/sources?limit=51').status_code == 422
    db.query.assert_not_called()
