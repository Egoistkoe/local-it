<template>
  <dialog
    id="ef-mobile-drawer"
    ref="dialogRef"
    class="ef-mob-dialog"
    aria-label="移动端主导航菜单"
    @click="onDialogClick"
    @cancel="onDialogCancel"
  >
    <div ref="scrollerRef" class="ef-mob-scroller">
      <nav ref="sheetRef" class="ef-mob-sheet" aria-label="主导航">
        <div class="sheet-prism" aria-hidden="true" />

        <header class="sheet-head ef-stripes">
          <div class="sheet-brand">
            <img
              v-if="store.brand.logo_url"
              :src="store.brand.logo_url"
              alt="Logo"
              class="sheet-logo"
            />
            <div v-else class="sheet-mark mono" aria-hidden="true">IT</div>
            <div class="sheet-brand-meta">
              <div class="sheet-brand-name truncate">{{ store.brand.site_name || 'local-it' }}</div>
              <div class="sheet-user mono truncate">
                {{ store.user?.display_name || store.user?.username || 'OPERATOR' }} · {{ roleLabel }}
              </div>
            </div>
          </div>

          <button
            ref="closeBtnRef"
            type="button"
            class="sheet-close"
            aria-label="关闭导航菜单"
            autofocus
            @click="closeDrawer"
          >
            ×
          </button>
        </header>

        <div class="sheet-body">
          <!-- Tier 1: Core Workspace -->
          <div class="sheet-sec">
            <div class="sheet-sec-lbl mono">01 // WORKSPACE</div>
            <button
              type="button"
              class="sheet-item"
              :class="{ active: route.path === '/dashboard' }"
              @click="go('/dashboard')"
            >
              <span class="sheet-item-dot" aria-hidden="true" />
              <span>总览仪表盘</span>
            </button>
            <button
              type="button"
              class="sheet-item"
              :class="{ active: route.path === '/assets' }"
              @click="go('/assets')"
            >
              <span class="sheet-item-dot" aria-hidden="true" />
              <span>{{ assetModName }}</span>
            </button>
          </div>

          <!-- Tier 2: Business Ledgers -->
          <div v-if="businessModules.length || store.isAdmin" class="sheet-sec">
            <div class="sheet-sec-lbl mono">02 // BUSINESS LEDGERS</div>
            <button
              v-for="mod in businessModules"
              :key="mod.module_key"
              type="button"
              class="sheet-item"
              :class="{ active: route.path === (mod.module_key === 'gmp' ? '/gmp' : `/ledger/${mod.module_key}`) }"
              @click="go(mod.module_key === 'gmp' ? '/gmp' : `/ledger/${mod.module_key}`)"
            >
              <span class="sheet-item-dot" :style="{ background: mod.color || 'var(--ef-yellow)' }" aria-hidden="true" />
              <span class="truncate">{{ mod.name }}</span>
            </button>
            <button
              v-if="!businessModules.length && store.isAdmin"
              type="button"
              class="sheet-item"
              @click="go('/modules')"
            >
              <span class="sheet-item-dot" aria-hidden="true" />
              <span>+ 新增业务台账</span>
            </button>
          </div>

          <!-- Tier 3: System & Operations -->
          <div class="sheet-sec">
            <div class="sheet-sec-lbl mono">03 // SYSTEM &amp; AUDIT</div>
            <button
              type="button"
              class="sheet-item"
              :class="{ active: route.path === '/system/employees' }"
              @click="go('/system/employees')"
            >
              <span class="sheet-item-dot" aria-hidden="true" />
              <span>员工档案</span>
            </button>
            <button
              type="button"
              class="sheet-item"
              :class="{ active: route.path === '/system/logs' }"
              @click="go('/system/logs')"
            >
              <span class="sheet-item-dot" aria-hidden="true" />
              <span>变更审计</span>
            </button>
            <button
              type="button"
              class="sheet-item"
              :class="{ active: route.path === '/system/reports' }"
              @click="go('/system/reports')"
            >
              <span class="sheet-item-dot" aria-hidden="true" />
              <span>导入与报表</span>
            </button>
            <button
              v-if="store.isAdmin"
              type="button"
              class="sheet-item"
              :class="{ active: route.path === '/modules' }"
              @click="go('/modules')"
            >
              <span class="sheet-item-dot" aria-hidden="true" />
              <span>模块化配置</span>
            </button>
            <button
              type="button"
              class="sheet-item"
              :class="{ active: route.path === '/system/settings' }"
              @click="go('/system/settings')"
            >
              <span class="sheet-item-dot" aria-hidden="true" />
              <span>账号与系统设置</span>
            </button>
          </div>
        </div>

        <footer class="sheet-foot">
          <div class="sheet-util-grid">
            <button type="button" class="sheet-util-btn" @click="toggleTheme">
              主题：{{ store.theme === 'dark' ? '终端黑' : '工程白' }}
            </button>
            <button type="button" class="sheet-util-btn mono" @click="replaySplash">
              BOOT
            </button>
          </div>
          <button type="button" class="sheet-logout ef-stripes" @click="handleLogout">
            退出登录
          </button>
        </footer>
      </nav>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'

