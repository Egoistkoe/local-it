<template>
  <!-- Crisp 2px Endfield Hairline Perimeter Signal (Zero Blur, Compositor Opacity Only) -->
  <div
    class="ai-perimeter-scan"
    :class="{ active: auraActive }"
    aria-hidden="true"
  />

  <!-- Crisp High-DPI Endfield Tactical Lock-On Reticle (Unmounts Cleanly, Never Sticks) -->
  <div
    v-if="reticle.phase !== 'idle'"
    class="ai-reticle"
    :class="reticle.phase"
    :style="{ transform: `translate3d(${reticle.x}px, ${reticle.y}px, 0)` }"
    aria-hidden="true"
  >
    <svg class="reticle-svg" width="96" height="96" viewBox="0 0 96 96" fill="none">
      <!-- Outer static crosshair ticks -->
      <path
        d="M48 4v8M48 84v8M4 48h8M84 48h8"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-opacity="0.45"
      />
      <!-- Corner lock brackets -->
      <g class="reticle-brackets" :style="{ transform: `rotate(${reticle.progress * 45}deg)` }">
        <path d="M22 30V22h8M66 22h8v8M74 66v8h-8M30 74h-8v-8" stroke="#141414" stroke-width="3.5" />
        <path d="M22 30V22h8M66 22h8v8M74 66v8h-8M30 74h-8v-8" stroke="#fffa00" stroke-width="1.75" />
      </g>
      <!-- Contrast backing ring -->
      <circle cx="48" cy="48" r="32" stroke="rgba(20,20,20,0.28)" stroke-width="3" />
      <!-- Progress arc -->
      <circle
        cx="48"
        cy="48"
        r="32"
        stroke="#fffa00"
        stroke-width="2.5"
        stroke-linecap="butt"
        :stroke-dasharray="RETICLE_CIRC"
        :stroke-dashoffset="RETICLE_CIRC * (1 - reticle.progress)"
        transform="rotate(-90 48 48)"
      />
      <!-- Center tactical diamond -->
      <rect x="44" y="44" width="8" height="8" fill="#141414" stroke="#fffa00" stroke-width="1.5" transform="rotate(45 48 48)" />
    </svg>
    <div v-if="reticle.phase === 'charging'" class="reticle-tag mono">
      LINKING {{ Math.round(reticle.progress * 100) }}%
    </div>
  </div>

  <!-- Smooth Compositor-Driven Floating AI Chat Window (Dismiss = Hide Completely, Zero Lingering Icon) -->
  <Transition name="ef-ai-panel">
    <section
      v-if="drawerOpen"
      class="ai-drawer surface-card ef-chamfer"
      :class="{ 'aura-active': thinking || auraActive, dragging: isDraggingDrawer }"
      :style="drawerInlineStyle"
      role="dialog"
      aria-label="AI 现场助手"
    >
      <div class="ai-top-bar" aria-hidden="true" />
      <header class="ai-drawer-hd ef-stripes" @pointerdown="onDrawerDragStart">
        <div class="ai-hd-left">
          <span class="orb-mini mono" aria-hidden="true">AI</span>
          <div>
            <div class="ai-hd-title">AI 现场终端助手</div>
            <div class="ai-hd-sub mono">{{ thinking ? 'EXECUTING TOOLS...' : 'QUERY // WRITE // REPORT' }}</div>
          </div>
        </div>
        <div class="ai-hd-actions" @pointerdown.stop>
          <button type="button" class="ai-hd-btn" title="清空对话" @click="messages = []">清空</button>
          <button
            type="button"
            class="ai-hd-btn ai-close-btn"
            title="关闭并隐身 (Esc)"
            aria-label="关闭并隐身 AI 助手"
            @click="dismissDrawer"
          >
            ✕
          </button>
        </div>
      </header>

      <div ref="msgListRef" class="ai-msg-list">
        <div v-if="!messages.length" class="ai-welcome">
          <div class="ai-welcome-code mono">ENDFIELD // TACTICAL COPILOT</div>
          <div class="ai-welcome-title">有什么现场 IT 事务需要帮忙？</div>
          <div class="ai-prompts">
            <button type="button" class="ai-chip" @click="sendQuick('统计当前资产总数、在库数和 GMP 风险项')">
              <span class="chip-idx mono">01</span>
              <span>统计资产总数与 GMP 合规风险</span>
            </button>
            <button type="button" class="ai-chip" @click="sendQuick('帮我导出近 7 天资产变更周报')">
              <span class="chip-idx mono">02</span>
              <span>导出近 7 天资产变更周报</span>
            </button>
            <button type="button" class="ai-chip" @click="sendQuick('列出当前所有维修中和借用中资产')">
              <span class="chip-idx mono">03</span>
              <span>查询维修中与借用中资产</span>
            </button>
          </div>
        </div>

        <div v-for="(m, idx) in messages" :key="idx" class="ai-msg" :class="m.role">
          <div class="ai-bubble">
            <div class="ai-text">{{ m.content }}</div>
            <div v-if="m.downloads && m.downloads.length" class="ai-dl-list">
              <a
                v-for="(dl, dIdx) in m.downloads"
                :key="dl.filename || dIdx"
                :href="resolveApiUrl(dl.url)"
                :download="dl.filename || ''"
                class="ai-dl-card"
              >
                <div class="ai-dl-head">
                  <span class="ai-dl-title">{{ dl.title || dl.filename }}</span>
                  <span class="ai-dl-cta mono">下载 ↓</span>
                </div>
                <div v-if="dl.filename" class="ai-dl-file mono">{{ dl.filename }}</div>
                <div v-if="dl.summary" class="ai-dl-sum">{{ dl.summary }}</div>
              </a>
            </div>
            <div v-if="m.pending && m.pending.length" class="ai-confirm-list">
              <div v-for="act in m.pending" :key="act.action_id" class="ai-confirm-card">
                <div class="ai-confirm-title">待确认写入操作：{{ formatActionTitle(act) }}</div>
                <div v-if="formatActionArgs(act).length" class="ai-confirm-args">
                  <div v-for="(kv, kIdx) in formatActionArgs(act)" :key="kIdx" class="ai-arg-row">
                    <span class="ai-arg-k">{{ kv.label }}</span>
                    <span class="ai-arg-v mono">{{ kv.value }}</span>
                  </div>
                </div>
                <div v-if="act.resolved" class="ai-confirm-done" :class="{ err: act.failed }">{{ act.resolved }}</div>
                <div v-else class="ai-confirm-btns">
                  <n-button size="tiny" type="primary" @click="confirmAction(act, true)">确认执行</n-button>
                  <n-button size="tiny" secondary @click="confirmAction(act, false)">取消</n-button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div v-if="thinking" class="ai-msg assistant">
          <div class="ai-bubble thinking-bubble">正在分析并执行工具调用...</div>
        </div>
      </div>

      <form class="ai-input-bar" @submit.prevent="sendAi">
        <n-input
          v-model:value="inputText"
          size="small"
          placeholder="输入指令：如查库存 / 领用给张三 / 导出周报"
          :disabled="thinking"
          @keyup.enter.exact.prevent="sendAi"
        />
        <n-button size="small" type="primary" :loading="thinking" attr-type="submit">发送</n-button>
      </form>
    </section>
  </Transition>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { NButton, NInput, useMessage } from 'naive-ui'
