/* =========================================================
   DDL — Service Worker (MCS جیسا اپڈیٹ نظام)
   ہر ریلیز پر CACHE_NAME میں ورژن بدلیں — index.html کے APP_VERSION اور زپ کے نام کے ساتھ ایک ہی رہے۔
   نیا sw.js بائٹس میں بدلا → براؤزر اسے نیا مانتا ہے → install میں سرور کی تازہ index لی جاتی ہے
   (ورژن ملا کر دیکھا جاتا ہے) → skipWaiting → activate میں پرانے کیش صاف + clients.claim → صفحہ ری لوڈ۔
   ========================================================= */
const CACHE_NAME = 'ddl-cache-DDL#038';
const FONT_CACHE = 'ddl-fonts-v1';
const SW_VERSION = CACHE_NAME.replace('ddl-cache-', '');
const isFontReq = (url) => /\.(ttf|otf|woff2?)$/i.test(url.pathname);
/* فائلیں جو پہلے سے محفوظ ہوں (جو فائل سرور پر نہ ہو اس سے install ناکام نہیں ہوتا) */
const APP_SHELL = ['./manifest.json', './drive.js', './icon.svg', './icon-192.png', './icon-512.png'];

/* Cloudflare Pages: index.html → «/» موڑ (308) کروم کو صفحہ کھولنے پر رد ہوتا ہے — اس لیے ہر جواب صاف نقل */
async function clean(r) {
  if (!r || !r.redirected) return r;
  const body = await r.blob();
  return new Response(body, { status: r.status, statusText: r.statusText, headers: r.headers });
}
try { (function () { const o = FetchEvent.prototype.respondWith; if (o.__pbtNav) return;
  const w = function (p) { const req = this.request; if (!req || req.mode !== 'navigate') return o.call(this, p);
    return o.call(this, Promise.resolve(p).then(async (r) => { if (!r) return fetch(req);
      if (r.redirected) return new Response(await r.blob(), { status: r.status, statusText: r.statusText, headers: r.headers }); return r; }, () => fetch(req))); };
  w.__pbtNav = 1; FetchEvent.prototype.respondWith = w; })(); } catch (e) {}

/* index.html ہمیشہ سرور کی تازہ کاپی — ورژن کے ساتھ مانگ کر (بیچ کی کیش پرانی نہ دے)؛ آئی ہوئی فائل میں یہی ورژن نہ ہو
   تو پرانی کو نیا کہہ کر محفوظ نہیں کرتے: دوبارہ کوشش (4 بار)، ناکام ہو تو پرانا ورژن چلتا رہے */
async function freshIndex(cache) {
  let lastErr = null;
  for (let i = 0; i < 4; i++) {
    try {
      const r = await clean(await fetch('./?v=' + encodeURIComponent(SW_VERSION) + '&t=' + Date.now() + '_' + i, { cache: 'reload' }));
      if (!r.ok) throw new Error('index http ' + r.status);
      const txt = await r.clone().text();
      if (txt.indexOf(SW_VERSION) < 0) throw new Error('stale index');
      await cache.put('./index.html', r.clone());
      await cache.put('./', r.clone());
      return;
    } catch (e) { lastErr = e; await new Promise((res) => setTimeout(res, 1500)); }
  }
  throw lastErr || new Error('index');
}
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => freshIndex(cache).then(() =>
        Promise.all(APP_SHELL.map((u) => cache.add(new Request(u, { cache: 'reload' })).catch(() => {})))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((k) => (k.startsWith('ddl-cache-') || k.startsWith('ddl-fonts-')) && k !== CACHE_NAME && k !== FONT_CACHE)
          .map((k) => caches.delete(k))   /* صرف اپنے پرانے کیش */
    )).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin && url.hostname !== 'fonts.googleapis.com' && url.hostname !== 'fonts.gstatic.com') return;   /* ہیلپ ڈیسک وغیرہ کو ہاتھ نہیں */
  if (url.search.indexOf('aupd=') >= 0) return;   /* اپڈیٹ پرچی کی ورژن جانچ — سیدھی نیٹ سے، کیش میں نہیں */

  if (isFontReq(url)) {
    event.respondWith(caches.open(FONT_CACHE).then((cache) =>
      cache.match(event.request).then((hit) => hit || fetch(event.request).then((resp) => {
        if (resp && resp.status === 200) cache.put(event.request, resp.clone());
        return resp;
      }))));
    return;
  }

  /* صفحہ کھولنا: محفوظ صفحہ فوراً، پیچھے نیٹ سے تازہ؛ کچھ نہ ملے تو خالی جواب کبھی نہیں */
  if (event.request.mode === 'navigate' && url.origin === self.location.origin) {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME);
      const hit = (await cache.match(event.request, { ignoreSearch: true })) || (await cache.match('./')) || (await cache.match('./index.html'));
      const net = fetch(event.request).then(clean);
      if (hit) { net.catch(() => {}); return clean(hit); }
      try { return await net; } catch (e) { return new Response('<meta charset="utf-8"><body style="font-family:sans-serif;padding:40px;text-align:center">⏳ پہلی بار کھولنے کو انٹرنیٹ چاہیے — دوبارہ کوشش ہو رہی ہے<script>setTimeout(function(){location.reload()},3000)</script>', { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8' } }); }
    })());
    return;
  }

  event.respondWith(
    caches.match(event.request).then((cached) => {
      const networkFetch = fetch(event.request).then((response) => {
        if (response && response.status === 200 && url.origin === self.location.origin) { const clone = response.clone(); caches.open(CACHE_NAME).then((c) => c.put(event.request, clone)); }
        return response;
      }).catch(() => cached || Response.error());
      return cached || networkFetch;
    })
  );
});
