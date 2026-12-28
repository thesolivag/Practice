"""Public install metadata for Solivag Charts; private API responses stay online-only."""
from pathlib import Path
from fastapi.responses import FileResponse, JSONResponse

STATIC = Path(__file__).resolve().parent / 'static'
HEAD = '''<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#11121b">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Solivag">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="apple-touch-icon" href="/static/pwa/icon-180.png">
<link rel="icon" type="image/png" href="/static/pwa/icon-192.png">'''


def register_routes(app):
    @app.get('/manifest.webmanifest', include_in_schema=False)
    def manifest():
        return JSONResponse({
            'id': '/charts', 'name': 'The Solivag Charts', 'short_name': 'Solivag',
            'description': 'Your IC Markets charts, watchlists and alerts.',
            'start_url': '/charts?source=pwa', 'scope': '/', 'display': 'standalone',
            'background_color': '#11121b', 'theme_color': '#11121b', 'lang': 'en',
            'icons': [{'src': f'/static/pwa/icon-{size}.png', 'sizes': f'{size}x{size}',
                       'type': 'image/png', 'purpose': 'any maskable'} for size in (192, 512)],
        }, media_type='application/manifest+json', headers={'Cache-Control': 'public, max-age=3600'})

    @app.get('/sw.js', include_in_schema=False)
    def worker():
        return FileResponse(STATIC / 'pwa' / 'sw.js', media_type='application/javascript',
                            headers={'Cache-Control': 'no-cache', 'Service-Worker-Allowed': '/'})