import { jsonPost } from '@/api/client'
import { resolveApiUrl } from '@/utils/appRuntime'

interface PendingAction {
  action_id: string
  tool_name?: string
  tool?: string
  summary?: string
  arguments?: Record<string, any>
  resolved?: string
  failed?: boolean
}

interface DownloadItem {
  title?: string
  filename?: string
  url: string
  summary?: string
}

interface ChatMsg {
  role: 'user' | 'assistant'
  content: string
  pending?: PendingAction[]
  downloads?: DownloadItem[]
}

const TOOL_LABELS: Record<string, string> = {
  create_asset: '新增 IT 资产',
  update_asset: '更新资产信息',
  checkout_asset: '资产领用签出',
  checkin_asset: '资产归还入库',
  create_maintenance: '登记设备维修',
  create_loan: '登记设备借用',
  upsert_gmp_record: '新增 / 更新 GMP 记录',
  upsert_ledger_record: '新增 / 更新业务台账记录',
}

const ARG_LABELS: Record<string, string> = {
  asset_tag: '固资号 / 编号',
  module_key: '台账模块',
  employee_name: '领用人',
  borrower: '借用人',
  department: '部门',
  location: '位置',
  status: '目标状态',
  serial_number: '序列号 (SN)',
  category: '分类',
  brand: '品牌',
  model: '型号',
  name: '资产名称',
  issue_desc: '故障描述',
  vendor: '服务商',
  cost: '费用',
  expected_return_date: '预计归还',
  specs: '配置规格',
  note: '备注',
  notes: '备注',
  fields: '变更字段',
  custom_fields: '自定义字段',
}

