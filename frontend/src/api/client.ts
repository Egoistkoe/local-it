import { getAuthToken, resolveApiUrl } from '@/utils/appRuntime'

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
    const detail = typeof data === 'object' && data && 'detail' in data ? (data as any).detail : res.statusText
    const err: any = new Error(detail || `HTTP ${res.status}`)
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
