<template>
  <n-config-provider :theme="naiveTheme" :theme-overrides="themeOverrides">
    <n-dialog-provider>
      <n-message-provider>
        <!-- Arknights: Endfield Opening Boot & Yellow Shutter Wipe -->
        <EndfieldSplash />

        <div class="ambient-backdrop" aria-hidden="true" />

        <div v-if="route.meta.public" class="public-root">
          <router-view />
        </div>

        <div v-else class="ef-app-frame" :class="{ 'rail-pinned': railPinned }">
          <!-- Arknights: Endfield Hover-Expand Left Navigation Rail -->
          <aside
            class="ef-rail"
            :class="{ expanded: railExpanded }"
            aria-label="主导航栏"
            @mouseenter="railHover = true"
            @mouseleave="railHover = false"
          >
            <!-- Top Brand Emblem -->
            <div class="rail-brand" @click="router.push('/dashboard')">
              <img
                v-if="store.brand.logo_url"
                :src="store.brand.logo_url"
                alt="Logo"
                class="brand-logo-img"
              />
              <div v-else class="brand-mark mono" aria-hidden="true">IT</div>
              <div class="brand-text" :class="{ show: railExpanded }">
                <div class="brand-name truncate">{{ store.brand.site_name || 'local-it' }}</div>
                <div class="brand-sub mono">ENDFIELD // OS</div>
              </div>
            </div>

            <!-- Main Navigation Items (Endfield Icon + Hover Label + Left Active Bar) -->
            <nav class="rail-nav">
              <div v-for="item in navItems" :key="item.key" class="nav-group">
                <button
                  type="button"
                  class="nav-row"
                  :class="{ active: isNavActive(item) }"
                  :title="railExpanded ? undefined : item.label"
                  @click="onNavClick(item)"
                >
                  <span class="nav-icon" aria-hidden="true" v-html="item.svg" />
                  <span class="nav-label truncate" :class="{ show: railExpanded }">{{ item.label }}</span>
                  <span
                    v-if="item.children && railExpanded"
                    class="nav-caret mono"
                    :class="{ open: openGroups[item.key] }"
                  >▸</span>
                </button>

                <!-- Submenu children (visible when rail is expanded & group open) -->
                <div v-if="item.children && railExpanded && openGroups[item.key]" class="nav-sublist">
                  <button
                    v-for="sub in item.children"
                    :key="sub.key"
                    type="button"
                    class="nav-subrow"
                    :class="{ active: route.path === sub.key }"
                    @click="router.push(sub.key)"
                  >
                    <span class="sub-dot" aria-hidden="true" />
                    <span class="truncate">{{ sub.label }}</span>
                  </button>
                </div>
              </div>
            </nav>

            <!-- Bottom Endfield Utility Stack (Mirrors Screenshot Bottom Utility Box) -->
            <div class="rail-bottom">
              <div class="rail-util-box">
                <button
                  type="button"
                  class="util-row"
                  :class="{ active: route.path === '/system/settings' }"
                  :title="railExpanded ? undefined : '系统设置'"
                  @click="router.push('/system/settings')"
                >
                  <span class="util-icon" aria-hidden="true">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square">
                      <circle cx="12" cy="12" r="3" />
                      <path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1-2 3.5-.1-.1a1.6 1.6 0 0 0-1.9-.3 1.6 1.6 0 0 0-1 1.5V22h-4v-.2a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.9.3l-.1.1-2-3.5.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H2v-4h.2a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1 2-3.5.1.1a1.6 1.6 0 0 0 1.9.3 1.6 1.6 0 0 0 1-1.5V2h4v.2a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.9-.3l.1-.1 2 3.5-.1.1a1.6 1.6 0 0 0-.3 1.8 1.6 1.6 0 0 0 1.5 1H22v4h-.2a1.6 1.6 0 0 0-1.5 1z" />
                    </svg>
                  </span>
                  <span class="util-label truncate" :class="{ show: railExpanded }">系统设置</span>
                </button>

                <template v-if="store.isAdmin">
                  <div class="util-divider" />

                  <button
                    type="button"
                    class="util-row"
                    :class="{ active: route.path === '/modules' }"
                    :title="railExpanded ? undefined : '模块化配置'"
                    @click="router.push('/modules')"
                  >
                    <span class="util-icon" aria-hidden="true">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square">
                        <rect x="3" y="3" width="7" height="7" />
                        <rect x="14" y="3" width="7" height="7" />
                        <rect x="3" y="14" width="7" height="7" />
                        <path d="M14 17.5h7M17.5 14v7" />
                      </svg>
                    </span>
                    <span class="util-label truncate" :class="{ show: railExpanded }">模块化配置</span>
                  </button>
                </template>

                <div class="util-divider" />

                <button
                  type="button"
                  class="util-row"
                  :title="railExpanded ? undefined : '切换主题'"
                  @click="onToggleTheme($event)"
                >
                  <span class="util-icon" aria-hidden="true">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <circle cx="12" cy="12" r="4" />
                      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2" />
                    </svg>
                  </span>
                  <span class="util-label truncate" :class="{ show: railExpanded }">
                    主题：{{ store.theme === 'dark' ? '终端黑' : '工程白' }}
                  </span>
                </button>
              </div>

              <!-- High-Contrast Diagonal-Stripe Action Block (Clear Logout Door Icon) -->
              <button
                type="button"
                class="rail-cta ef-stripes"
                :title="railExpanded ? undefined : '退出登录'"
                @click="doLogout"
              >
                <span class="cta-glyph" aria-hidden="true">
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="square" stroke-linejoin="miter">
                    <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                    <polyline points="16 17 21 12 16 7" />
                    <line x1="21" y1="12" x2="9" y2="12" />
                  </svg>
                </span>
                <span v-if="railExpanded" class="cta-sep" aria-hidden="true" />
                <span class="cta-text truncate" :class="{ show: railExpanded }">退出登录</span>
              </button>

              <!-- Pin / Auto-hide Toggle at Bottom Right -->
              <div class="rail-pin-row">
                <span v-if="railExpanded" class="ef-prism-bar" aria-hidden="true" />
                <button
                  type="button"
                  class="pin-btn"
                  :class="{ active: railPinned }"
                  :title="railPinned ? '取消固定（改为鼠标移入展开）' : '固定展开侧边栏'"
                  :aria-label="railPinned ? '取消固定侧边栏' : '固定展开侧边栏'"
                  @click="railPinned = !railPinned"
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
                    <path d="M4 6h16M4 12h16M4 18h10" />
                  </svg>
                </button>
              </div>
            </div>
          </aside>

          <!-- Main Content Area (Always Full Remaining Width, Zero Jitter on Rail Hover) -->
          <div class="ef-main-wrap">
            <header class="app-topbar">
              <div class="topbar-left">
                <button
                  type="button"
                  class="mobile-menu-btn"
                  aria-label="打开导航菜单"
                  aria-controls="ef-mobile-drawer"
                  :aria-expanded="mobileDrawerOpen ? 'true' : 'false'"
                  @click="openMobileDrawer"
                >
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
                    <path d="M3 6h18M3 12h18M3 18h14" />
                  </svg>
                </button>
                <span class="topbar-rec mono">[ · REC · ]</span>
                <span class="topbar-crumb mono">{{ currentSection }}</span>
                <span class="topbar-sep" aria-hidden="true">//</span>
                <h1 class="topbar-title" :title="pageTitle">{{ pageTitle }}</h1>
              </div>

              <div class="topbar-actions">
                <button
                  type="button"
                  class="ef-top-btn ef-boot-btn"
                  title="重播终末地开屏动画"
                  aria-label="重播终末地开屏动画"
                  @click="replaySplash"
                >
                  <span class="mono">BOOT</span>
                </button>

                <button
                  type="button"
                  class="ai-cue-pill"
                  title="点击或长按空白处呼出 AI 助手 (Alt+A)"
                  @click="summonAi"
                >
                  <span class="ai-cue-dot" aria-hidden="true" />
                  <span class="ai-label-long">长按空白处呼出 AI</span>
                  <span class="ai-label-mid" aria-hidden="true">AI 助手</span>
                  <span class="ai-label-short mono" aria-hidden="true">AI</span>
                </button>

                <button
                  type="button"
                  class="ef-theme-btn mono"
                  :aria-label="store.theme === 'dark' ? '切换到工程白昼' : '切换到终端炭黑'"
                  @click="onToggleTheme($event)"
                >
                  <span class="theme-label-long">{{ store.theme === 'dark' ? 'LIGHT // 工程白' : 'DARK // 终端黑' }}</span>
                  <span class="theme-label-short" aria-hidden="true">{{ store.theme === 'dark' ? 'LIGHT' : 'DARK' }}</span>
                </button>
              </div>
            </header>

            <main class="app-content">
              <div class="ef-stage-shell">
                <!-- Top Reserved Blank Canvas Margin (Long-press to summon AI / Extensible Deco Slot) -->
                <div class="ef-margin-slot top" data-slot="stage-top">
                  <span class="stage-cross mono" aria-hidden="true">+</span>
                  <span class="stage-margin-note mono" aria-hidden="true">
                    CANVAS // TOP SLOT · HOLD BLANK STRIP FOR AI
                  </span>
                  <span class="stage-cross mono" aria-hidden="true">+</span>
                </div>

                <!-- Full-Width Framed Workspace Stage -->
                <div class="ef-stage-frame">
                  <span class="ef-corner tl" aria-hidden="true" />
                  <span class="ef-corner tr" aria-hidden="true" />
                  <span class="ef-corner bl" aria-hidden="true" />
                  <span class="ef-corner br" aria-hidden="true" />
                  <router-view v-slot="{ Component }">
                    <transition name="page-fade" mode="out-in">
                      <component :is="Component" />
                    </transition>
                  </router-view>
                </div>

                <!-- Bottom Reserved Blank Canvas Margin (Long-press to summon AI / Extensible Footer Slot) -->
                <div class="ef-margin-slot bottom" data-slot="stage-bottom">
                  <span class="stage-cross mono" aria-hidden="true">+</span>
                  <span class="stage-margin-note mono" aria-hidden="true">
                    <span class="stage-prism-mini" />
                    <span>长按上下留白呼出 AI 助手 // ALT+A · EXTENSIBLE SLOT</span>
                  </span>
                  <span class="stage-cross mono" aria-hidden="true">+</span>
                </div>
              </div>
            </main>
          </div>

          <!-- Mobile App-Style Fixed Bottom Navigation Bar (<= 768px Only) -->
          <nav class="ef-bottom-nav" aria-label="移动端快捷导航">
            <button
              type="button"
              class="bnav-item"
              :class="{ active: route.path === '/dashboard' }"
              @click="router.push('/dashboard')"
            >
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
                <path d="M4 4l6 6M20 4l-6 6M4 20l6-6M20 20l-6-6" />
                <rect x="9" y="9" width="6" height="6" />
              </svg>
              <span>总览</span>
            </button>

            <button
              type="button"
              class="bnav-item"
              :class="{ active: route.path === '/assets' }"
              @click="router.push('/assets')"
            >
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
                <rect x="3" y="4" width="18" height="13" />
                <path d="M8 21h8M12 17v4" />
              </svg>
              <span>资产</span>
            </button>

            <button
              type="button"
              class="bnav-scan-btn"
              aria-label="现场扫码查资产"
              @click="triggerQuickScan"
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="square" aria-hidden="true">
                <path d="M4 7V5a1 1 0 0 1 1-1h2M17 4h2a1 1 0 0 1 1 1v2M20 17v2a1 1 0 0 1-1 1h-2M7 20H5a1 1 0 0 1-1-1v-2" />
                <path d="M7 12h10" />
              </svg>
              <span class="mono">扫码</span>
            </button>

            <button
              type="button"
              class="bnav-item"
              :class="{ active: route.path === '/gmp' || route.path.startsWith('/ledger/') }"
              @click="router.push(firstBusinessRoute)"
            >
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
                <rect x="3" y="3" width="18" height="18" />
                <path d="M3 9h18M9 9v12" />
              </svg>
              <span>台账</span>
            </button>

            <button
              type="button"
              class="bnav-item"
              :class="{ active: mobileDrawerOpen || route.path.startsWith('/system') || route.path === '/modules' }"
              aria-controls="ef-mobile-drawer"
              :aria-expanded="mobileDrawerOpen ? 'true' : 'false'"
              @click="openMobileDrawer"
            >
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
                <rect x="3" y="3" width="7" height="7" />
                <rect x="14" y="3" width="7" height="7" />
                <rect x="3" y="14" width="7" height="7" />
                <rect x="14" y="14" width="7" height="7" />
              </svg>
              <span>更多</span>
            </button>
          </nav>

          <!-- Swipeable Native <dialog> Mobile Navigation Drawer -->
          <MobileNavDrawer
            ref="mobileDrawerRef"
            @state-change="mobileDrawerOpen = $event"
            @logout="doLogout"
          />

          <!-- Global App-Ready Barcode Scanner + Quick Lookup Bridge -->
          <ScanModal />
          <MobileQuickScan />

          <!-- Stealth Draggable WebGL AI Assistant -->
          <AiOrbAssistant />
        </div>

        <!-- Ctrl+K Command Palette (Endfield Opaque Tactical Surface) -->
        <n-modal
          v-model:show="showCmd"
          preset="card"
          class="ef-cmd-modal"
          :bordered="true"
          :style="{
            maxWidth: '500px',
            width: '92vw',
            backgroundColor: store.theme === 'dark' ? '#141518' : '#ffffff',
            borderColor: store.theme === 'dark' ? 'rgba(255,255,255,0.28)' : 'rgba(20,20,20,0.3)',
          }"
          :closable="false"
        >
          <div class="cmd-hd">
            <span class="cmd-hd-tag mono"><span class="cmd-sq" />COMMAND // QUICK JUMP</span>
            <span class="kbd-hint">ESC</span>
          </div>
          <n-input
            ref="cmdInputRef"
            v-model:value="cmdQuery"
            placeholder="输入模块名称快速跳转，如：资产、GMP、模块化、设置..."
            clearable
            autofocus
            @keyup.enter="runFirstCmd"
          />
          <div class="cmd-list">
            <button
              v-for="item in filteredCmds"
              :key="item.key"
              type="button"
              class="cmd-item"
              @click="goCmd(item.key)"
            >
              <span>{{ item.label }}</span>
              <span class="cmd-group mono">{{ item.group }}</span>
            </button>
            <div v-if="!filteredCmds.length" class="cmd-empty">未找到匹配页面</div>
          </div>
        </n-modal>
      </n-message-provider>
    </n-dialog-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  darkTheme, NConfigProvider, NDialogProvider, NInput, NMessageProvider, NModal,
} from 'naive-ui'
import AiOrbAssistant from '@/components/AiOrbAssistant.vue'
import EndfieldSplash from '@/components/EndfieldSplash.vue'
import MobileNavDrawer from '@/components/MobileNavDrawer.vue'
import MobileQuickScan from '@/components/MobileQuickScan.vue'
import ScanModal from '@/components/ScanModal.vue'
import { useAppStore } from '@/stores/app'