function formatActionTitle(act: PendingAction): string {
  if (act.summary) return act.summary
  const tn = act.tool_name || act.tool || ''
  return TOOL_LABELS[tn] ? `${TOOL_LABELS[tn]} (${tn})` : (tn || '写操作')
}

function formatActionArgs(act: PendingAction): Array<{ label: string; value: string }> {
  const args = act.arguments
  if (!args || typeof args !== 'object') return []
  const out: Array<{ label: string; value: string }> = []
  for (const [k, v] of Object.entries(args)) {
    if (v === undefined || v === null || v === '') continue
    const label = ARG_LABELS[k] || k
    if (typeof v === 'object') {
      const entries = Object.entries(v).filter(([, fv]) => fv !== undefined && fv !== null && fv !== '')
      if (!entries.length) continue
      out.push({
        label,
        value: entries.map(([fk, fv]) => `${ARG_LABELS[fk] || fk}=${fv}`).join('；'),
      })
    } else {
      out.push({ label, value: String(v) })
    }
  }
  return out
}

const RETICLE_CIRC = 2 * Math.PI * 32

const msg = useMessage()
const msgListRef = ref<HTMLElement | null>(null)

const drawerOpen = ref(false)
const thinking = ref(false)
const auraActive = ref(false)
const isDraggingDrawer = ref(false)
const inputText = ref('')
const messages = ref<ChatMsg[]>([])

const lastAnchor = reactive({ x: Math.max(120, window.innerWidth - 110), y: 84 })
const drawerPos = reactive({ x: Math.max(12, window.innerWidth - 420), y: 68 })
const motionOrigin = reactive({ dx: 0, dy: -12, ox: '85%', oy: '12%' })

const reticle = reactive<{ phase: 'idle' | 'charging' | 'burst'; x: number; y: number; progress: number }>({
  phase: 'idle',
  x: 0,
  y: 0,
  progress: 0,
})

let auraTimer = 0
let burstTimer = 0
let holdDelayTimer = 0
let holdRaf = 0
let holdStart = 0
let holdOrigin = { x: 0, y: 0 }
let holding = false

function reducedMotion() {
  return Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
}

function getDrawerSize() {
  const vw = window.innerWidth
  const vh = window.innerHeight
  return {
    w: Math.min(404, Math.max(280, vw - 24)),
    h: Math.min(510, Math.max(360, vh - 76)),
  }
}

const drawerInlineStyle = computed(() => ({
  left: `${drawerPos.x}px`,
  top: `${drawerPos.y}px`,
  '--enter-dx': `${motionOrigin.dx}px`,
  '--enter-dy': `${motionOrigin.dy}px`,
  '--origin-x': motionOrigin.ox,
  '--origin-y': motionOrigin.oy,
}))

function anchorDrawer(sourceX?: number, sourceY?: number) {
  const { w, h } = getDrawerSize()
  const vw = window.innerWidth
  const vh = window.innerHeight
  const sx = sourceX ?? lastAnchor.x
  const sy = sourceY ?? lastAnchor.y

  let dx = sx > vw / 2 ? sx - w - 14 : sx + 18
  let dy = sy > vh / 2 ? sy - h + 28 : sy - 16
  if (vw < 540) {
    dx = Math.round((vw - w) / 2)
  }
  drawerPos.x = Math.max(12, Math.min(vw - w - 12, Math.round(dx)))
  drawerPos.y = Math.max(60, Math.min(vh - h - 12, Math.round(dy)))

  const relX = Math.max(8, Math.min(92, Math.round(((sx - drawerPos.x) / w) * 100)))
  const relY = Math.max(8, Math.min(92, Math.round(((sy - drawerPos.y) / h) * 100)))
  motionOrigin.ox = `${relX}%`
  motionOrigin.oy = `${relY}%`

  const cx = drawerPos.x + w / 2
  const cy = drawerPos.y + h / 2
  const rawDx = (sx - cx) * 0.14
  const rawDy = (sy - cy) * 0.14
  motionOrigin.dx = Math.max(-42, Math.min(42, Math.round(rawDx)))
  motionOrigin.dy = Math.max(-36, Math.min(36, Math.round(rawDy)))
}

