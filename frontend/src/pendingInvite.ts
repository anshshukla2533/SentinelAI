const KEY = 'sentinel-invite';

/** Keeps an invitation link while the person signs in or creates an account. */
export function savePendingInvite(token: string) {
  try {
    sessionStorage.setItem(KEY, token);
  } catch {
    // Storage can be blocked. The person can open the link again after signing in.
  }
}

export function readPendingInvite() {
  try {
    return sessionStorage.getItem(KEY) ?? '';
  } catch {
    return '';
  }
}

export function clearPendingInvite() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // Nothing was stored.
  }
}
