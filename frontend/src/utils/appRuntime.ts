/**
 * App-Ready Runtime Layer (Web + Capacitor Native Shell)
 * - Web (default): uses relative `/api/...` with Cookie session.
 * - Future Capacitor APK/IPA: persists configurable server IP (API_BASE)
 *   and optional Bearer token while reusing 100% of the Vue frontend.
 */

const KEY_API_BASE = 'local_it_api_base'
const KEY_AUTH_TOKEN = 'local_it_auth_token'

export function isNativeApp(): boolean {
  try {
    const cap = (window as any)?.Capacitor
    if (!cap) return false
    if (typeof cap.isNativePlatform === 'function') return Boolean(cap.isNativePlatform())
    return Boolean(cap.platform && cap.platform !== 'web')
  } catch {
    return false
  }
}

export function getApiBase(): string {
  try {
    const saved = (localStorage.getItem(KEY_API_BASE) || '').trim()
    if (saved) return saved.replace(/\/+$/, '')
  } catch {
    // ignore storage restriction
  }
  const envBase = String((import.meta as any).env?.VITE_API_BASE || '').trim()
  return envBase ? envBase.replace(/\/+$/, '') : ''
}

export function setApiBase(raw: string): string {
  const clean = (raw || '').trim().replace(/\/+$/, '')
  try {
    if (clean) localStorage.setItem(KEY_API_BASE, clean)
    else localStorage.removeItem(KEY_API_BASE)
  } catch {
    // ignore
  }
  return clean
}

export function getAuthToken(): string {
  try {
    return (localStorage.getItem(KEY_AUTH_TOKEN) || '').trim()
  } catch {
    return ''
  }
}

export function setAuthToken(token: string) {
  try {
    if (token) localStorage.setItem(KEY_AUTH_TOKEN, token)
    else localStorage.removeItem(KEY_AUTH_TOKEN)
  } catch {
    // ignore
  }
}

export function resolveApiUrl(url: string): string {
  if (!url) return url
  if (/^https?:\/\//i.test(url)) return url
  const base = getApiBase()
  if (!base) return url
  return `${base}${url.startsWith('/') ? url : `/${url}`}`
}
