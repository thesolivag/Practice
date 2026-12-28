import importlib.util
import json
from contextlib import contextmanager
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('safe_token_install',Path(__file__).resolve().parents[1]/'.github/scripts/ctrader_token_sync.py')
M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)

@pytest.mark.parametrize('scope,allowed',[('SCOPE_VIEW',False),(None,False),('SCOPE_TRADE',True)])
def test_installer_requires_trade_scope_and_verifies_drake_demo(monkeypatch,scope,allowed):
    for key,value in {'CTRADER_ACCESS_TOKEN':'new-access','CTRADER_REFRESH_TOKEN':'new-refresh',
                      **dict(zip(M.KEYS,['111','222','333']))}.items():monkeypatch.setenv(key,value)
    previous={'access_token':'old-access','refresh_token':'old-refresh','expiry':None}
    stored=dict(previous);seen=[];installed=[]
    class Settings:
        def get(self,key,default=None):
            return json.dumps({'demo1':{'env':'demo','login':444}}) if key=='drake_accounts' else default
    class Client:
        permission_scope=scope
        account_is_live=False
        def __init__(self,**k):pass
        def connect(self):pass
        def app_auth(self):pass
        def get_accounts(self,access):return []
        def _account_auth(self,access):seen.append(self.account_id_cfg)
        def get_trader(self):return {}
        def close(self):pass
    @contextmanager
    def lock(settings):yield object()
    def persist(conn,data,current):
        installed.append(data);stored.update(access_token=data['accessToken'],refresh_token=data['refreshToken'])
    monkeypatch.setattr(M,'CTraderClient',Client)
    monkeypatch.setattr(M.tokens,'DbSettings',Settings)
    monkeypatch.setattr(M.tokens,'default_settings',lambda **k:Settings())
    monkeypatch.setattr(M.tokens,'load_tokens',lambda settings:dict(stored))
    monkeypatch.setattr(M.tokens,'_read_pair',lambda c:dict(stored))
    monkeypatch.setattr(M.tokens,'_oauth_lock',lock)
    monkeypatch.setattr(M.tokens,'_persist_pair',persist)
    assert M.main()==(0 if allowed else 1)
    if allowed:
        assert seen==['111','222','333','444'] and len(installed)==1
    else:
        assert stored==previous and not installed and not seen