const emit = defineEmits<{
  (e: 'state-change', open: boolean): void
  (e: 'logout'): void
}>()

const store = useAppStore()
const route = useRoute()
const router = useRouter()

const dialogRef = ref<HTMLDialogElement | null>(null)
const scrollerRef = ref<HTMLElement | null>(null)
const sheetRef = ref<HTMLElement | null>(null)
const closeBtnRef = ref<HTMLButtonElement | null>(null)

let observer: IntersectionObserver | null = null
let isOpen = false
let closeGuardTimer: ReturnType<typeof setTimeout> | null = null

const assetModName = computed(() => (store.modules || []).find((m) => m.module_key === 'asset')?.name || '资产台账')
const businessModules = computed(() => (store.modules || []).filter((m) => m.module_key !== 'asset' && m.visible))
const roleLabel = computed(() => {
  const r = store.user?.role
  if (r === 'admin') return '管理员'
  if (r === 'auditor') return '审计只读'
  return '现场运维'
})

function onScrollFallback() {
  const dialog = dialogRef.value
  const scroller = scrollerRef.value
  const sheet = sheetRef.value
  if (!dialog || !scroller || !sheet || !sheet.offsetWidth) return
  const ratio = Math.max(0, Math.min(1, 1 - scroller.scrollLeft / sheet.offsetWidth))
  dialog.style.setProperty('--drawer-backdrop', String(ratio))
}

function finalizeClose() {
  if (closeGuardTimer) {
    clearTimeout(closeGuardTimer)
    closeGuardTimer = null
  }
  const dialog = dialogRef.value
  if (!dialog || !dialog.open) return
  dialog.close()
  isOpen = false
  emit('state-change', false)
}

async function openDrawer() {
  const dialog = dialogRef.value
  const scroller = scrollerRef.value
  if (!dialog || !scroller) return
  if (dialog.open) return

  dialog.showModal()
  isOpen = true
  emit('state-change', true)

  if (!CSS.supports('scroll-initial-target', 'nearest')) {
    scroller.scrollTo({ left: scroller.offsetWidth, behavior: 'instant' as ScrollBehavior })
    await new Promise<void>((r) => requestAnimationFrame(() => requestAnimationFrame(() => r())))
  }
  scroller.scrollTo({ left: 0, behavior: 'auto' })
  closeBtnRef.value?.focus?.({ preventScroll: true })
}

function closeDrawer() {
  const dialog = dialogRef.value
  const scroller = scrollerRef.value
  if (!dialog || !dialog.open || !scroller) return
  scroller.scrollTo({ left: scroller.offsetWidth, behavior: 'auto' })
  if (closeGuardTimer) clearTimeout(closeGuardTimer)
  closeGuardTimer = setTimeout(() => {
    if (isOpen && dialog.open) finalizeClose()
  }, 420)
}

function onDialogClick(e: MouseEvent) {
  if (sheetRef.value && !sheetRef.value.contains(e.target as Node)) {
    closeDrawer()
  }
}

function onDialogCancel(e: Event) {
  if (e.cancelable) {
    e.preventDefault()
    closeDrawer()
  }
}

function go(path: string) {
  closeDrawer()
  if (route.path !== path) router.push(path)
}

function toggleTheme() {
  store.toggleTheme()
}

function replaySplash() {
  closeDrawer()
  window.dispatchEvent(new CustomEvent('local-it:replay-splash'))
}

function handleLogout() {
  closeDrawer()
  emit('logout')
}

