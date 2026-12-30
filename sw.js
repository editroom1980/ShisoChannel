// しそチャンNET（本番）の「新番組のお知らせ」の受け皿（2026-10-22。lab の sw-lab.js と同じ作り）
// ★ページを溜め込む役目は持たない＝アプリは今までどおり「開けば必ず最新」。番組表を直したのに古い画面が出る事故を起こさない
// ★lab 5.03 で本番へ（2026-12-07 依頼者「両方やって」）：通信が無くて本番の画面を開けなかった時だけ、
//   lab 4.98（sw-lab.js・実機OK）と同じ「インターネットにつながっていません」の案内を返す。通信がある時は毎回ネットから読む（何も溜めない）
// 届く知らせの中身は空。受付係の /push/latest を読みに行き「新番組：○○」を出す
var API = 'https://vault.shisochan.net';
var PAGE = 'index.html?ntf=1';       // 通知を押した時に開くページ（src=home は付けない＝ホーム画面からの起動の数を狂わせない）

self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });

// 通信が無い時の案内（ダウンロード版の www/index.html と同じ文・同じ色。動き（点滅・回る印など）は付けない＝決まり11）
function offlinePage(url) {
  return '<!doctype html><html lang="ja"><head><meta charset="utf-8">'
    + '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
    + '<meta name="theme-color" content="#1e3a28">'
    + '<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#1e3a28">'
    + '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">'
    + '<title>しそチャンNET</title><style>'
    + 'html,body{margin:0;height:100%;background:#1e3a28;color:#fff;font-family:-apple-system,"Hiragino Sans",sans-serif;'
    + '-webkit-text-size-adjust:100%;text-size-adjust:100%;}'
    + '.b{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;text-align:center;padding:24px;box-sizing:border-box;}'
    + '.t{font-size:26px;font-weight:800;letter-spacing:1px}.t em{color:#d8b24a;font-style:normal}'
    + '.m{font-size:15px;line-height:1.7;opacity:.85}.m span{display:block;white-space:nowrap}'
    + 'button{margin-top:6px;font-size:16px;font-weight:700;padding:12px 28px;border:0;border-radius:8px;background:#c9982c;color:#1e2a22;font-family:inherit}'
    + '.s{font-size:13px;opacity:.6;min-height:1.4em}'
    // 高さが極端に低い画面（横向きの小さい端末・高さ200px など）でも上下が切れないよう詰める
    + '@media (max-height:320px){.b{gap:6px;padding:8px 24px}.t{font-size:20px}.m{font-size:13px;line-height:1.5}'
    + 'button{margin-top:2px;font-size:14px;padding:8px 22px}.s{font-size:12px}}'
    + '</style></head><body><div class="b" id="sc-offline"><div class="t">しそチャン<em>NET</em></div>'
    + '<div class="m"><span>インターネットに</span><span>つながっていません。</span><span>つながると、自動で</span><span>放送の画面に戻ります。</span></div>'
    + '<button id="re">もう一度読み込む</button><div class="s" id="st">つながるのを待っています</div></div>'
    + '<script>(function(){var U=' + JSON.stringify(url) + ',going=false,st=document.getElementById("st");'
    + 'function go(){if(going)return;going=true;st.textContent="読み込んでいます";location.replace(U);}'
    + 'function check(){if(going)return;fetch(U,{cache:"no-store"}).then(function(r){if(r&&r.ok)go();},function(){});}'
    + 'document.getElementById("re").addEventListener("click",function(){going=false;go();});'
    + 'window.addEventListener("online",check);setInterval(check,5000);setTimeout(check,1500);})();</script>'
    + '</body></html>';
}

