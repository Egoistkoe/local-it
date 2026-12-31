<template>
  <main class="login-page">
    <!-- Custom Generated Endfield Industrial Architecture Backdrop -->
    <div class="login-bg-art" aria-hidden="true" />
    <div class="login-bg-vignette" aria-hidden="true" />
    <div class="login-crosshair-h" aria-hidden="true" />
    <div class="login-crosshair-v" aria-hidden="true" />

    <header class="login-top">
      <div class="login-status mono">
        <span class="status-dot" aria-hidden="true" />
        <span>ENDFIELD // ASSET ACCESS TERMINAL</span>
        <span class="ef-prism-bar" aria-hidden="true" />
      </div>
      <div class="login-controls">
        <button type="button" class="ctrl-btn mono" @click="replaySplash">BOOT</button>
        <button
          type="button"
          class="ctrl-btn mono"
          @click="onToggleTheme($event)"
        >
          {{ store.theme === 'dark' ? 'LIGHT // 工程白' : 'DARK // 终端黑' }}
        </button>
      </div>
    </header>

    <div class="login-stage">
      <section class="login-card surface-card ef-chamfer" aria-label="系统登录">
        <div class="card-yellow-cap" aria-hidden="true" />
        <div class="login-brand-row">
          <img v-if="store.brand.logo_url" :src="store.brand.logo_url" alt="Logo" class="login-logo-img" />
          <div v-else class="login-mark mono" aria-hidden="true">IT</div>
          <div>
            <div class="login-eyebrow mono">PROTOCOL // AUTH-01</div>
            <h1 class="brand-title">{{ store.brand.site_name || 'local-it' }}</h1>
          </div>
        </div>
        <p class="brand-sub">{{ store.brand.site_subtitle || '企业级现场 IT 资产与业务台账工作台' }}</p>

        <n-alert v-if="errMsg" type="error" :bordered="false" style="margin-bottom: 16px">
          {{ errMsg }}
        </n-alert>

        <n-form @submit.prevent="handleLogin">
          <n-form-item label="ACCOUNT · 管理员 / AD 域账号">
            <n-input v-model:value="username" placeholder="请输入账号" autofocus />
          </n-form-item>
          <n-form-item label="PASSWORD · 登录密码">
            <n-input
              v-model:value="password"
              type="password"
              show-password-on="click"
              placeholder="请输入密码"
              @keyup.enter="handleLogin"
            />
          </n-form-item>
          <n-button type="primary" block size="large" :loading="loading" attr-type="submit" style="margin-top: 6px">
            进入工作台 →
          </n-button>
        </n-form>

        <!-- App-Ready Collapsible Intranet Server Endpoint Config (For Future Capacitor APK/IPA) -->
        <div class="server-cfg-box">
          <button type="button" class="server-cfg-toggle mono" @click="showServerCfg = !showServerCfg">
            <span>{{ apiBaseDraft ? `SERVER // ${apiBaseDraft}` : 'APP // 服务器地址配置（默认当前站点）' }}</span>
            <span>{{ showServerCfg ? '▴' : '▾' }}</span>
          </button>
          <div v-if="showServerCfg" class="server-cfg-body">
            <n-input
              v-model:value="apiBaseDraft"
              size="small"
              clearable
              placeholder="例如：http://192.168.2.110:8095（留空使用当前网页域）"
            />
            <button type="button" class="server-cfg-save" @click="saveServerBase">保存地址</button>
          </div>
        </div>

        <div class="login-foot mono">
          <span>[ · SECURE SESSION · ]</span>
          <span>ZERO-CDN INTRANET</span>
        </div>
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { NAlert, NButton, NForm, NFormItem, NInput } from 'naive-ui'
import { useAppStore } from '@/stores/app'
import { getApiBase, isNativeApp, setApiBase } from '@/utils/appRuntime'

const store = useAppStore()
const router = useRouter()
const username = ref('')
const password = ref('')
const loading = ref(false)
const errMsg = ref('')
const apiBaseDraft = ref(getApiBase())
const showServerCfg = ref(isNativeApp() || Boolean(apiBaseDraft.value))

async function saveServerBase() {
  apiBaseDraft.value = setApiBase(apiBaseDraft.value)
  errMsg.value = ''
  await store.loadBrand()
}

function replaySplash() {
  window.dispatchEvent(new CustomEvent('local-it:replay-splash'))
}

function onToggleTheme(e: MouseEvent) {
  store.toggleTheme()
  ;(e.currentTarget as HTMLElement | null)?.blur?.()
}

