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

  <!-- Edge Micro-Beacon when stowed (Hidden while drawer is open) -->
  <Transition name="ef-beacon-slide">
    <button
      v-if="stowed && !drawerOpen"
      type="button"
      class="ai-edge-beacon"
      :style="beaconStyle"
      aria-label="唤醒 AI 助手"
      title="点击或长按空白处呼出 AI 助手 (Alt+A)"
      @click="summonAt(beaconAnchorX(), pos.y + 23, true)"
    >
      <span class="beacon-core" />
    </button>
  </Transition>

  <!-- Freely Draggable Floating Orb Button (Strictly Hidden when Drawer is Open — Zero Overlap!) -->
  <Transition name="ef-fab-pop">
    <button
      v-if="!stowed && !drawerOpen"
      ref="fabRef"
      type="button"
      class="ai-fab"
      :style="{ transform: `translate3d(${pos.x}px, ${pos.y}px, 0)` }"
      aria-label="打开或拖动 AI 助手"
      title="点击展开 AI 助手 · 按住可拖动到任意位置"
      @pointerdown="onFabPointerDown"
    >
      <span class="orb-sphere" aria-hidden="true" />
    </button>
  </Transition>

  <!-- Smooth Compositor-Driven Floating AI Chat Window -->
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
          <button type="button" class="ai-hd-btn" title="立即隐身" @click="stowNow">隐身</button>
          <button type="button" class="ai-hd-btn" aria-label="关闭 AI 助手" @click="closeDrawer">✕</button>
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
            <div v-if="m.pending && m.pending.length" class="ai-confirm-list">
              <div v-for="act in m.pending" :key="act.action_id" class="ai-confirm-card">
                <div class="ai-confirm-title">待确认写入操作：{{ act.summary || act.tool }}</div>
                <div v-if="act.resolved" class="ai-confirm-done">{{ act.resolved }}</div>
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

interface ChatMsg {
  role: 'user' | 'assistant'
  content: string
  pending?: Array<{ action_id: string; tool?: string; summary?: string; resolved?: string }>
}

const RETICLE_CIRC = 2 * Math.PI * 32

const msg = useMessage()
const fabRef = ref<HTMLElement | null>(null)
const msgListRef = ref<HTMLElement | null>(null)

const stowed = ref(true)
const drawerOpen = ref(false)
const thinking = ref(false)
const auraActive = ref(false)
const isDraggingDrawer = ref(false)
const inputText = ref('')
const messages = ref<ChatMsg[]>([])

const pos = reactive({ x: Math.max(24, window.innerWidth - 78), y: Math.max(80, window.innerHeight - 92) })
const drawerPos = reactive({ x: Math.max(12, window.innerWidth - 420), y: Math.max(62, window.innerHeight - 536) })
const motionOrigin = reactive({ dx: 0, dy: 14, ox: '85%', oy: '85%' })

const reticle = reactive<{ phase: 'idle' | 'charging' | 'burst'; x: number; y: number; progress: number }>({
  phase: 'idle',
  x: 0,
  y: 0,
  progress: 0,
})

let stowTimer = 0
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

const beaconStyle = computed(() => {
  const onRight = pos.x > window.innerWidth / 2
  return {
    top: `${Math.min(window.innerHeight - 86, Math.max(84, pos.y))}px`,
    left: onRight ? 'auto' : '72px',
    right: onRight ? '14px' : 'auto',
  }
})

function beaconAnchorX() {
  return pos.x > window.innerWidth / 2 ? window.innerWidth - 26 : 84
}

const drawerInlineStyle = computed(() => ({
  left: `${drawerPos.x}px`,
  top: `${drawerPos.y}px`,
  '--enter-dx': `${motionOrigin.dx}px`,
  '--enter-dy': `${motionOrigin.dy}px`,
  '--origin-x': motionOrigin.ox,
  '--origin-y': motionOrigin.oy,
}))

function loadSavedPos() {
  try {
    const raw = localStorage.getItem('local_it_ai_pos')
    if (raw) {
      const p = JSON.parse(raw)
      if (typeof p.x === 'number' && typeof p.y === 'number') {
        pos.x = Math.min(window.innerWidth - 64, Math.max(76, p.x))
        pos.y = Math.min(window.innerHeight - 64, Math.max(64, p.y))
      }
    }
  } catch (_) {}
}