interface NavItem {
  key: string
  label: string
  to?: string
  svg: string
  children?: Array<{ key: string; label: string }>
}

const store = useAppStore()
const route = useRoute()
const router = useRouter()

const railHover = ref(false)
const railPinned = ref(false)
const railExpanded = computed(() => railPinned.value || railHover.value)
const openGroups = reactive<Record<string, boolean>>({
  'grp-assets': true,
  'grp-ledgers': true,
  'grp-system': false,
})

const showCmd = ref(false)
const cmdQuery = ref('')
const cmdInputRef = ref<any>(null)
const mobileDrawerRef = ref<InstanceType<typeof MobileNavDrawer> | null>(null)
const mobileDrawerOpen = ref(false)

function openMobileDrawer() {
  mobileDrawerRef.value?.openDrawer?.()
}
function triggerQuickScan() {
  window.dispatchEvent(new CustomEvent('local-it:quick-scan'))
}

const naiveTheme = computed(() => (store.theme === 'dark' ? darkTheme : null))
const themeOverrides = computed(() => {
  const dark = store.theme === 'dark'
  return {
    common: {
      primaryColor: dark ? '#fffa00' : '#141414',
      primaryColorHover: dark ? '#fff34d' : '#2c2f36',
      primaryColorPressed: dark ? '#e5e000' : '#000000',
      borderRadius: '2px',
      bodyColor: dark ? '#141518' : '#ffffff',
      cardColor: dark ? '#141518' : '#ffffff',
      modalColor: dark ? '#141518' : '#ffffff',
      popoverColor: dark ? '#191b20' : '#ffffff',
      tableColor: dark ? '#141518' : '#ffffff',
      tableHeaderColor: dark ? '#181a20' : '#f3f4f6',
      borderColor: dark ? 'rgba(255,255,255,0.14)' : 'rgba(20,20,20,0.18)',
      placeholderColor: dark ? '#7e8694' : '#737b8a',
      fontFamily: '"Inter","Geist","HarmonyOS Sans SC","PingFang SC","Microsoft YaHei",sans-serif',
      fontSize: '13.5px',
    },
    Button: {
      textColorPrimary: dark ? '#141414' : '#fffa00',
      textColorHoverPrimary: dark ? '#141414' : '#fffa00',
      textColorPressedPrimary: dark ? '#141414' : '#fffa00',
      textColorFocusPrimary: dark ? '#141414' : '#fffa00',
      textColorDisabledPrimary: dark ? '#141414' : '#ffffff',
      colorDisabledPrimary: dark ? '#8c8a28' : '#525866',
      fontWeightStrong: '700',
    },
    Checkbox: {
      border: dark ? '1px solid rgba(255,255,255,0.34)' : '1px solid rgba(20,20,20,0.36)',
    },
    Card: {
      borderRadius: '2px',
      color: dark ? '#141518' : '#ffffff',
      colorModal: dark ? '#141518' : '#ffffff',
    },
  }
})

