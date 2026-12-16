#!/usr/bin/env python3
"""Stage Safari resources from the shared extension; never modify Chrome files."""
import argparse
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]

def prepare(output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    for name in ('content.js', 'popup.js', 'popup.html', 'popup.css'):
        shutil.copyfile(ROOT / 'extension' / name, output / name)
    manifest = json.loads((ROOT / 'extension/manifest.json').read_text())
    manifest['background'] = {'scripts': ['credentials.js', 'background.js'], 'persistent': False}
    # Safari lacks Chrome's storage.local.setAccessLevel. Use private background
    # IndexedDB rather than expose bearer credentials through content-script storage.
    manifest['permissions'] = [p for p in manifest.get('permissions', []) if p != 'storage']
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    shutil.copyfile(Path(__file__).with_name('credentials.js'), output / 'credentials.js')
    background = (ROOT / 'extension/background.js').read_text()
    guard = 'chrome.storage.local.setAccessLevel({accessLevel: "TRUSTED_CONTEXTS"});'
    if guard not in background:
        raise RuntimeError('Shared credential setup changed; review the Safari adapter')
    background = background.replace(guard, '').replace('chrome.storage.local.', 'credentialStore.')
    background = background.replace('SLK Chrome extension', 'SLK Safari extension')
    (output / 'background.js').write_text(background)
    popup = (output / 'popup.js').read_text()
    start = popup.index('throw new Error("Install this folder in Chrome first:')
    end = popup.index(');', start) + 2
    popup = popup[:start] + 'throw new Error("Open SLK Chart Alerts from Safari’s Extensions menu. HTML files cannot connect. Generate a Chrome extension code in Telegram → Browsers; that extension code also pairs Safari.");' + popup[end:]
    (output / 'popup.js').write_text(popup)
    with (output / 'popup.css').open('a') as f:
        f.write('\n/* Safari iPhone popup: prevent zoom on focus and horizontal overflow. */\nbody { width: min(320px, 100vw); max-width: 100%; box-sizing: border-box; }\ninput, select, button { font-size: 16px; }\n')
    content = (output / 'content.js').read_text().replace('Click the SLK extension icon and enter an extension code from Telegram Mini App → Browsers.', 'In Safari, open the page menu → Extensions → SLK Chart Alerts and enter an extension code from Telegram Mini App → Browsers.')
    content = content.replace(':host { color:', ':host { -webkit-text-size-adjust:100%; color:')
    content = content.replace('button,input,select { font: inherit; }', 'button,input,select { font: inherit; font-size:16px; }')
    (output / 'content.js').write_text(content)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    prepare(parser.parse_args().output)