function savePos() {
  try { localStorage.setItem('local_it_ai_pos', JSON.stringify({ x: pos.x, y: pos.y })) } catch (_) {}
}

function anchorDrawer(sourceX?: number, sourceY?: number) {
  const { w, h } = getDrawerSize()
  const vw = window.innerWidth
  const vh = window.innerHeight
  const sx = sourceX ?? (pos.x + 23)
  const sy = sourceY ?? (pos.y + 23)

  let dx = sx > vw / 2 ? sx - w - 12 : sx + 18
  let dy = sy > vh / 2 ? sy - h + 32 : sy - 20
  // On compact viewports center nicely horizontally
  if (vw < 540) {
    dx = Math.round((vw - w) / 2)
  }
  drawerPos.x = Math.max(12, Math.min(vw - w - 12, Math.round(dx)))
  drawerPos.y = Math.max(60, Math.min(vh - h - 12, Math.round(dy)))

  // Compute subtle, natural directional origin relative to drawer box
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
  pos.x = Math.min(Math.max(76, pos.x), Math.max(76, window.innerWidth - 64))
  pos.y = Math.min(Math.max(64, pos.y), Math.max(64, window.innerHeight - 64))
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
  // Deterministic unmount — never leaves a lingering ring on screen
  burstTimer = window.setTimeout(() => {
    reticle.phase = 'idle'
    reticle.progress = 0
  }, 260)
}

function summonAt(x: number, y: number, openPanel = true, showBurst = true) {
  clearTimeout(stowTimer)
  clearTimeout(auraTimer)
  stowed.value = false
  pos.x = Math.min(Math.max(76, Math.round(x - 23)), Math.max(76, window.innerWidth - 64))
  pos.y = Math.min(Math.max(64, Math.round(y - 23)), Math.max(64, window.innerHeight - 64))
  savePos()

  if (showBurst) {
    triggerReticleBurst(x, y)
  } else {
    clearReticleImmediately()
  }

  auraActive.value = true
  if (openPanel) {
    anchorDrawer(x, y)
    drawerOpen.value = true
  }
  auraTimer = window.setTimeout(() => {
    auraActive.value = false
  }, 850)
}

function closeDrawer() {
  clearReticleImmediately()
  drawerOpen.value = false
  clearTimeout(stowTimer)
  stowTimer = window.setTimeout(() => {
    if (!drawerOpen.value) stowed.value = true
  }, 6500)
}

function stowNow() {
  clearReticleImmediately()
  clearTimeout(stowTimer)
  drawerOpen.value = false
  stowed.value = true
}

/* Dragging the Floating Orb */
function onFabPointerDown(e: PointerEvent) {
  if (e.button !== 0) return
  clearTimeout(stowTimer)
  const startX = e.clientX
  const startY = e.clientY
  const origX = pos.x
  const origY = pos.y
  let moved = false
  const el = fabRef.value
  el?.setPointerCapture?.(e.pointerId)

  const onMove = (ev: PointerEvent) => {
    const dx = ev.clientX - startX
    const dy = ev.clientY - startY
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) moved = true
    pos.x = Math.min(Math.max(76, Math.round(origX + dx)), Math.max(76, window.innerWidth - 64))
    pos.y = Math.min(Math.max(64, Math.round(origY + dy)), Math.max(64, window.innerHeight - 64))
  }
  const onUp = () => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
    savePos()
    if (!moved) {
      anchorDrawer(pos.x + 23, pos.y + 23)
      drawerOpen.value = true
    }
  }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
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

/* Long-press blank space anywhere to summon AI */
function isBlankTarget(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false
  if (target.closest('button, a, input, textarea, select, [contenteditable], .vxe-table, .n-modal, .n-dialog, .ai-drawer, .ai-fab, .ai-edge-beacon, .n-menu, .ef-rail')) {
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
        summonAt(holdOrigin.x, holdOrigin.y, true, true)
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
    closeDrawer()
    return
  }
  if (e.altKey && e.key.toLowerCase() === 'a') {
    e.preventDefault()
    if (drawerOpen.value) closeDrawer()
    else summonAt(pos.x + 23, pos.y + 23, true, false)
  }
}

