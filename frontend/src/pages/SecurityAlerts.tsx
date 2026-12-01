import React, { useEffect, useState } from 'react';
import { api } from '../services/api';

function browserSupportsPush() {
  return window.isSecureContext && 'serviceWorker' in navigator
    && 'Notification' in window && 'PushManager' in window;
}

function keyBytes(key: string) {
  const base64 = key.replace(/-/g, '+').replace(/_/g, '/');
  return Uint8Array.from(atob(base64), char => char.charCodeAt(0));
}

export function SecurityAlerts() {
  const [subscription, setSubscription] = useState<PushSubscription | null>();
  const [subscriptionError, setSubscriptionError] = useState(false);
  const [permission, setPermission] = useState<NotificationPermission | null>(
    () => 'Notification' in window ? Notification.permission : null,
  );
  const [config, setConfig] = useState<{ enabled: boolean; public_key: string | null; registered_endpoint_hashes?: string[]; configuration_reason?: string }>();
  const [accountSubscription, setAccountSubscription] = useState('Checking.');
  const [configError, setConfigError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const supported = browserSupportsPush();

  useEffect(() => {
    let mounted = true;
    const configuration = api.pushConfig().then(result => {
      if (mounted) setConfig(result);
      return result;
    }).catch(() => {
      if (mounted) setConfigError(true);
      return null;
    });
    if (supported) {
      navigator.serviceWorker.getRegistration('/').then(registration =>
        registration?.pushManager.getSubscription()
      ).then(async existing => {
        if (mounted) setSubscription(existing ?? null);
        const result = await configuration;
        let state = 'Not subscribed in this browser';
        if (existing) {
          state = 'Could not confirm current account registration';
          if (result?.registered_endpoint_hashes && typeof crypto !== 'undefined' && crypto.subtle) {
            const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(existing.endpoint));
            const digest = Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, '0')).join('');
            state = result.registered_endpoint_hashes.includes(digest) ? 'Registered for this account' : 'Not registered for this account';
          }
        }
        if (mounted) setAccountSubscription(state);
      }).catch(() => {
        if (mounted) setSubscriptionError(true);
      });
    }
    return () => { mounted = false; };
  }, [supported]);

  const publicKey = config?.enabled ? config.public_key : null;
  const serverStatus = configError
    ? 'Server configuration could not be checked. Confirm the revised backend is running and reload Settings.'
    : !config ? 'Checking server configuration…'
      : publicKey ? 'Configured' : `Unavailable. ${config.configuration_reason || 'Web Push requires VAPID configuration on the backend.'}`;

  async function enable() {
    if (!supported || !publicKey || busy || permission === 'denied') return;
    setBusy(true);
    setMessage('');
    try {
      const permission = await Notification.requestPermission();
      setPermission(permission);
      if (permission !== 'granted') {
        setMessage(permission === 'denied' ? 'Notification permission is blocked in this browser.' : 'Notification permission was dismissed.');
        return;
      }
      const registration = await navigator.serviceWorker.register('/push-worker.js');
      const active = registration.active ? registration : await new Promise<ServiceWorkerRegistration>((resolve, reject) => {
        const timeout = window.setTimeout(() => reject(new Error('The alert service worker did not activate.')), 10000);
        navigator.serviceWorker.ready.then(result => {
          window.clearTimeout(timeout);
          resolve(result);
        }, error => {
          window.clearTimeout(timeout);
          reject(error);
        });
      });
      const existing = await active.pushManager.getSubscription();
      const current = existing ?? await active.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: keyBytes(publicKey),
      });
      try {
        await api.registerPush(current.toJSON());
      } catch (error) {
        if (!existing) await current.unsubscribe().catch(() => false);
        throw error;
      }
      setSubscription(current);
      setAccountSubscription('Registered for this account');
      setSubscriptionError(false);
      setMessage('Security alerts enabled for this browser.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not enable security alerts.');
    } finally {
      setBusy(false);
    }
  }

  async function disable() {
    if (busy) return;
    setBusy(true);
    setMessage('');
    try {
      const registration = await navigator.serviceWorker.getRegistration('/');
      const subscription = await registration?.pushManager.getSubscription();
      if (subscription) {
        // Remove server delivery first; keep the browser endpoint for safe retries.
        await api.removePush(subscription.endpoint);
        await subscription.unsubscribe();
        const remaining = await registration!.pushManager.getSubscription();
        if (remaining) {
          setSubscription(remaining);
          throw new Error('Server subscription removed, but this browser is still subscribed. Click Disable Security Alerts again.');
        }
      }
      setSubscription(null);
      setAccountSubscription('Not registered for this account');
      setSubscriptionError(false);
      setMessage('Security alerts disabled for this browser.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not disable security alerts.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="p-5 rounded-xl bg-[#0b1220] border border-slate-800">
      <h2 className="text-sm font-bold text-white mb-2">Security Alerts / Web Push Notifications</h2>
      <dl className="space-y-1 text-xs text-slate-300 mb-3">
        <div><dt className="inline font-semibold">Server</dt><dd className="inline ml-2">{serverStatus}</dd></div>
        <div>
          <dt className="inline font-semibold">Browser permission</dt>
          <dd className="inline ml-2">{permission === 'default' ? 'Not requested' : permission ?? 'Unavailable'}</dd>
        </div>
        <div>
          <dt className="inline font-semibold">Browser subscription</dt>
          <dd className="inline ml-2">{!supported ? 'Unavailable'
            : subscriptionError ? 'Could not check'
              : subscription === undefined ? 'Checking…' : subscription ? 'Subscribed' : 'Not subscribed'}</dd>
        </div>
        <div><dt className="inline font-semibold">Current account registration</dt><dd className="inline ml-2">{accountSubscription}</dd></div>
      </dl>
      <p className="text-xs text-slate-400 mb-3">Browser permission and a browser subscription can persist when backend configuration is unavailable. Account registration is separate; server configuration alone does not verify delivery.</p>
      {!supported && <p className="text-xs text-slate-400 mb-3">This browser or origin does not support Web Push.</p>}
      {permission === 'denied' && <p className="text-xs text-slate-400 mb-3">Allow notifications in your browser site settings, then reload this page.</p>}
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          disabled={busy || !supported || !publicKey || permission === 'denied'}
          onClick={enable}
          className="px-3 py-2 rounded bg-slate-800 text-cyan-300 text-xs disabled:opacity-50"
        >
          Enable Security Alerts
        </button>
        {subscription && <button type="button" disabled={busy} onClick={disable} className="px-3 py-2 rounded bg-slate-800 text-slate-200 text-xs">
          Disable Security Alerts
        </button>}
      </div>
      {message && <p role="status" className="mt-2 text-xs text-slate-300">{message}</p>}
    </section>
  );
}