function clampOnResize() {
  if (drawerOpen.value) anchorDrawer()
}

function clearReticleImmediately() {
  clearTimeout(burstTimer)
  reticle.phase = 'idle'
  reticle.progress = 0
}

function triggerReticleBurst(cx: number, cy: number) {
  clearTimeout(burstTimer)
  if (reducedMotion()) {
    clearReticleImmediately()
    return
  }
  reticle.x = cx
  reticle.y = cy
  reticle.progress = 1
  reticle.phase = 'burst'
  burstTimer = window.setTimeout(() => {
    reticle.phase = 'idle'
    reticle.progress = 0
  }, 260)
}

function summonAt(x: number, y: number, showBurst = true) {
  clearTimeout(auraTimer)
  lastAnchor.x = x
  lastAnchor.y = y

  if (showBurst) {
    triggerReticleBurst(x, y)
  } else {
    clearReticleImmediately()
  }

  auraActive.value = true
  anchorDrawer(x, y)
  drawerOpen.value = true

  auraTimer = window.setTimeout(() => {
    auraActive.value = false
  }, 850)
}

/* Unified Close & Hide — leaves ZERO floating icon behind */
function dismissDrawer() {
  clearReticleImmediately()
  clearTimeout(auraTimer)
  auraActive.value = false
  drawerOpen.value = false
}

/* Dragging the Chat Window by its Header */
function onDrawerDragStart(e: PointerEvent) {
  if (e.button !== 0) return
  const startX = e.clientX
  const startY = e.clientY
  const origX = drawerPos.x
  const origY = drawerPos.y
  const { w } = getDrawerSize()
  isDraggingDrawer.value = true

  const onMove = (ev: PointerEvent) => {
    drawerPos.x = Math.min(Math.max(12, Math.round(origX + ev.clientX - startX)), Math.max(12, window.innerWidth - w - 12))
    drawerPos.y = Math.min(Math.max(58, Math.round(origY + ev.clientY - startY)), Math.max(58, window.innerHeight - 120))
  }
  const onUp = () => {
    isDraggingDrawer.value = false
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
  }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

/* Long-press any surrounding blank margin or open canvas area to summon AI */
function isBlankTarget(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false
  if (target.closest('button, a, input, textarea, select, [contenteditable], .vxe-table, .n-data-table, .n-modal, .n-dialog, .ai-drawer, .n-menu, .ef-rail')) {
    return false
  }
  return true
}

function cancelHold() {
  const wasHolding = holding
  holding = false
  clearTimeout(holdDelayTimer)
  cancelAnimationFrame(holdRaf)
  holdRaf = 0
  if (wasHolding && reticle.phase === 'charging') {
    clearReticleImmediately()
    if (!drawerOpen.value) {
      auraActive.value = false
    }
  }
}

function onGlobalPointerDown(e: PointerEvent) {
  if (e.button !== 0 || drawerOpen.value || !isBlankTarget(e.target)) return
  holdOrigin = { x: e.clientX, y: e.clientY }
  holding = true
  holdDelayTimer = window.setTimeout(() => {
    if (!holding) return
    holdStart = performance.now()
    auraActive.value = true
    reticle.x = holdOrigin.x
    reticle.y = holdOrigin.y
    reticle.progress = 0
    reticle.phase = 'charging'

    const tick = (now: number) => {
      if (!holding) return
      const p = Math.min(1, (now - holdStart) / 360)
      reticle.progress = p
      if (p >= 1) {
        holding = false
        holdRaf = 0
        summonAt(holdOrigin.x, holdOrigin.y, true)
      } else {
        holdRaf = requestAnimationFrame(tick)
      }
    }
    holdRaf = requestAnimationFrame(tick)
  }, 120)
}

function onGlobalPointerMove(e: PointerEvent) {
  if (!holding) return
  if (Math.hypot(e.clientX - holdOrigin.x, e.clientY - holdOrigin.y) > 10) {
    cancelHold()
  }
}

function onGlobalKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && drawerOpen.value) {
    e.preventDefault()
    dismissDrawer()
    return
  }
  if (e.altKey && e.key.toLowerCase() === 'a') {
    e.preventDefault()
    if (drawerOpen.value) dismissDrawer()
    else summonAt(window.innerWidth - 110, 82, false)
  }
}