const assetModName = computed(() => (store.modules || []).find((m) => m.module_key === 'asset')?.name || '资产台账')
const gmpModName = computed(() => (store.modules || []).find((m) => m.module_key === 'gmp')?.name || 'GMP 台账')
const businessLedgerMods = computed(() =>
  (store.modules || []).filter((m) => m.module_key !== 'asset' && m.visible)
)
const firstBusinessRoute = computed(() => {
  const first = businessLedgerMods.value[0]
  if (!first) return store.isAdmin ? '/modules' : '/assets'
  return first.module_key === 'gmp' ? '/gmp' : `/ledger/${first.module_key}`
})

const navItems = computed<NavItem[]>(() => {
  const ledgerChildren = businessLedgerMods.value.map((m) => ({
    label: m.name,
    key: m.module_key === 'gmp' ? '/gmp' : `/ledger/${m.module_key}`,
  }))

  const items: NavItem[] = [
    {
      key: '/dashboard',
      label: '总览仪表盘',
      to: '/dashboard',
      svg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"><path d="M4 4l6 6M20 4l-6 6M4 20l6-6M20 20l-6-6"/><rect x="9" y="9" width="6" height="6"/></svg>',
    },
    {
      key: '/assets',
      label: assetModName.value,
      to: '/assets',
      svg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="square"><rect x="3" y="4" width="18" height="13"/><path d="M8 21h8M12 17v4"/></svg>',
    },
  ]

  if (ledgerChildren.length) {
    items.push({
      key: 'grp-ledgers',
      label: '业务台账',
      to: firstBusinessRoute.value,
      svg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="square"><rect x="3" y="3" width="18" height="18"/><path d="M3 9h18M9 9v12"/></svg>',
      children: ledgerChildren,
    })
  } else if (store.isAdmin) {
    items.push({
      key: '/modules',
      label: '业务台账（去新建）',
      to: '/modules',
      svg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="square"><rect x="3" y="3" width="18" height="18"/><path d="M3 9h18M9 9v12"/></svg>',
    })
  }

  items.push(
    {
      key: '/system/employees',
      label: '员工档案',
      to: '/system/employees',
      svg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="square"><circle cx="12" cy="8" r="4"/><path d="M4 20c0-4 3.6-6 8-6s8 2 8 6"/></svg>',
    },
    {
      key: '/system/logs',
      label: '变更审计',
      to: '/system/logs',
      svg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="square"><path d="M14 3H5v18h14V8l-5-5z"/><path d="M14 3v5h5M8 13h8M8 17h5"/></svg>',
    },
    {
      key: '/system/reports',
      label: '导入与报表',
      to: '/system/reports',
      svg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="square"><path d="M4 20h16M7 16v-5M12 16V7M17 16v-8"/></svg>',
    },
  )

  return items
})

