// دَبْلَة · كاش بسيط للواجهة فقط (الـAPI دائماً من الشبكة)
const C='dabla-v5';const A=['/','/index.html','/app.js','/scene.html','/cards.html','/media.js','/vis.js','/manifest.json','/fonts/Tajawal-Regular.ttf','/fonts/Tajawal-Bold.ttf','/fonts/Tajawal-Black.ttf'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(A)));self.skipWaiting();});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))));self.clients.claim();});
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(u.pathname.startsWith('/api/')||e.request.method!=='GET')return;e.respondWith(fetch(e.request).then(r=>{const cp=r.clone();caches.open(C).then(c=>c.put(e.request,cp));return r;}).catch(()=>caches.match(e.request)));});
