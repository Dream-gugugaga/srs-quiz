/* 刷题 PWA service worker
   策略：同源请求一律「网络优先，缓存兜底」。
   - 联网时每次都拿服务器上的最新文件（换成同名的新图/新字体，下次打开就生效，不用改 VERSION）
   - 断网时回落到缓存，刷题界面照常能开
   - 跨域请求（Supabase / DeepSeek 接口）完全不接管，token 既不会写进缓存，也不会被我们改写
   VERSION 只在「换了策略、需要清掉老缓存」时才加一。 */
const VERSION = 'v2';
const CACHE = 'srs-quiz-' + VERSION;
const SHELL = ['./', './index.html', './manifest.webmanifest',
               './icons/icon-192.png', './icons/icon-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(CACHE)
      .then(c => Promise.all(SHELL.map(u => c.add(u).catch(() => null))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

async function networkFirst(req, isNav) {
  try {
    // 导航请求绕过 HTTP 缓存，保证「刚推上去的版本」下一次打开就能看到
    const res = await fetch(req, isNav ? { cache: 'no-cache' } : undefined);
    if (res && res.status === 200 && (res.type === 'basic' || res.type === 'default')) {
      const copy = res.clone();
      caches.open(CACHE).then(c => c.put(isNav ? './index.html' : req, copy)).catch(() => {});
    }
    return res;
  } catch (err) {
    const hit = await caches.match(isNav ? './index.html' : req);
    if (hit) return hit;
    if (isNav) {
      const shell = await caches.match('./');
      if (shell) return shell;
    }
    throw err;
  }
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;   // 跨域（Supabase / AI 接口）不接管
  e.respondWith(networkFirst(req, req.mode === 'navigate'));
});