function isNavActive(item: NavItem) {
  if (item.to && route.path === item.to) return true
  if (item.children) return item.children.some((c) => route.path === c.key)
  return false
}

function onNavClick(item: NavItem) {
  if (item.children) {
    if (railExpanded.value) {
      openGroups[item.key] = !openGroups[item.key]
    } else if (item.to) {
      router.push(item.to)
    }
  } else if (item.to) {
    router.push(item.to)
  }
}

const currentSection = computed(() => {
  const p = route.path
  if (p.startsWith('/dashboard')) return '01 OVERVIEW'
  if (p.startsWith('/assets') || p.startsWith('/ops')) return '02 ASSETS'
  if (p.startsWith('/gmp') || p.startsWith('/ledger')) return '03 LEDGERS'
  return '04 SYSTEM'
})

const pageTitle = computed(() => {
  if (route.path === '/assets') return assetModName.value
  if (route.path === '/gmp') return gmpModName.value
  if (route.path.startsWith('/ledger/')) {
    const key = String(route.params.key || '')
    const mod = (store.modules || []).find((m) => m.module_key === key)
    if (mod) return mod.name
  }
  if (route.path === '/system/employees') return '员工档案'
  if (route.path === '/system/logs') return '变更审计'
  if (route.path === '/system/reports') return '导入与报表'
  if (route.path === '/system/settings') return '账号与系统设置'
  return String(route.meta.title || '工作台')
})