function onSummonEvent() {
  if (drawerOpen.value) {
    dismissDrawer()
  } else {
    summonAt(window.innerWidth - 110, 82, false)
  }
}

function scrollMsgs() {
  nextTick(() => {
    if (msgListRef.value) msgListRef.value.scrollTop = msgListRef.value.scrollHeight
  })
}

async function sendQuick(text: string) {
  inputText.value = text
  await sendAi()
}

async function sendAi() {
  const q = inputText.value.trim()
  if (!q || thinking.value) return
  inputText.value = ''
  // Snapshot prior history BEFORE appending current user message so it isn't duplicated
  const history = messages.value.slice(-10).map((m) => ({ role: m.role, content: m.content }))
  messages.value.push({ role: 'user', content: q })
  scrollMsgs()
  thinking.value = true
  try {
    const r = await jsonPost('/api/ai/chat', { message: q, history })
    messages.value.push({
      role: 'assistant',
      content: r.reply || r.message || '已处理完成。',
      pending: Array.isArray(r.pending_actions) ? r.pending_actions : [],
      downloads: Array.isArray(r.downloads) ? r.downloads : [],
    })
  } catch (e: any) {
    messages.value.push({ role: 'assistant', content: `调用失败：${e.message || '请先在系统设置中配置 AI 模型接口'}` })
  } finally {
    thinking.value = false
    scrollMsgs()
  }
}

async function confirmAction(act: PendingAction, approve: boolean) {
  try {
    const r = await jsonPost('/api/ai/confirm', { action_id: act.action_id, approve })
    const text = r.result || r.message || (approve ? '已确认执行' : '已取消')
    if (r.ok === false) {
      act.failed = true
      act.resolved = `执行失败：${text}`
      msg.error(text)
    } else {
      act.failed = false
      act.resolved = text
      if (approve) msg.success(text)
      else msg.info(text)
    }
  } catch (e: any) {
    act.failed = true
    act.resolved = `执行失败：${e.message}`
    msg.error(e.message)
  }
}

onMounted(() => {
  window.addEventListener('pointerdown', onGlobalPointerDown)
  window.addEventListener('pointermove', onGlobalPointerMove)
  window.addEventListener('pointerup', cancelHold)
  window.addEventListener('pointercancel', cancelHold)
  window.addEventListener('blur', cancelHold)
  window.addEventListener('keydown', onGlobalKeydown)
  window.addEventListener('resize', clampOnResize)
  window.addEventListener('local-it:summon-ai', onSummonEvent)
})

onBeforeUnmount(() => {
  cancelHold()
  clearReticleImmediately()
  clearTimeout(auraTimer)
  window.removeEventListener('pointerdown', onGlobalPointerDown)
  window.removeEventListener('pointermove', onGlobalPointerMove)
  window.removeEventListener('pointerup', cancelHold)
  window.removeEventListener('pointercancel', cancelHold)
  window.removeEventListener('blur', cancelHold)
  window.removeEventListener('keydown', onGlobalKeydown)
  window.removeEventListener('resize', clampOnResize)
  window.removeEventListener('local-it:summon-ai', onSummonEvent)
})
</script>

<style scoped>
/* Razor-Sharp 2px Endfield Hairline Perimeter Scan (No Blur Filter, Compositor Opacity Only) */
.ai-perimeter-scan {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: var(--z-ai);
  opacity: 0;
  transition: opacity 220ms var(--ease-out);
}
.ai-perimeter-scan.active {
  opacity: 0.92;
}
.ai-perimeter-scan::after {
  content: "";
  position: absolute;
  inset: 0;
  padding: 2px;
  background: conic-gradient(
    from var(--siri-angle),
    #fffa00 0deg,
    rgba(255, 250, 0, 0.08) 72deg,
    #00e5ff 165deg,
    rgba(255, 0, 153, 0.25) 245deg,
    #fffa00 360deg
  );
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
          mask-composite: exclude;
}
@media (prefers-reduced-motion: no-preference) {
  .ai-perimeter-scan.active::after {
    animation: siriSpin 2.6s linear infinite;
  }
}

