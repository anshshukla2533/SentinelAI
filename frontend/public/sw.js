// Shows alerts while the app is closed. It stores no pages: old monitoring data would mislead.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

self.addEventListener('push', (event) => {
  let alert = {};
  try {
    alert = event.data.json();
  } catch {
    // Browsers require a visible message for every push, so show the default one.
  }
  event.waitUntil(self.registration.showNotification(alert.title || 'Sentinel AI', {
    body: alert.body || 'Open Sentinel AI for details.',
    icon: '/icon-192.png',
    // A later message about the same incident replaces the earlier one.
    tag: alert.tag || undefined,
    renotify: Boolean(alert.tag),
    data: { url: alert.url || '/dashboard' },
  }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const target = new URL(event.notification.data.url, self.location.origin);
  if (target.origin !== self.location.origin) return;
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window' });
    const open = windows.find((client) => new URL(client.url).pathname.startsWith('/dashboard'));
    if (!open) return self.clients.openWindow(target.href);
    await open.focus();
    return open.navigate(target.href);
  })());
});
