import { getAuthToken, resolveApiUrl, setAuthToken } from '@/utils/appRuntime'

export interface ApiUser {
  uid?: number
  id?: number
  username: string
  display_name: string
  role: 'admin' | 'operator' | 'auditor'
}

export interface BrandConfig {
  site_name: string
  site_subtitle: string
  brand_color: string
  footer_text: string
  logo_url?: string
}

export interface LedgerModule {
  id: number
  module_key: string
  name: string
  description: string
  color: string
  table_name: string
  is_builtin: number
  visible: number
  sort_order: number
}

function formatErrorDetail(detail: any, fallback: string): string {
  if (!detail) return fallback
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item === 'string') return item
        if (item && typeof item === 'object') {
          const loc = Array.isArray(item.loc)
            ? item.loc.filter((x: any) => x !== 'body' && x !== 'query' && x !== 'path').join('.')
            : ''
          const msg = item.msg || item.message || JSON.stringify(item)
          return loc ? `${loc}: ${msg}` : String(msg)
        }
        return String(item)
      })
      .filter(Boolean)
    return parts.length ? `参数校验失败：${parts.join('；')}` : fallback
  }
  if (typeof detail === 'object') {
    return detail.message || detail.msg || JSON.stringify(detail)
  }
  return String(detail)
}

export async function api<T = any>(url: string, opts: RequestInit = {}): Promise<T> {
  const token = getAuthToken()
  const headers = new Headers(opts.headers || {})
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  const res = await fetch(resolveApiUrl(url), {
    credentials: 'include',
    ...opts,
    headers,
  })
  const ct = res.headers.get('content-type') || ''
  const data = ct.includes('application/json') ? await res.json() : await res.text()
  if (!res.ok) {
    if (res.status === 401 && !url.includes('/api/auth/login') && !url.includes('/api/auth/me')) {
      setAuthToken('')
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('local-it:unauthorized'))
      }
    }
    const rawDetail = typeof data === 'object' && data && 'detail' in data ? (data as any).detail : (typeof data === 'string' && data.trim() ? data.trim() : '')
    const msgText = formatErrorDetail(rawDetail, res.statusText || `HTTP ${res.status}`)
    const err: any = new Error(msgText)
    err.status = res.status
    throw err
  }
  return data as T
}

export const jsonPost = <T = any>(url: string, body: unknown) =>
  api<T>(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

export const jsonPut = <T = any>(url: string, body: unknown) =>
  api<T>(url, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

export const apiDelete = <T = any>(url: string) => api<T>(url, { method: 'DELETE' })