function onSummonEvent() {
  if (drawerOpen.value) {
    closeDrawer()
  } else {
    // Summon cleanly near top-right action trigger without a stray mid-screen circle
    summonAt(window.innerWidth - 96, 86, true, false)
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
  messages.value.push({ role: 'user', content: q })
  scrollMsgs()
  thinking.value = true
  try {
    const history = messages.value.slice(-10).map((m) => ({ role: m.role, content: m.content }))
    const r = await jsonPost('/api/ai/chat', { message: q, history })
    messages.value.push({
      role: 'assistant',
      content: r.reply || r.message || '已处理完成。',
      pending: r.pending_actions || [],
    })
  } catch (e: any) {
    messages.value.push({ role: 'assistant', content: `调用失败：${e.message || '请先在系统设置中配置 AI 模型接口'}` })
  } finally {
    thinking.value = false
    scrollMsgs()
  }
}

async function confirmAction(act: { action_id: string; resolved?: string }, approve: boolean) {
  try {
    const r = await jsonPost('/api/ai/confirm', { action_id: act.action_id, approve })
    act.resolved = approve ? (r.message || '已确认执行') : '已取消'
    msg.success(act.resolved)
  } catch (e: any) {
    msg.error(e.message)
  }
}

onMounted(() => {
  loadSavedPos()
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
  clearTimeout(stowTimer)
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

/* Endfield Tactical Edge Micro-Beacon */
.ai-edge-beacon {
  position: fixed;
  z-index: var(--z-ai);
  width: 22px;
  height: 44px;
  border: 1px solid var(--border-strong);
  background: #15161a;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
  clip-path: polygon(0 0, calc(100% - 6px) 0, 100% 6px, 100% 100%, 6px 100%, 0 calc(100% - 6px));
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.28);
  transition: transform 160ms var(--ease-out), border-color 160ms var(--ease-out);
}
.ai-edge-beacon:hover {
  transform: translateX(-3px);
  border-color: var(--ef-yellow);
}
.beacon-core {
  width: 4px;
  height: 18px;
  background: linear-gradient(180deg, #fffa00 0 68%, #48d2a0 68% 100%);
}

/* Draggable Endfield Chamfered Tactical Orb (GPU translate3d positioning) */
.ai-fab {
  position: fixed;
  top: 0;
  left: 0;
  z-index: var(--z-ai);
  width: 46px;
  height: 46px;
  border: 1px solid var(--ef-yellow);
  background: #15161a;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: grab;
  clip-path: polygon(8px 0, 100% 0, 100% calc(100% - 8px), calc(100% - 8px) 100%, 0 100%, 0 8px);
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.36);
  padding: 0;
  user-select: none;
  touch-action: none;
  transition: border-color 150ms var(--ease-out), opacity 150ms var(--ease-out);
}
.ai-fab:active { cursor: grabbing; }
.ai-fab:hover .orb-sphere { transform: rotate(45deg) scale(1.12); }

.orb-sphere {
  width: 17px;
  height: 17px;
  background: var(--ef-yellow);
  transform: rotate(45deg);
  position: relative;
  transition: transform 160ms var(--ease-out);
}
.orb-sphere::after {
  content: "";
  position: absolute;
  inset: 4px;
  background: #15161a;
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
  transform-origin: var(--origin-x, 85%) var(--origin-y, 85%);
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
  transform: translate3d(var(--enter-dx, 0px), var(--enter-dy, 12px), 0) scale(0.92);
}

.ef-fab-pop-enter-active,
.ef-fab-pop-leave-active {
  transition: opacity 150ms var(--ease-out);
}
.ef-fab-pop-enter-from,
.ef-fab-pop-leave-to {
  opacity: 0;
}

.ef-beacon-slide-enter-active,
.ef-beacon-slide-leave-active {
  transition: opacity 160ms var(--ease-out), transform 180ms var(--ease-out);
}
.ef-beacon-slide-enter-from,
.ef-beacon-slide-leave-to {
  opacity: 0;
  transform: translateX(8px);
}

@media (prefers-reduced-motion: reduce) {
  .ef-ai-panel-enter-active,
  .ef-ai-panel-leave-active,
  .ef-beacon-slide-enter-active,
  .ef-beacon-slide-leave-active {
    transition: opacity 110ms linear;
  }
  .ef-ai-panel-enter-from,
  .ef-ai-panel-leave-to,
  .ef-beacon-slide-enter-from,
  .ef-beacon-slide-leave-to {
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
  gap: 4px;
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

.ai-input-bar {
  display: flex;
  gap: 8px;
  padding: 10px 12px;
  border-top: 1px solid var(--border);
  background: var(--bg-subtle);
}
</style>