const allCmds = computed(() => {
  const base = [
    { label: '总览仪表盘', key: '/dashboard', group: '01 OVERVIEW' },
    { label: assetModName.value, key: '/assets', group: '02 ASSETS' },
    { label: `${assetModName.value} · 维修记录`, key: '/assets?tab=maintenance', group: '02 ASSETS' },
    { label: `${assetModName.value} · 借用记录`, key: '/assets?tab=loans', group: '02 ASSETS' },
    { label: '模块化配置', key: '/modules', group: '04 SYSTEM' },
    { label: '员工档案', key: '/system/employees', group: '04 SYSTEM' },
    { label: '变更审计', key: '/system/logs', group: '04 SYSTEM' },
    { label: '导入与报表', key: '/system/reports', group: '04 SYSTEM' },
    { label: '账号与系统设置', key: '/system/settings', group: '04 SYSTEM' },
  ]
  const ledgers = businessLedgerMods.value.map((m) => ({
    label: m.name,
    key: m.module_key === 'gmp' ? '/gmp' : `/ledger/${m.module_key}`,
    group: '03 LEDGERS',
  }))
  return [...base, ...ledgers]
})

const filteredCmds = computed(() => {
  const q = cmdQuery.value.trim().toLowerCase()
  if (!q) return allCmds.value
  return allCmds.value.filter(
    (c) => c.label.toLowerCase().includes(q) || c.group.toLowerCase().includes(q)
  )
})

function summonAi() { window.dispatchEvent(new CustomEvent('local-it:summon-ai')) }
function replaySplash() { window.dispatchEvent(new CustomEvent('local-it:replay-splash')) }
function onToggleTheme(e: MouseEvent) {
  store.toggleTheme()
  ;(e.currentTarget as HTMLElement | null)?.blur?.()
}

function openCmd() {
  cmdQuery.value = ''
  showCmd.value = true
  nextTick(() => cmdInputRef.value?.focus?.())
}
function goCmd(key: string) { showCmd.value = false; router.push(key) }
function runFirstCmd() { if (filteredCmds.value.length) goCmd(filteredCmds.value[0].key) }

function onGlobalKey(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    if (route.meta.public) return
    e.preventDefault()
    openCmd()
  }
}

async function doLogout() {
  await store.logout()
  router.replace('/login')
}

onMounted(async () => {
  window.addEventListener('keydown', onGlobalKey)
  await store.loadBrand()
  const ok = await store.fetchMe()
  if (!ok && !route.meta.public) router.replace('/login')
})
onBeforeUnmount(() => window.removeEventListener('keydown', onGlobalKey))
</script>