/* Crisp SVG Tactical Lock-On Reticle (Positioned via GPU translate3d) */
.ai-reticle {
  position: fixed;
  top: 0;
  left: 0;
  width: 96px;
  height: 96px;
  margin-left: -48px;
  margin-top: -48px;
  pointer-events: none;
  z-index: calc(var(--z-ai) + 2);
  color: var(--ink);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}
.reticle-svg {
  display: block;
  overflow: visible;
}
.reticle-brackets {
  transform-origin: 48px 48px;
}
.reticle-tag {
  position: absolute;
  top: calc(100% + 2px);
  padding: 2px 7px;
  background: #141518;
  color: #fffa00;
  border: 1px solid rgba(255, 250, 0, 0.55);
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.12em;
  white-space: nowrap;
}
.ai-reticle.burst .reticle-svg {
  animation: efReticleBurst 240ms var(--ease-out) forwards;
}
@keyframes efReticleBurst {
  from {
    opacity: 1;
    transform: scale(0.95);
  }
  to {
    opacity: 0;
    transform: scale(1.48);
  }
}

/* Floating Endfield Chat Drawer */
.ai-drawer {
  position: fixed;
  z-index: var(--z-ai);
  width: min(404px, calc(100vw - 24px));
  height: min(510px, calc(100dvh - 76px));
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-color: var(--border-strong);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.42);
  transform-origin: var(--origin-x, 85%) var(--origin-y, 12%);
}
.ai-drawer.dragging {
  transition: none !important;
  user-select: none;
}
.ai-drawer.aura-active {
  border-color: var(--ef-yellow);
}
.ai-top-bar {
  height: 3px;
  background: var(--ef-prism);
  flex-shrink: 0;
  transform-origin: left;
  animation: efTopBarSweep 280ms var(--ease-out) both;
}
@keyframes efTopBarSweep {
  from { transform: scaleX(0); }
  to { transform: scaleX(1); }
}

/* Smooth Compositor-Only Enter/Exit Transitions */
.ef-ai-panel-enter-active {
  transition:
    opacity 220ms cubic-bezier(0.16, 1, 0.3, 1),
    transform 260ms cubic-bezier(0.16, 1, 0.3, 1);
}
.ef-ai-panel-leave-active {
  transition:
    opacity 150ms cubic-bezier(0.4, 0, 1, 1),
    transform 170ms cubic-bezier(0.4, 0, 1, 1);
}
.ef-ai-panel-enter-from,
.ef-ai-panel-leave-to {
  opacity: 0;
  transform: translate3d(var(--enter-dx, 0px), var(--enter-dy, -12px), 0) scale(0.92);
}

@media (prefers-reduced-motion: reduce) {
  .ef-ai-panel-enter-active,
  .ef-ai-panel-leave-active {
    transition: opacity 110ms linear;
  }
  .ef-ai-panel-enter-from,
  .ef-ai-panel-leave-to {
    transform: none;
  }
  .ai-top-bar {
    animation: none;
  }
}

.ai-drawer-hd {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 11px 14px;
  border-bottom: 1px solid var(--border);
  cursor: move;
  user-select: none;
}
.ai-hd-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.orb-mini {
  width: 24px;
  height: 24px;
  background: var(--ef-yellow);
  color: #141414;
  font-size: 11px;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  clip-path: polygon(0 0, calc(100% - 5px) 0, 100% 5px, 100% 100%, 0 100%);
}
.ai-hd-title {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
}
.ai-hd-sub {
  font-size: 10px;
  letter-spacing: 0.08em;
  color: var(--muted);
  white-space: nowrap;
}
.ai-hd-actions {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
}
.ai-hd-btn {
  height: 24px;
  padding: 0 8px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 11.5px;
  cursor: pointer;
  transition: background-color 140ms var(--ease-out), border-color 140ms var(--ease-out), color 140ms var(--ease-out);
}
.ai-hd-btn:hover {
  background: var(--bg-hover);
  border-color: var(--border-strong);
  color: var(--ink);
}
.ai-close-btn {
  width: 26px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
}
.ai-close-btn:hover {
  background: #141414;
  border-color: var(--ef-yellow);
  color: #fffa00;
}

