(() => {
  let promptEvent = null;
  const installed = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const buttons = () => document.querySelectorAll('[data-install-app]');
  const sync = () => buttons().forEach(button => button.hidden = installed());
  function instructions() {
    let dialog = document.getElementById('pwa-install-help');
    if (!dialog) {
      dialog = document.createElement('dialog');dialog.id = 'pwa-install-help';dialog.className = 'charts-picker';
      const heading = document.createElement('h2');heading.textContent = 'Install Solivag';
      const text = document.createElement('p');
      text.textContent = /iPad|iPhone|iPod/.test(navigator.userAgent)
        ? 'Open this chart link in Safari, tap Share, then Add to Home Screen.'
        : 'In Chrome, open the browser menu and choose Install app. If you opened this link inside Telegram, open it in your browser first.';
      const close = document.createElement('button');close.type = 'button';close.textContent = 'Done';close.onclick = () => dialog.close();
      dialog.append(heading,text,close);document.body.append(dialog);
    }
    dialog.showModal();
  }
  window.SolivagInstall = {async open() {
    if (installed()) return;
    if (!promptEvent) return instructions();
    const event = promptEvent;promptEvent = null;await event.prompt();await event.userChoice;sync();
  }};
  window.addEventListener('beforeinstallprompt', event => {event.preventDefault();promptEvent = event;sync();});
  window.addEventListener('appinstalled', () => {promptEvent = null;buttons().forEach(button => button.hidden = true);});
  if ('serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.register('/sw.js', {scope: '/'}).catch(error => console.warn('App installation unavailable:', error.name));
  }
  sync();
})();
