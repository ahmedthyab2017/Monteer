/* يخزّن واجهة التطبيق فقط ليفتح بسرعة — الطلبات /api تذهب للخادم دائماً */
const C='monteer-v5', SHELL=['/','/index.html','/style.css','/app.js','/manifest.webmanifest','/icon.png','/fonts/Tajawal-Regular.ttf','/fonts/Tajawal-Bold.ttf','/fonts/Tajawal-Black.ttf'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(SHELL)));self.skipWaiting();});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))));self.clients.claim();});
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.pathname.includes('/api/')||u.pathname.startsWith('/dabla/'))return;
  e.respondWith(fetch(e.request).then(r=>{const cp=r.clone();caches.open(C).then(c=>c.put(e.request,cp));return r;}).catch(()=>caches.match(e.request)));});
