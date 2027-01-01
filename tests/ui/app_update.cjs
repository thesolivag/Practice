const {chromium} = require('playwright');
const fs = require('fs');
const path = require('path');
const assert = require('assert');

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH || '/usr/bin/chromium', args: ['--no-sandbox']});
  try {
    const page = await browser.newPage();
    let version = 'aaaa1111aaaa';
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.pathname === '/') return route.fulfill({contentType: 'text/html; charset=utf-8', body: `<!doctype html><html><head><meta name="slk-build" content="${version}"><link rel="stylesheet" href="/static/app_update.css"></head><body><script src="/static/app_update.js"></script></body></html>`});
      if (url.pathname === '/api/app-version') return route.fulfill({contentType: 'application/json', body: JSON.stringify({version})});
      if (url.pathname.startsWith('/static/')) return route.fulfill({contentType: url.pathname.endsWith('.css') ? 'text/css; charset=utf-8' : 'text/javascript; charset=utf-8', body: fs.readFileSync(path.resolve(__dirname, '../../webapp', url.pathname.slice(1)))});
      return route.abort();
    });
    await page.goto('https://slk.test/');
    assert.equal(await page.locator('.app-update-notice').count(), 0);
    version = 'bbbb2222bbbb';
    await page.evaluate(() => window.dispatchEvent(new Event('focus')));
    await page.getByText('Update available').waitFor();
    assert((await page.locator('.app-update-notice p').innerText()).includes(version));
    await page.getByRole('button', {name: 'Later'}).click();
    assert.equal(await page.locator('.app-update-notice').isVisible(), false);
    version = 'cccc3333cccc';
    await page.evaluate(() => window.dispatchEvent(new Event('focus')));
    await page.getByRole('button', {name: 'Reload app'}).waitFor();
    await page.getByRole('button', {name: 'Reload app'}).click();
    await page.waitForURL(/app_refresh=/);
    await page.getByText(`App updated · version ${version}`).waitFor();
    console.log('App update notification and reload passed');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
