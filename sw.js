// DDL#055 — DDL#035 والا سادہ service worker (کوئی کیش نہیں، صفحہ ہمیشہ سیدھا سرور سے)
// DDL#036–051 والے کیش صاف کر کے فوراً قبضہ — تاکہ پرانی کیش شدہ فائل نہ کھلے
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(
  caches.keys().then((k) => Promise.all(k.filter((x) => x.startsWith('ddl-cache-') || x.startsWith('ddl-fonts-')).map((x) => caches.delete(x))))
    .then(() => self.clients.claim())
));
