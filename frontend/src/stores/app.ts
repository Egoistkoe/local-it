import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api, jsonPost, type ApiUser, type BrandConfig, type LedgerModule } from '@/api/client'

export const useAppStore = defineStore('app', () => {
  const user = ref<ApiUser | null>(null)
  const authChecked = ref(false)
  let authPromise: Promise<boolean> | null = null
  const brand = ref<BrandConfig>({
    site_name: 'local-it',
    site_subtitle: '企业级现场 IT 资产与业务台账工作台',
    brand_color: '#38bdf8',
    footer_text: '',
  })
  const modules = ref<LedgerModule[]>([])

  const initialTheme: 'dark' | 'light' = (() => {
    try {
      const saved = localStorage.getItem('local_it_theme')
      if (saved === 'dark' || saved === 'light') return saved
    } catch (_) {}
    return 'dark'
  })()
  const theme = ref<'dark' | 'light'>(initialTheme)

  const isAdmin = computed(() => user.value?.role === 'admin')
  const canWrite = computed(() => user.value?.role === 'admin' || user.value?.role === 'operator')

  function applyTheme(t: 'dark' | 'light') {
    theme.value = t
    document.documentElement.setAttribute('data-theme', t)
    document.documentElement.setAttribute('data-vxe-ui-theme', t)
    const meta = document.querySelector('meta[name="color-scheme"]')
    if (meta) meta.setAttribute('content', t)
    try { localStorage.setItem('local_it_theme', t) } catch (_) {}
  }

  function toggleTheme() {
    applyTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  async function loadBrand() {
    try {
      brand.value = await api<BrandConfig>('/api/brand')
      document.title = `${brand.value.site_name || 'local-it'} · IT 资产工作台`
    } catch (_) {}
  }

  async function fetchMe(force = false) {
    if (authChecked.value && !force) return !!user.value
    if (authPromise && !force) return authPromise
    authPromise = (async () => {
      try {
        const r = await api<{ user: ApiUser }>('/api/auth/me')
        user.value = r.user
        authChecked.value = true
        await loadModules()
        return true
      } catch (_) {
        user.value = null
        authChecked.value = true
        return false
      } finally {
        authPromise = null
      }
    })()
    return authPromise
  }

  async function loadModules() {
    try {
      modules.value = await api<LedgerModule[]>('/api/modules')
    } catch (_) {}
  }

  async function login(username: string, password: string) {
    const r = await jsonPost<{ user: ApiUser }>('/api/auth/login', { username, password })
    user.value = r.user
    authChecked.value = true
    await loadModules()
    return r.user
  }

  async function logout() {
    try {
      await jsonPost('/api/auth/logout', {})
    } finally {
      user.value = null
      authChecked.value = true
    }
  }

  function clearSession() {
    user.value = null
    authChecked.value = true
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('local-it:unauthorized', () => {
      clearSession()
      if (!window.location.hash.startsWith('#/login')) {
        window.location.hash = '#/login'
      }
    })
  }

  applyTheme(theme.value)

  return {
    user,
    authChecked,
    brand,
    modules,
    theme,
    isAdmin,
    canWrite,
    applyTheme,
    toggleTheme,
    loadBrand,
    fetchMe,
    loadModules,
    login,
    logout,
    clearSession,
  }
})