.ai-msg-list {
  flex: 1;
  overflow-y: auto;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.ai-welcome {
  margin: auto 0;
  text-align: left;
}
.ai-welcome-code {
  font-size: 10px;
  letter-spacing: 0.14em;
  color: var(--muted);
  margin-bottom: 4px;
}
.ai-welcome-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--ink);
  margin-bottom: 12px;
}
.ai-prompts {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.ai-chip {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 11px;
  border: 1px solid var(--border);
  border-left: 3px solid var(--ef-yellow);
  background: var(--bg-subtle);
  color: var(--text);
  font-size: 12.5px;
  text-align: left;
  cursor: pointer;
  transition: border-color 140ms var(--ease-out), background-color 140ms var(--ease-out), transform 140ms var(--ease-out);
}
.ai-chip:hover {
  border-color: var(--border-strong);
  border-left-color: var(--ef-yellow);
  background: var(--bg-hover);
  color: var(--ink);
  transform: translateX(2px);
}
.chip-idx {
  font-size: 10.5px;
  font-weight: 700;
  padding: 1px 5px;
  background: var(--ef-block-bg);
  color: var(--ef-block-ink);
  flex-shrink: 0;
}

.ai-msg {
  display: flex;
}
.ai-msg.user {
  justify-content: flex-end;
}
.ai-bubble {
  max-width: 86%;
  padding: 9px 12px;
  border-radius: 2px;
  font-size: 12.5px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}
.ai-msg.user .ai-bubble {
  background: var(--accent);
  color: var(--accent-ink);
  font-weight: 600;
}
.ai-msg.assistant .ai-bubble {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  color: var(--text);
}
.thinking-bubble {
  color: var(--muted);
}

.ai-confirm-list {
  margin-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ai-confirm-card {
  padding: 8px 10px;
  border: 1px solid var(--accent-border);
  background: var(--panel);
}
.ai-confirm-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
  margin-bottom: 6px;
}
.ai-confirm-btns {
  display: flex;
  gap: 6px;
}
.ai-confirm-done {
  font-size: 11.5px;
  color: var(--success);
}
.ai-confirm-done.err {
  color: var(--danger);
}
.ai-confirm-args {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-bottom: 7px;
  padding: 6px 8px;
  background: var(--bg-subtle);
  border: 1px dashed var(--border);
  font-size: 11.5px;
}
.ai-arg-row {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}
.ai-arg-k {
  color: var(--muted);
  flex-shrink: 0;
}
.ai-arg-v {
  color: var(--ink);
  text-align: right;
  word-break: break-all;
}
.ai-dl-list {
  margin-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ai-dl-card {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 8px 10px;
  border: 1px solid var(--accent-border);
  background: var(--panel);
  color: var(--ink);
  text-decoration: none;
  transition: border-color 140ms var(--ease-out), background-color 140ms var(--ease-out);
}
.ai-dl-card:hover {
  border-color: var(--ef-yellow);
  background: var(--bg-hover);
}
.ai-dl-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.ai-dl-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--ink);
}
.ai-dl-cta {
  font-size: 11px;
  font-weight: 700;
  padding: 1px 6px;
  background: var(--ef-yellow);
  color: #141414;
  flex-shrink: 0;
}
.ai-dl-file {
  font-size: 10.5px;
  color: var(--muted);
  word-break: break-all;
}
.ai-dl-sum {
  font-size: 11.5px;
  color: var(--text-2);
}

.ai-input-bar {
  display: flex;
  gap: 8px;
  padding: 10px 12px;
  border-top: 1px solid var(--border);
  background: var(--bg-subtle);
}

@media (max-width: 768px) {
  .ai-drawer {
    left: max(10px, var(--ef-safe-left, 0px)) !important;
    right: max(10px, var(--ef-safe-right, 0px)) !important;
    top: auto !important;
    bottom: calc(var(--ef-mobile-bottom-h, 58px) + var(--ef-safe-bottom, 0px) + 10px) !important;
    width: auto;
    height: min(68dvh, 480px);
    transform-origin: center bottom;
  }
}
</style>
