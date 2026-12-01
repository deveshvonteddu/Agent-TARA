self.addEventListener('push', event => {
  let alert;
  try {
    alert = event.data?.json();
  } catch {
    return;
  }
  if (!alert || !['High', 'Critical'].includes(alert.severity)) return;
  event.waitUntil(self.registration.showNotification('TARA security alert', {
    body: alert.severity + ' severity. Open TARA to review findings.',
  }));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const target = new URL('/assessments', self.location.origin);
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const client of windows) {
      if (new URL(client.url).origin !== target.origin) continue;
      try {
        const navigated = await client.navigate(target.href);
        if (navigated) return navigated.focus();
      } catch {
        // A closed tab can be replaced by a new window.
      }
    }
    return self.clients.openWindow(target.href);
  })());
});
