from io import BytesIO
from PIL import Image
from test_webapp import client
import re


def test_chart_manifest_and_real_launcher_icons(client):
    response=client.get('/manifest.webmanifest')
    assert response.status_code==200
    assert response.headers['content-type'].startswith('application/manifest+json')
    manifest=response.json()
    assert manifest['display']=='standalone' and manifest['start_url'].startswith('/charts')
    assert manifest['id']=='/charts' and manifest['scope']=='/'
    for icon in manifest['icons']:
        response=client.get(icon['src'])
        assert response.status_code==200
        image=Image.open(BytesIO(response.content))
        size=int(icon['sizes'].split('x')[0])
        assert image.size==(size,size)


def test_standalone_page_is_installable_without_changing_telegram_page(client):
    page=client.get('/charts').text
    assert 'rel="manifest"' in page and 'apple-touch-icon' in page
    assert '/static/pwa/install.js' in page
    assert 'rel="manifest"' not in client.get('/').text
    worker=client.get('/sw.js')
    assert worker.status_code==200 and 'javascript' in worker.headers['content-type']
    assert worker.headers['service-worker-allowed']=='/'
    assert worker.headers['cache-control']=='no-cache'


def test_offline_page_and_worker_keep_private_market_data_out_of_cache(client):
    page=client.get('/static/pwa/offline.html')
    assert page.status_code==200 and "You're offline" in page.text
    worker=client.get('/sw.js').text
    assert "url.pathname.startsWith('/api/')" in worker
    assert "request.headers.has('Authorization')" in worker
    assert "request.headers.has('X-Telegram-Init-Data')" in worker
    assert 'cache.put' not in worker
    assert "PUBLIC = [OFFLINE" in worker


def test_app_build_check_and_assets_are_versioned(client):
    version = client.get('/api/app-version')
    assert version.status_code == 200
    assert version.headers['cache-control'] == 'no-store'
    build = version.json()['version']
    assert re.fullmatch(r'[a-f0-9]{12}', build)
    for route in ('/', '/charts'):
        page = client.get(route)
        assert page.headers['cache-control'] == 'no-store'
        assert f'<meta name="slk-build" content="{build}">' in page.text
        assert f'/static/app_update.js?v={build}' in page.text
        assert f'/static/app_update.css?v={build}' in page.text
        assert f'/static/app.js?v={build}' in page.text