// ページを開く時（移動）だけ見る。まずネットから読み、読めなかった時だけ案内を返す。画像・番組表などの読み込みには触らない
self.addEventListener('fetch', function (e) {
  var r = e.request;
  if (r.mode !== 'navigate' || r.method !== 'GET') return;
  // 本番の受け皿は場所全体が受け持ちなので、本番の画面（/・/index.html）を開く時だけ見る。lab・管理アプリ・ヘルプなどには触らない
  var path = new URL(r.url).pathname;
  if (path !== '/' && path !== '/index.html') return;
  e.respondWith(fetch(r).catch(function () {
    return new Response(offlinePage(r.url), { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } });
  }));
});

// アイコンの数字は「まだ見ていない新番組の数」。アプリを開くと、アプリがこの数を正しい値に直す
function bumpBadge() {
  return caches.open('sc-ntf').then(function (c) {
    return c.match('/__badge').then(function (m) { return m ? m.text() : '0'; })
      .then(function (t) {
        var n = (parseInt(t, 10) || 0) + 1;
        return c.put('/__badge', new Response(String(n))).then(function () { return n; });
      });
  }).catch(function () { return 1; });
}

// ★本番 4.19（lab 5.29・総点検 J3-09）：受付係の返事を待つのは5秒まで。来なければ「新しい番組が入りました」で出す
//   （待ち続けると通知が出ない。iPhone は、通知を出さない受け取りが続くと、受け取り自体を止めることがある）
function latest() {
  return new Promise(function (ok) {
    var t = setTimeout(function () { ok({}); }, 5000);
    fetch(API + '/push/latest', { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; })
      .then(function (v) { clearTimeout(t); ok(v || {}); });
  });
}

self.addEventListener('push', function (e) {
  e.waitUntil(
    latest()
      .then(function (info) {
        return bumpBadge().then(function (n) {
          try { if (self.navigator.setAppBadge) self.navigator.setAppBadge(n).catch(function () {}); } catch (_) {}
          var url = PAGE + (info.key ? '&prog=' + encodeURIComponent(info.key) : '');
          // ★iPhone は、知らせが届いたら必ず通知を出さないと受け取りを止められる＝中身が読めなくても出す
          return self.registration.showNotification('しそチャンNET', {
            body: info.title ? '新番組：' + info.title : '新しい番組が入りました',
            icon: 'icon-192.png',
            tag: 'shisochan-new',
            renotify: true,
            data: { url: url }
          });
        });
      })
  );
});

// 通知を押した：アプリが開いていればそれを前に出して新番組のページへ、無ければ開く
self.addEventListener('notificationclick', function (e) {
  e.notification.close();
  var url = new URL((e.notification.data && e.notification.data.url) || PAGE, self.registration.scope).href;
  e.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (cs) {
      for (var i = 0; i < cs.length; i++) {
        var c = cs[i];
        // 本番の受け皿は場所全体が受け持ちなので、lab や管理アプリの窓は横取りしない（本番の画面だけ）
        var path = new URL(c.url).pathname;
        if ((path === '/' || path === '/index.html') && 'focus' in c) {
          return c.focus().then(function (w) { return w && w.navigate ? w.navigate(url) : null; }).catch(function () {});
        }
      }
      return self.clients.openWindow ? self.clients.openWindow(url) : null;
    })
  );
});

// ★本番 4.19（lab 5.29・総点検 J3-04）：ブラウザが通知の宛先を変えた時に、新しい宛先を受付係へ預け直す。
//   設定で「切」にした時はこの知らせは来ない。ここで失敗しても、次にアプリを開いた時に本体が確かめて預け直す
self.addEventListener('pushsubscriptionchange', function (e) {
  var old = e.oldSubscription, key = old && old.options && old.options.applicationServerKey;
  function post(p, b) { return fetch(API + p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }); }
  if (!e.newSubscription && !key) return;
  e.waitUntil(
    Promise.resolve(e.newSubscription || self.registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key }))
      .then(function (sb) { return post('/push/sub', { sub: sb.toJSON(), lab: false }).then(function (r) { return r.ok && old && old.endpoint !== sb.endpoint ? post('/push/unsub', { endpoint: old.endpoint }) : null; }); })
      .catch(function () {})
  );
});