<style scoped>
.public-root {
  position: relative;
  z-index: 1;
  width: 100%;
  height: 100dvh;
}

.ef-app-frame {
  position: relative;
  z-index: 1;
  width: 100%;
  height: 100dvh;
  display: flex;
  overflow: hidden;
}

/* ===== Arknights: Endfield Hover-Expand Left Rail ===== */
.ef-rail {
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  width: 64px;
  z-index: var(--z-nav);
  background: var(--panel-solid);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  transition: width 210ms var(--ease-out), box-shadow 210ms var(--ease-out);
}
.ef-rail.expanded {
  width: 248px;
  border-right-color: var(--border-strong);
  box-shadow: 18px 0 42px rgba(0, 0, 0, 0.34), 2px 0 0 rgba(255, 250, 0, 0.35);
}
.ef-app-frame.rail-pinned .ef-rail.expanded {
  box-shadow: none;
  border-right-color: var(--border);
}

.rail-brand {
  height: 64px;
  padding: 0 16px;
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  flex-shrink: 0;
}
.brand-mark {
  width: 32px;
  height: 32px;
  background: var(--ef-yellow);
  color: #141414;
  font-size: 13px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 0 100%);
}
.brand-logo-img {
  width: 32px;
  height: 32px;
  object-fit: cover;
  flex-shrink: 0;
}
.brand-text {
  opacity: 0;
  transform: translateX(-6px);
  pointer-events: none;
  white-space: nowrap;
  transition: opacity 150ms var(--ease-out), transform 180ms var(--ease-out);
}
.brand-text.show {
  opacity: 1;
  transform: translateX(0);
}
.brand-name { font-size: 15px; font-weight: 800; color: var(--ink); line-height: 1.2; }
.brand-sub { font-size: 10px; letter-spacing: 0.14em; color: var(--muted); }

.rail-nav {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 8px 0;
}