async function handleLogin() {
  if (!username.value.trim() || !password.value) {
    errMsg.value = '请输入账号和密码'
    return
  }
  loading.value = true
  errMsg.value = ''
  try {
    await store.login(username.value.trim(), password.value)
    router.replace('/dashboard')
  } catch (e: any) {
    errMsg.value = e?.message || '登录失败，请检查账号或密码'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  width: 100%;
  height: 100dvh;
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  padding: 24px clamp(24px, 7vw, 110px);
}

.login-bg-art {
  position: fixed;
  inset: 0;
  z-index: 0;
  background: url('/static/v2/art/endfield-login-bg.jpg') center / cover no-repeat;
}
.login-bg-vignette {
  position: fixed;
  inset: 0;
  z-index: 1;
  background: linear-gradient(90deg, rgba(14, 16, 19, 0.88) 0%, rgba(14, 16, 19, 0.52) 52%, rgba(14, 16, 19, 0.25) 100%);
}
html[data-theme="light"] .login-bg-vignette {
  background: linear-gradient(90deg, rgba(236, 238, 239, 0.92) 0%, rgba(236, 238, 239, 0.62) 55%, rgba(236, 238, 239, 0.28) 100%);
}

.login-crosshair-h {
  position: fixed;
  left: 0;
  right: 0;
  top: 26%;
  height: 1px;
  z-index: 2;
  background: rgba(255, 255, 255, 0.14);
  pointer-events: none;
}
.login-crosshair-v {
  position: fixed;
  top: 66px;
  bottom: 0;
  left: clamp(24px, 7vw, 110px);
  width: 1px;
  z-index: 2;
  background: linear-gradient(180deg, rgba(255, 250, 0, 0.55), rgba(255, 255, 255, 0.12) 65%, transparent);
  pointer-events: none;
}

.login-top {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: var(--z-nav);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: max(16px, var(--ef-safe-top, 0px)) max(24px, var(--ef-safe-right, 0px)) 16px max(24px, var(--ef-safe-left, 0px));
}
.login-status {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  font-size: 11px;
  letter-spacing: 0.1em;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.login-controls {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}
.ctrl-btn {
  height: 30px;
  padding: 0 12px;
  border: 1px solid var(--border-strong);
  background: var(--panel);
  color: var(--ink);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  white-space: nowrap;
  cursor: pointer;
}
.ctrl-btn:hover {
  background: var(--ef-yellow);
  color: #141414;
  border-color: var(--ef-yellow);
}

.login-stage {
  position: relative;
  z-index: 4;
  width: 100%;
  max-width: 420px;
}

.login-card {
  width: 100%;
  padding: 32px 28px 22px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
}
.card-yellow-cap {
  position: absolute;
  top: 0;
  left: 0;
  width: 84px;
  height: 3px;
  background: var(--ef-yellow);
}

.login-brand-row {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 10px;
}
.login-mark {
  width: 42px;
  height: 42px;
  background: var(--ef-yellow);
  color: #141414;
  font-size: 16px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.login-logo-img {
  width: 42px;
  height: 42px;
  object-fit: cover;
}
.login-eyebrow {
  font-size: 10.5px;
  letter-spacing: 0.14em;
  color: var(--muted);
}
.brand-title {
  margin: 2px 0 0;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: -0.02em;
  line-height: 1.15;
}
.brand-sub {
  margin: 0 0 22px;
  font-size: 12.5px;
  color: var(--text-2);
}

.server-cfg-box {
  margin-top: 14px;
  border-top: 1px dashed var(--border);
  padding-top: 10px;
}
.server-cfg-toggle {
  width: 100%;
  padding: 4px 0;
  border: none;
  background: transparent;
  color: var(--muted);
  font-size: 10.5px;
  letter-spacing: 0.06em;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
}
.server-cfg-toggle:hover {
  color: var(--ink);
}
.server-cfg-body {
  margin-top: 8px;
  display: flex;
  gap: 6px;
}
.server-cfg-body > :first-child {
  flex: 1;
  min-width: 0;
}
.server-cfg-save {
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--border-strong);
  background: var(--bg-subtle);
  color: var(--ink);
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
}

.login-foot {
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
  display: flex;
  justify-content: space-between;
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: var(--text-2);
}
.login-card :deep(.n-input__eye) {
  color: var(--text-2);
}
@media (max-width: 600px) {
  .login-page {
    padding: 72px 16px max(24px, var(--ef-safe-bottom, 0px));
    justify-content: center;
  }
  .login-top {
    padding: max(12px, var(--ef-safe-top, 0px)) 14px 12px;
  }
  .login-status .ef-prism-bar {
    display: none;
  }
  .login-card {
    padding: 24px 18px 18px;
  }
}
</style>
