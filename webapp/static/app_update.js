(() => {
  const current = document.querySelector('meta[name="slk-build"]')?.content;
  if (!current) return;
  let dismissed = '';
  let pending = '';
  let checking = false;
  let notice;

  function show(version) {
    pending = version;
    if (dismissed === version) return;
    if (!notice) {
      notice = document.createElement('aside');
      notice.className = 'app-update-notice';
      notice.setAttribute('role', 'status');
      notice.setAttribute('aria-live', 'polite');
      notice.innerHTML = '<strong>Update available</strong><p></p><div class="app-update-actions"><button type="button" data-update-later>Later</button><button type="button" data-update-now>Reload app</button></div>';
      notice.querySelector('[data-update-later]').addEventListener('click', () => {
        dismissed = pending;
        notice.hidden = true;
      });
      notice.querySelector('[data-update-now]').addEventListener('click', () => {
        try { sessionStorage.setItem('slk-reloading-build', pending); } catch (_) { /* storage may be disabled */ }
        const url = new URL(location.href);
        url.searchParams.set('app_refresh', String(Date.now()));
        location.replace(url.href);
      });
      document.body.append(notice);
    }
    notice.querySelector('p').textContent = `Version ${version} is ready. Reload to get the latest changes.`;
    notice.hidden = false;
  }

  async function check() {
    if (checking || document.hidden) return;
    checking = true;
    try {
      const response = await fetch('/api/app-version', {cache: 'no-store', credentials: 'same-origin'});
      if (!response.ok) return;
      const data = await response.json();
      if (typeof data.version === 'string' && data.version && data.version !== current) show(data.version);
    } catch (_) { /* An offline app can check again when the network returns. */ }
    finally { checking = false; }
  }

  try {
    const reloading = sessionStorage.getItem('slk-reloading-build');
    if (reloading && reloading === current) {
      sessionStorage.removeItem('slk-reloading-build');
      const toast = document.createElement('div');
      toast.className = 'app-update-notice app-update-toast';
      toast.setAttribute('role', 'status');
      toast.textContent = `App updated · version ${current}`;
      document.body.append(toast);
      setTimeout(() => toast.remove(), 5000);
    }
  } catch (_) { /* storage may be disabled */ }
  check();
  setInterval(check, 60000);
  document.addEventListener('visibilitychange', check);
  window.addEventListener('focus', check);
  window.addEventListener('online', check);
})();