onMounted(() => {
  const dialog = dialogRef.value
  const scroller = scrollerRef.value
  const sheet = sheetRef.value
  if (!dialog || !scroller || !sheet) return

  if (!CSS.supports('animation-timeline: scroll()')) {
    scroller.addEventListener('scroll', onScrollFallback, { passive: true })
  }

  const visibleThreshold = 1 / Math.max(320, window.innerWidth)
  observer = new IntersectionObserver(
    (entries) => {
      const entry = entries[entries.length - 1]
      if (!entry) return
      if (isOpen && entry.intersectionRatio < visibleThreshold) {
        finalizeClose()
      }
    },
    { root: dialog, threshold: [visibleThreshold, 1] }
  )
  observer.observe(sheet)
})

onBeforeUnmount(() => {
  if (closeGuardTimer) clearTimeout(closeGuardTimer)
  observer?.disconnect()
  scrollerRef.value?.removeEventListener('scroll', onScrollFallback)
})

defineExpose({ openDrawer, closeDrawer })
</script>

<style scoped>
.ef-mob-dialog {
  --drawer-width: min(304px, 84dvw, 100dvw - 28px);
  --drawer-backdrop: 0;
  inset: 0;
  width: auto;
  height: auto;
  max-width: none;
  max-height: none;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  overflow: visible;
}

.ef-mob-dialog::backdrop {
  background: #050608;
  opacity: calc(var(--drawer-backdrop) * 0.66);
}

.ef-mob-scroller {
  position: relative;
  display: grid;
  grid-template-columns: var(--drawer-width) 100%;
  overflow-x: scroll;
  overscroll-behavior: none;
  scrollbar-width: none;
  scroll-snap-type: x mandatory;
}
.ef-mob-scroller::-webkit-scrollbar {
  display: none;
}

@media (prefers-reduced-motion: no-preference) {
  .ef-mob-scroller {
    scroll-behavior: smooth;
  }
}

.ef-mob-scroller::after {
  content: "";
  scroll-snap-align: end;
  scroll-initial-target: nearest;
}

.ef-mob-sheet {
  display: flex;
  flex-direction: column;
  height: 100svh;
  background: var(--panel-solid);
  color: var(--text);
  border-right: 1px solid var(--border-strong);
  overflow-y: auto;
  scroll-snap-align: start;
  scrollbar-width: none;
  padding-top: var(--ef-safe-top, 0px);
  padding-left: var(--ef-safe-left, 0px);
}
.ef-mob-sheet::-webkit-scrollbar {
  display: none;
}

.sheet-prism {
  height: 3px;
  background: var(--ef-prism);
  flex-shrink: 0;
}

.sheet-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 14px 14px 14px 16px;
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}
.sheet-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
}
.sheet-mark {
  width: 34px;
  height: 34px;
  background: var(--ef-yellow);
  color: #141414;
  font-size: 13px;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 0 100%);
}
.sheet-logo {
  width: 34px;
  height: 34px;
  object-fit: cover;
  flex-shrink: 0;
}
.sheet-brand-meta {
  min-width: 0;
}
.sheet-brand-name {
  font-size: 15px;
  font-weight: 800;
  color: var(--ink);
  line-height: 1.2;
}
.sheet-user {
  font-size: 10.5px;
  color: var(--muted);
  margin-top: 2px;
}
.sheet-close {
  width: 40px;
  height: 40px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.sheet-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.sheet-sec {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.sheet-sec-lbl {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--muted);
  padding: 2px 10px 4px;
}
.sheet-item {
  width: 100%;
  min-height: 44px;
  padding: 0 12px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--text);
  font-size: 14px;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 10px;
  text-align: left;
  cursor: pointer;
}
.sheet-item.active {
  background: var(--bg-subtle);
  border-color: var(--border);
  border-left: 3px solid var(--ef-yellow);
  color: var(--ink);
  font-weight: 700;
}
.sheet-item-dot {
  width: 6px;
  height: 6px;
  background: var(--muted);
  flex-shrink: 0;
}
.sheet-item.active .sheet-item-dot {
  background: var(--ef-yellow);
}

.sheet-foot {
  padding: 12px 14px max(14px, var(--ef-safe-bottom, 0px));
  border-top: 1px solid var(--border);
  background: var(--bg-subtle);
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex-shrink: 0;
}
.sheet-util-grid {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 8px;
}
.sheet-util-btn {
  min-height: 40px;
  padding: 0 12px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--text);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
}
.sheet-logout {
  width: 100%;
  min-height: 42px;
  border: 1px solid var(--border-strong);
  background-color: #141414;
  color: #ffffff;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
</style>