.nav-row {
  position: relative;
  width: 100%;
  height: 46px;
  padding: 0 21px;
  border: none;
  background: transparent;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 16px;
  cursor: pointer;
  text-align: left;
  transition: background-color 140ms var(--ease-out), color 140ms var(--ease-out);
}
.nav-row:hover {
  background: var(--bg-hover);
  color: var(--text);
}
.nav-row.active {
  background: var(--bg-subtle);
  color: var(--ink);
  font-weight: 700;
}
/* Signature Endfield Left Edge Active Bar */
.nav-row.active::before {
  content: "";
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: var(--accent);
}
.nav-icon {
  width: 22px;
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.nav-label {
  flex: 1;
  font-size: 13.5px;
  opacity: 0;
  transform: translateX(-6px);
  white-space: nowrap;
  transition: opacity 150ms var(--ease-out), transform 180ms var(--ease-out);
}
.nav-label.show {
  opacity: 1;
  transform: translateX(0);
}
.nav-caret {
  font-size: 11px;
  color: var(--muted);
  transition: transform 150ms var(--ease-out);
}
.nav-caret.open { transform: rotate(90deg); }

.nav-sublist {
  background: var(--bg-subtle);
  padding: 3px 0 5px;
}
.nav-subrow {
  width: 100%;
  height: 34px;
  padding: 0 18px 0 56px;
  border: none;
  background: transparent;
  color: var(--text-2);
  font-size: 12.5px;
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  text-align: left;
  white-space: nowrap;
}
.nav-subrow:hover { color: var(--ink); background: var(--bg-hover); }
.nav-subrow.active { color: var(--ink); font-weight: 700; }
.nav-subrow.active .sub-dot { background: var(--ef-yellow); }
.sub-dot {
  width: 5px;
  height: 5px;
  background: var(--muted);
  flex-shrink: 0;
}

/* Bottom Endfield Utility Box + Diagonal Stripe CTA */
.rail-bottom {
  padding: 10px 10px 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex-shrink: 0;
}
.rail-util-box {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  overflow: hidden;
}
.util-row {
  width: 100%;
  height: 36px;
  padding: 0 12px;
  border: none;
  background: transparent;
  color: var(--text-2);
  display: flex;
  align-items: center;
  gap: 14px;
  cursor: pointer;
  text-align: left;
}
.util-row:hover { background: var(--bg-hover); color: var(--ink); }
.util-row.active { color: var(--ink); font-weight: 700; box-shadow: inset 3px 0 0 var(--accent); }
.util-icon {
  width: 18px;
  height: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.util-label {
  font-size: 12.5px;
  opacity: 0;
  white-space: nowrap;
  transition: opacity 140ms var(--ease-out);
}
.util-label.show { opacity: 1; }
.util-divider {
  height: 1px;
  margin: 0 10px;
  background: var(--border);
}

.rail-cta {
  width: 100%;
  height: 40px;
  padding: 0 13px;
  border: 1px solid var(--border-strong);
  background-color: #141414;
  color: #ffffff;
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  overflow: hidden;
  transition: background-color 140ms var(--ease-out), color 140ms var(--ease-out);
}
.rail-cta:hover {
  background-color: var(--ef-yellow);
  color: #141414;
  border-color: var(--ef-yellow);
}
.cta-glyph {
  width: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.cta-sep {
  width: 1px;
  height: 18px;
  background: rgba(255, 255, 255, 0.28);
  flex-shrink: 0;
}
.rail-cta:hover .cta-sep { background: rgba(20, 20, 20, 0.35); }
.cta-text {
  flex: 1;
  font-size: 13px;
  font-weight: 700;
  text-align: center;
  opacity: 0;
  white-space: nowrap;
  transition: opacity 140ms var(--ease-out);
}
.cta-text.show { opacity: 1; }

.rail-pin-row {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding: 2px 4px 0;
}
.rail-pin-row .ef-prism-bar { margin-right: auto; }
.pin-btn {
  width: 30px;
  height: 26px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.pin-btn:hover { color: var(--ink); border-color: var(--border); }
.pin-btn.active { color: var(--ink); background: var(--accent-soft); border-color: var(--accent-border); }

/* ===== Main Workspace Area ===== */
.ef-main-wrap {
  margin-left: 64px;
  flex: 1;
  min-width: 0;
  height: 100dvh;
  display: flex;
  flex-direction: column;
  transition: margin-left 210ms var(--ease-out);
}
.ef-app-frame.rail-pinned .ef-main-wrap {
  margin-left: 248px;
}

.app-topbar {
  height: 52px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 24px;
  background: var(--panel-solid);
  border-bottom: 1px solid var(--border);
  z-index: var(--z-sticky);
  position: relative;
  user-select: none;
  container-type: inline-size;
  container-name: topbar;
}
.topbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1 1 auto;
  overflow: hidden;
}
.topbar-rec {
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: var(--muted);
  white-space: nowrap;
  flex-shrink: 0;
}
.topbar-crumb {
  font-size: 11px;
  letter-spacing: 0.1em;
  color: var(--text-2);
  padding: 2px 7px;
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  white-space: nowrap;
  flex-shrink: 0;
}
.topbar-sep {
  color: var(--muted);
  font-size: 11px;
  white-space: nowrap;
  flex-shrink: 0;
}
.topbar-title {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.topbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.ef-top-btn {
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--border);
  background: transparent;
  color: var(--text-2);
  font-size: 11px;
  letter-spacing: 0.08em;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  transition: border-color var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.ef-top-btn:hover { border-color: var(--border-strong); color: var(--ink); }

.ai-cue-pill {
  height: 30px;
  padding: 0 12px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 12px;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  transition: border-color var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.ai-cue-pill:hover { border-color: var(--ef-yellow-border); color: var(--ink); }
.ai-cue-dot {
  width: 7px;
  height: 7px;
  background: var(--ef-yellow);
  box-shadow: 0 0 0 1px rgba(20, 20, 20, 0.35);
  transform: rotate(45deg);
  flex-shrink: 0;
}
.ai-label-mid,
.ai-label-short,
.theme-label-short {
  display: none;
  user-select: none;
}

.ef-theme-btn {
  height: 30px;
  padding: 0 12px;
  border: 1px solid var(--border-strong);
  background: var(--bg-subtle);
  color: var(--ink);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out), border-color var(--dur-fast) var(--ease-out);
}
.ef-theme-btn:hover { background: var(--ef-yellow); color: #141414; border-color: var(--ef-yellow); }

/* Container-Query Progressive Topbar Adaptation (Zero Wrap/Clip at Any Pane Width) */
@container topbar (max-width: 860px) {
  .topbar-rec { display: none; }
  .ai-label-long {
    position: absolute;
    inline-size: 1px;
    block-size: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .ai-label-mid { display: inline; }
}
@container topbar (max-width: 680px) {
  .topbar-crumb,
  .topbar-sep { display: none; }
  .theme-label-long {
    position: absolute;
    inline-size: 1px;
    block-size: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .theme-label-short { display: inline; }
}
@container topbar (max-width: 500px) {
  .ef-boot-btn { display: none; }
  .ai-label-mid { display: none; }
  .ai-label-short { display: inline; font-size: 11px; font-weight: 700; letter-spacing: 0.06em; }
  .ai-cue-pill { padding: 0 9px; gap: 6px; }
  .ef-theme-btn { padding: 0 9px; }
  .topbar-title { font-size: 14px; }
}

.app-content {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 0;
}

/* Full-Width Workspace Stage with Compact Top & Bottom Summon / Extension Strips */
.ef-stage-shell {
  min-height: 100%;
  width: 100%;
  display: flex;
  flex-direction: column;
  padding-inline: 24px;
  box-sizing: border-box;
}

.ef-margin-slot {
  width: 100%;
  flex: 0 0 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  user-select: none;
  cursor: default;
}
.ef-margin-slot.bottom {
  flex: 0 0 32px;
  height: 32px;
  margin-top: auto;
}
.stage-cross {
  font-size: 11px;
  line-height: 1;
  color: var(--muted);
  opacity: 0.45;
  pointer-events: none;
}
.stage-margin-note {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 10px;
  letter-spacing: 0.14em;
  color: var(--muted);
  opacity: 0.56;
  pointer-events: none;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.stage-prism-mini {
  width: 22px;
  height: 2px;
  background: var(--ef-prism);
  flex-shrink: 0;
}

.ef-stage-frame {
  position: relative;
  width: 100%;
  flex: 0 0 auto;
  min-width: 0;
}
.ef-corner {
  position: absolute;
  width: 8px;
  height: 8px;
  pointer-events: none;
  opacity: 0.46;
  z-index: 2;
}
.ef-corner.tl {
  top: -6px;
  left: -6px;
  border-top: 1.5px solid var(--border-strong);
  border-left: 1.5px solid var(--border-strong);
}
.ef-corner.tr {
  top: -6px;
  right: -6px;
  border-top: 1.5px solid var(--border-strong);
  border-right: 1.5px solid var(--border-strong);
}
.ef-corner.bl {
  bottom: -6px;
  left: -6px;
  border-bottom: 1.5px solid var(--border-strong);
  border-left: 1.5px solid var(--border-strong);
}
.ef-corner.br {
  bottom: -6px;
  right: -6px;
  border-bottom: 1.5px solid var(--border-strong);
  border-right: 1.5px solid var(--border-strong);
}

.mobile-menu-btn {
  display: none;
  width: 40px;
  height: 40px;
  padding: 0;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--ink);
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.ef-bottom-nav {
  display: none;
}

@media (max-width: 768px) {
  .ef-rail {
    display: none;
  }
  .ef-main-wrap,
  .ef-app-frame.rail-pinned .ef-main-wrap {
    margin-left: 0;
  }
  .mobile-menu-btn {
    display: inline-flex;
  }
  .app-topbar {
    min-height: calc(52px + var(--ef-safe-top, 0px));
    height: auto;
    padding: calc(6px + var(--ef-safe-top, 0px)) max(12px, var(--ef-safe-right, 0px)) 6px max(12px, var(--ef-safe-left, 0px));
    gap: 8px;
  }
  .app-content {
    padding-bottom: calc(var(--ef-mobile-bottom-h, 58px) + var(--ef-safe-bottom, 0px) + 12px);
    scroll-padding-bottom: calc(var(--ef-mobile-bottom-h, 58px) + var(--ef-safe-bottom, 0px) + 20px);
  }
  .ef-stage-shell {
    padding: 10px max(12px, var(--ef-safe-right, 0px)) 14px max(12px, var(--ef-safe-left, 0px));
  }
  .ef-margin-slot,
  .ef-corner {
    display: none;
  }

  .ef-bottom-nav {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: var(--z-nav);
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    align-items: center;
    min-height: calc(var(--ef-mobile-bottom-h, 58px) + var(--ef-safe-bottom, 0px));
    padding: 4px max(6px, var(--ef-safe-right, 0px)) max(6px, var(--ef-safe-bottom, 0px)) max(6px, var(--ef-safe-left, 0px));
    background: var(--panel-solid);
    border-top: 1px solid var(--border-strong);
    box-shadow: 0 -8px 24px rgba(0, 0, 0, 0.24);
  }
  .bnav-item {
    position: relative;
    min-height: 48px;
    padding: 4px 2px;
    border: none;
    background: transparent;
    color: var(--muted);
    font-size: 10.5px;
    font-weight: 600;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 3px;
    cursor: pointer;
  }
  .bnav-item.active {
    color: var(--ink);
    font-weight: 700;
  }
  .bnav-item.active::before {
    content: "";
    position: absolute;
    top: -4px;
    left: 22%;
    right: 22%;
    height: 2.5px;
    background: var(--ef-yellow);
  }
  .bnav-scan-btn {
    min-height: 44px;
    margin: 0 4px;
    padding: 4px 6px;
    border: 1px solid var(--ef-yellow);
    background: var(--ef-yellow);
    color: #141414;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.06em;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 2px;
    cursor: pointer;
    clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 0 100%);
  }
}

.cmd-hd {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.cmd-hd-tag {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--text-2);
}
.cmd-sq {
  width: 6px;
  height: 6px;
  background: var(--ef-yellow);
  border: 1px solid rgba(20, 20, 20, 0.35);
}
.cmd-list { margin-top: 10px; display: flex; flex-direction: column; gap: 2px; max-height: 290px; overflow-y: auto; }
.cmd-item {
  width: 100%; display: flex; align-items: center; justify-content: space-between;
  padding: 9px 12px; border: 1px solid transparent; background: transparent; color: var(--text);
  font-size: 13px; text-align: left; cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out), border-color var(--dur-fast) var(--ease-out);
}
.cmd-item:hover {
  background: var(--bg-hover);
  border-color: var(--accent-border);
  border-left: 3px solid var(--ef-yellow);
  color: var(--ink);
}
.cmd-group { font-size: 10.5px; color: var(--muted); }
.cmd-empty { padding: 18px 0; text-align: center; font-size: 12.5px; color: var(--muted); }
</style>
