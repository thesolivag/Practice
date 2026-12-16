// Runs only in the extension background page. Content scripts run in the
// visited site's origin and cannot read this extension-origin IndexedDB.
const credentialStore = (() => {
  let opening;
  function database() {
    if (!opening) opening = new Promise((resolve, reject) => {
      const request = indexedDB.open('slk-private-session', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('session');
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => { opening = null; reject(new Error('Could not open private extension storage')); };
    });
    return opening;
  }
  async function run(mode, action) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('session', mode), result = {};
      action(tx.objectStore('session'), result);
      tx.oncomplete = () => resolve(result);
      tx.onerror = tx.onabort = () => reject(new Error('Could not save the extension session'));
    });
  }
  return {
    get: keys => run('readonly', (store, result) => {
      for (const key of typeof keys === 'string' ? [keys] : keys) {
        const request = store.get(key); request.onsuccess = () => { result[key] = request.result; };
      }
    }),
    set: values => run('readwrite', store => {
      for (const [key, value] of Object.entries(values)) store.put(value, key);
    }),
    remove: keys => run('readwrite', store => {
      for (const key of typeof keys === 'string' ? [keys] : keys) store.delete(key);
    }),
  };
})();
