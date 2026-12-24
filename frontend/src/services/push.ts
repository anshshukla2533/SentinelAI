import { apiRequest } from '../api';
import type { DeviceRecord } from '../types';

export const pushSupported = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;

function toBytes(key: string) {
  const text = atob(key.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(key.length / 4) * 4, '='));
  return Uint8Array.from(text, (character) => character.charCodeAt(0));
}

function sameKey(current: ArrayBuffer | null, wanted: Uint8Array) {
  const bytes = new Uint8Array(current ?? new ArrayBuffer(0));
  return bytes.length === wanted.length && bytes.every((value, index) => value === wanted[index]);
}

/** A readable name for the list of devices. */
function deviceName() {
  const agent = navigator.userAgent;
  const browser = [['Edg/', 'Edge'], ['OPR/', 'Opera'], ['Firefox/', 'Firefox'], ['Chrome/', 'Chrome'], ['Safari/', 'Safari']].find(([mark]) => agent.includes(mark))?.[1] ?? 'Browser';
  const system = [['Android', 'Android'], ['iPhone', 'iPhone'], ['iPad', 'iPad'], ['Windows', 'Windows'], ['Mac OS', 'Mac'], ['Linux', 'Linux']].find(([mark]) => agent.includes(mark))?.[1];
  return system ? `${browser} on ${system}` : browser;
}

export async function currentEndpoint() {
  if (!pushSupported()) return null;
  const registration = await navigator.serviceWorker.getRegistration();
  return (await registration?.pushManager.getSubscription())?.endpoint ?? null;
}

export async function turnOnPush(publicKey: string, minSeverity: DeviceRecord['min_severity'], authToken?: string | null) {
  if (await Notification.requestPermission() !== 'granted') {
    throw new Error('This browser blocks notifications for this site. Allow them in the site settings, then try again.');
  }
  await navigator.serviceWorker.register('/sw.js');
  const registration = await navigator.serviceWorker.ready;
  const key = toBytes(publicKey);
  let subscription = await registration.pushManager.getSubscription();
  // Made for an earlier server key, so this server could not use it.
  if (subscription && !sameKey(subscription.options.applicationServerKey, key)) {
    await subscription.unsubscribe();
    subscription = null;
  }
  subscription ??= await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  const { endpoint, keys } = subscription.toJSON();
  return apiRequest<DeviceRecord>('/push/devices', { method: 'POST', json: { endpoint, keys, label: deviceName(), min_severity: minSeverity }, authToken });
}

/** After signing out, this browser must not show the alerts of the person who left. */
export async function forgetPush() {
  try {
    const registration = await navigator.serviceWorker?.getRegistration();
    await (await registration?.pushManager?.getSubscription())?.unsubscribe();
  } catch {
    // Signing out matters more.
  }
}

export async function removeDevice(deviceId: number, authToken?: string | null) {
  return apiRequest<void>(`/push/devices/${deviceId}`, { method: 'DELETE', authToken });
}

export async function testDevice(deviceId: number, authToken?: string | null) {
  return apiRequest<{ state: string; error: string | null }>(`/push/devices/${deviceId}/test`, { method: 'POST', authToken });
}
