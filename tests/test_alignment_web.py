import os
from unittest.mock import patch
from contextlib import nullcontext
from fastapi.testclient import TestClient
from slk import alignment_web as web


def test_private_menu():
    users,meta={},{"update":-1}
    client=TestClient(web.app)
    headers={"X-Telegram-Bot-Api-Secret-Token":"test"}
    url="/telegram/alignment"
    m={"chat":{"id":7,"type":"private"},"from":{"id":7},"text":"/start","message_id":3}
    u={"update_id":1,"message":m}
    with patch.dict(os.environ,ALIGNMENT_WEBHOOK_SECRET="test"),patch.object(web,"locked",return_value=nullcontext((users,meta))),patch.object(web,"telegram") as api:
        assert client.post(url,json=u).status_code==403
        def post(data):
            return client.post(url,headers=headers,json=data).json()
        assert post(u)["method"]=="sendMessage"
        assert post(u)=={}
        cb={"update_id":2,"callback_query":{"from":{"id":8},"message":m,"id":"a","data":"pause"}}
        assert post(cb)=={}
        assert not users["7"]["paused"]
        cb["callback_query"]["from"]["id"]=7
        assert post(cb)["method"]=="editMessageText"
        assert users["7"]["paused"]
        api.assert_called_once()
        m["text"]="/stop"
        post({"update_id":3,"message":m})
        assert not users


def test_registration():
    import pytest
    with patch.dict(os.environ,RENDER_EXTERNAL_URL="https://example.onrender.com",ALIGNMENT_WEBHOOK_SECRET="test"),patch.object(web,"initialize"),patch.object(web,"telegram") as api:
        api.return_value={"url":"https://other.example/webhook"}
        with pytest.raises(RuntimeError):
            web.register()
        assert api.call_count==1
        api.side_effect=[{"url":""},True,{"url":"https://example.onrender.com/telegram/alignment"}]
        web.register()
        assert api.call_args_list[-2].kwargs["max_connections"]==1
