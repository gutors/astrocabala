/* Service Worker minimalista da AstroCabala.
 * Não faz cache de páginas autenticadas para evitar dados desatualizados
 * ou vazamento de sessão entre usuários.
 */

const OFFLINE_HTML = `<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="theme-color" content="#183e33">
  <title>Sem conexão · AstroCabala</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      padding: 24px;
      background: #edf3ef;
      color: #172e2b;
      font: 16px/1.5 system-ui, -apple-system, sans-serif;
    }
    .card {
      max-width: 420px;
      width: 100%;
      background: #ffffff;
      border: 1px solid #c7d5cf;
      border-radius: 14px;
      padding: 28px 24px;
      text-align: center;
    }
    h1 {
      margin: 0 0 8px;
      font: 400 1.5rem/1.2 Georgia, serif;
      color: #183e33;
    }
    p {
      margin: 0 0 20px;
      color: #506a64;
    }
    button {
      background: #245c4a;
      color: #ffffff;
      border: 0;
      border-radius: 8px;
      padding: 11px 20px;
      font: 600 15px/1.2 system-ui, sans-serif;
      cursor: pointer;
    }
  </style>
</head>
<body>
  <main class="card">
    <h1>Você está sem conexão</h1>
    <p>Verifique sua internet e tente novamente para abrir a AstroCabala.</p>
    <button type="button" onclick="window.location.reload()">Tentar novamente</button>
  </main>
</body>
</html>`;

self.addEventListener('install', function () {
  self.skipWaiting();
});

self.addEventListener('activate', function (event) {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', function (event) {
  if (event.request.method !== 'GET') {
    return;
  }
  if (event.request.mode !== 'navigate') {
    return;
  }
  event.respondWith(
    fetch(event.request).catch(function () {
      return new Response(OFFLINE_HTML, {
        status: 503,
        headers: {
          'Content-Type': 'text/html; charset=utf-8',
        },
      });
    })
  );
});

self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (clientList) {
      for (let i = 0; i < clientList.length; i += 1) {
        const client = clientList[i];
        if ('focus' in client) {
          return client.focus();
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow(targetUrl);
      }
      return undefined;
    })
  );
});
