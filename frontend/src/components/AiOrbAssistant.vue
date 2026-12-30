<template>
  <!-- Full-Viewport Apple Intelligence Perimeter Aura -->
  <div
    class="ai-screen-aura"
    :class="{ active: auraActive }"
    :style="{ '--aura-p': auraProgress }"
    aria-hidden="true"
  />

  <!-- WebGL GLSL Liquid-Glass Summon Orb Canvas (0% CPU when idle) -->
  <canvas
    v-show="summonCanvasActive"
    ref="summonCanvasRef"
    class="ai-summon-gl"
    aria-hidden="true"
  />

  <!-- Edge Micro-Beacon when stowed -->
  <button
    v-if="stowed && !drawerOpen"
    type="button"
    class="ai-edge-beacon"
    :style="beaconStyle"
    aria-label="唤醒 AI 助手"
    title="点击或长按空白处呼出 AI 助手 (Alt+A)"
    @click="summonAt(pos.x, pos.y, true)"
  >
    <span class="beacon-core" />
  </button>

  <!-- Freely Draggable Floating Orb Button -->
  <button
    v-show="!stowed || drawerOpen"
    ref="fabRef"
    type="button"
    class="ai-fab"
    :class="{ open: drawerOpen }"
    :style="{ left: `${pos.x}px`, top: `${pos.y}px` }"
    aria-label="打开或拖动 AI 助手"
    title="点击展开 AI 助手 · 按住可拖动到任意位置"
    @pointerdown="onFabPointerDown"
  >
    <span class="orb-sphere" aria-hidden="true" />
  </button>

  <!-- Draggable Floating AI Chat Window -->
  <section
    v-if="drawerOpen"
    class="ai-drawer surface-card ef-chamfer"
    :class="{ 'aura-active': thinking || auraActive }"
    :style="{ left: `${drawerPos.x}px`, top: `${drawerPos.y}px` }"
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
        <button type="button" class="ai-hd-btn" aria-label="关闭" @click="closeDrawer">✕</button>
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

const msg = useMessage()
const fabRef = ref<HTMLElement | null>(null)
const summonCanvasRef = ref<HTMLCanvasElement | null>(null)
const msgListRef = ref<HTMLElement | null>(null)

const stowed = ref(true)
const drawerOpen = ref(false)
const thinking = ref(false)
const auraActive = ref(false)
const auraProgress = ref(0)
const summonCanvasActive = ref(false)
const inputText = ref('')
const messages = ref<ChatMsg[]>([])

const pos = reactive({ x: Math.max(24, window.innerWidth - 78), y: Math.max(80, window.innerHeight - 92) })
const drawerPos = reactive({ x: Math.max(20, window.innerWidth - 430), y: Math.max(70, window.innerHeight - 560) })

let stowTimer = 0
let auraTimer = 0
let holdDelayTimer = 0
let holdRaf = 0
let glRaf = 0
let holdStart = 0
let holdOrigin = { x: 0, y: 0 }
let holding = false

const beaconStyle = computed(() => {
  const onRight = pos.x > window.innerWidth / 2
  return {
    top: `${Math.min(window.innerHeight - 86, Math.max(84, pos.y))}px`,
    left: onRight ? 'auto' : '12px',
    right: onRight ? '14px' : 'auto',
  }
})

function loadSavedPos() {
  try {
    const raw = localStorage.getItem('local_it_ai_pos')
    if (raw) {
      const p = JSON.parse(raw)
      if (typeof p.x === 'number' && typeof p.y === 'number') {
        pos.x = Math.min(window.innerWidth - 64, Math.max(16, p.x))
        pos.y = Math.min(window.innerHeight - 64, Math.max(64, p.y))
      }
    }
  } catch (_) {}
}

function savePos() {
  try { localStorage.setItem('local_it_ai_pos', JSON.stringify({ x: pos.x, y: pos.y })) } catch (_) {}
}

function anchorDrawer() {
  const W = 396
  const H = 500
  const vw = window.innerWidth
  const vh = window.innerHeight
  let dx = pos.x > vw / 2 ? pos.x - W - 14 : pos.x + 62
  let dy = pos.y > vh / 2 ? pos.y - H + 48 : pos.y
  drawerPos.x = Math.max(14, Math.min(vw - W - 14, dx))
  drawerPos.y = Math.max(62, Math.min(vh - H - 14, dy))
}

function clampOnResize() {
  pos.x = Math.min(Math.max(16, pos.x), Math.max(16, window.innerWidth - 64))
  pos.y = Math.min(Math.max(64, pos.y), Math.max(64, window.innerHeight - 64))
  if (drawerOpen.value) anchorDrawer()
}

/* Native WebGL 1.0 Endfield Tactical Optical Pulse Shader (runs ONLY during press/burst) */
const ORB_VS = `
attribute vec2 a_p;
varying vec2 v_uv;
void main(){ v_uv = a_p * 0.5 + 0.5; gl_Position = vec4(a_p, 0.0, 1.0); }
`
const ORB_FS = `
precision mediump float;
varying vec2 v_uv;
uniform vec2 u_res;
uniform vec2 u_center;
uniform float u_time;
uniform float u_prog;
uniform float u_burst;

void main() {
  vec2 px = vec2(v_uv.x * u_res.x, (1.0 - v_uv.y) * u_res.y);
  vec2 d = px - u_center;
  float dist = length(d);
  float baseR = mix(20.0, 58.0, u_prog) + u_burst * 110.0;
  float angle = atan(d.y, d.x);
  float tick = step(0.55, sin(angle * 12.0 + u_time * 3.0));
  float r = dist / max(1.0, baseR);

  float outerRing = exp(-pow(abs(r - 0.92) * 12.0, 2.0));
  float innerRing = exp(-pow(abs(r - 0.62) * 14.0, 2.0)) * (0.45 + 0.55 * tick);
  float core = exp(-r * r * 3.8) * (1.0 - u_burst * 0.78);

  vec3 efYellow = vec3(1.0, 0.98, 0.0);
  vec3 efCyan = vec3(0.0, 0.90, 0.60);
  vec3 efWhite = vec3(0.98, 0.99, 1.0);
  float mixBand = 0.5 + 0.5 * sin(angle * 2.0 - u_time * 3.2);
  vec3 col = mix(efYellow, efCyan, mixBand * 0.35);
  col = mix(col, efWhite, core * 0.6);

  float alpha = clamp((outerRing * 0.9 + innerRing * 0.6 + core * 0.55) * (1.0 - u_burst * 0.9), 0.0, 0.92);
  gl_FragColor = vec4(col * (1.05 + outerRing * 0.35), alpha);
}
`

let glCtx: WebGLRenderingContext | null = null
let glProg: WebGLProgram | null = null
let glUniforms: Record<string, WebGLUniformLocation | null> = {}

function initGl(canvas: HTMLCanvasElement) {
  if (glCtx) return true
  const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: false, antialias: true })
  if (!gl) return false
  const compile = (type: number, src: string) => {
    const s = gl.createShader(type)!
    gl.shaderSource(s, src)
    gl.compileShader(s)
    return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null
  }
  const vs = compile(gl.VERTEX_SHADER, ORB_VS)
  const fs = compile(gl.FRAGMENT_SHADER, ORB_FS)
  if (!vs || !fs) return false
  const p = gl.createProgram()!
  gl.attachShader(p, vs)
  gl.attachShader(p, fs)
  gl.linkProgram(p)
  const buf = gl.createBuffer()
  gl.bindBuffer(gl.ARRAY_BUFFER, buf)
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)
  const loc = gl.getAttribLocation(p, 'a_p')
  gl.enableVertexAttribArray(loc)
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0)
  gl.enable(gl.BLEND)
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA)
  glCtx = gl
  glProg = p
  glUniforms = {
    res: gl.getUniformLocation(p, 'u_res'),
    center: gl.getUniformLocation(p, 'u_center'),
    time: gl.getUniformLocation(p, 'u_time'),
    prog: gl.getUniformLocation(p, 'u_prog'),
    burst: gl.getUniformLocation(p, 'u_burst'),
  }
  return true
}

function drawOrbFrame(cx: number, cy: number, prog: number, burst: number, now: number) {
  const canvas = summonCanvasRef.value
  if (!canvas || !initGl(canvas) || !glCtx || !glProg) return
  const dpr = Math.min(window.devicePixelRatio || 1, 1.5)
  const w = Math.floor(window.innerWidth * dpr)
  const h = Math.floor(window.innerHeight * dpr)
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h }
  glCtx.viewport(0, 0, w, h)
  glCtx.clearColor(0, 0, 0, 0)
  glCtx.clear(glCtx.COLOR_BUFFER_BIT)
  glCtx.useProgram(glProg)
  glCtx.uniform2f(glUniforms.res, w, h)
  glCtx.uniform2f(glUniforms.center, cx * dpr, cy * dpr)
  glCtx.uniform1f(glUniforms.time, now * 0.001)
  glCtx.uniform1f(glUniforms.prog, prog)
  glCtx.uniform1f(glUniforms.burst, burst)
  glCtx.drawArrays(glCtx.TRIANGLE_STRIP, 0, 4)
}

function playBurst(cx: number, cy: number) {
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
  summonCanvasActive.value = true
  const t0 = performance.now()
  const step = (now: number) => {
    const b = Math.min(1, (now - t0) / 420)
    drawOrbFrame(cx, cy, 1, b, now)
    if (b < 1) {
      glRaf = requestAnimationFrame(step)
    } else {
      glRaf = 0
      summonCanvasActive.value = false
    }
  }
  cancelAnimationFrame(glRaf)
  glRaf = requestAnimationFrame(step)
}

function summonAt(x: number, y: number, openPanel = true) {
  clearTimeout(stowTimer)
  clearTimeout(auraTimer)
  stowed.value = false
  pos.x = Math.min(Math.max(16, x - 24), window.innerWidth - 64)
  pos.y = Math.min(Math.max(64, y - 24), window.innerHeight - 64)
  savePos()
  auraActive.value = true
  auraProgress.value = 1
  playBurst(pos.x + 24, pos.y + 24)
  if (openPanel) {
    anchorDrawer()
    drawerOpen.value = true
  }
  auraTimer = window.setTimeout(() => {
    auraActive.value = false
    auraProgress.value = 0
  }, 1600)
}

function closeDrawer() {
  drawerOpen.value = false
  clearTimeout(stowTimer)
  stowTimer = window.setTimeout(() => {
    if (!drawerOpen.value) stowed.value = true
  }, 6500)
}

function stowNow() {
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
    pos.x = Math.min(Math.max(16, origX + dx), window.innerWidth - 64)
    pos.y = Math.min(Math.max(64, origY + dy), window.innerHeight - 64)
    if (drawerOpen.value) anchorDrawer()
  }
  const onUp = () => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
    savePos()
    if (!moved) {
      if (drawerOpen.value) closeDrawer()
      else {
        anchorDrawer()
        drawerOpen.value = true
      }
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
  const onMove = (ev: PointerEvent) => {
    drawerPos.x = Math.min(Math.max(12, origX + ev.clientX - startX), window.innerWidth - 408)
    drawerPos.y = Math.min(Math.max(58, origY + ev.clientY - startY), window.innerHeight - 120)
  }
  const onUp = () => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
  }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

/* Long-press blank space anywhere to summon AI */
function isBlankTarget(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false
  if (target.closest('button, a, input, textarea, select, [contenteditable], .vxe-table, .n-modal, .n-dialog, .ai-drawer, .ai-fab, .n-menu')) {
    return false
  }
  return true
}

function cancelHold() {
  holding = false
  clearTimeout(holdDelayTimer)
  cancelAnimationFrame(holdRaf)
  if (!drawerOpen.value) {
    auraActive.value = false
    auraProgress.value = 0
    summonCanvasActive.value = false
  }
}

function onGlobalPointerDown(e: PointerEvent) {
  if (e.button !== 0 || !isBlankTarget(e.target)) return
  holdOrigin = { x: e.clientX, y: e.clientY }
  holding = true
  holdDelayTimer = window.setTimeout(() => {
    if (!holding) return
    holdStart = performance.now()
    auraActive.value = true
    summonCanvasActive.value = true
    const tick = (now: number) => {
      if (!holding) return
      const p = Math.min(1, (now - holdStart) / 380)
      auraProgress.value = p
      drawOrbFrame(holdOrigin.x, holdOrigin.y, p, 0, now)
      if (p >= 1) {
        holding = false
        summonAt(holdOrigin.x, holdOrigin.y, true)
      } else {
        holdRaf = requestAnimationFrame(tick)
      }
    }
    holdRaf = requestAnimationFrame(tick)
  }, 110)
}

function onGlobalPointerMove(e: PointerEvent) {
  if (!holding) return
  if (Math.hypot(e.clientX - holdOrigin.x, e.clientY - holdOrigin.y) > 10) {
    cancelHold()
  }
}

function onGlobalKeydown(e: KeyboardEvent) {
  if (e.altKey && e.key.toLowerCase() === 'a') {
    e.preventDefault()
    if (drawerOpen.value) closeDrawer()
    else summonAt(pos.x + 24, pos.y + 24, true)
  }
}

function onSummonEvent() {
  if (drawerOpen.value) closeDrawer()
  else summonAt(window.innerWidth - 68, window.innerHeight - 84, true)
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
  window.addEventListener('keydown', onGlobalKeydown)
  window.addEventListener('resize', clampOnResize)
  window.addEventListener('local-it:summon-ai', onSummonEvent)
})

onBeforeUnmount(() => {
  cancelHold()
  cancelAnimationFrame(glRaf)
  clearTimeout(stowTimer)
  clearTimeout(auraTimer)
  window.removeEventListener('pointerdown', onGlobalPointerDown)
  window.removeEventListener('pointermove', onGlobalPointerMove)
  window.removeEventListener('pointerup', cancelHold)
  window.removeEventListener('pointercancel', cancelHold)
  window.removeEventListener('keydown', onGlobalKeydown)
  window.removeEventListener('resize', clampOnResize)
  window.removeEventListener('local-it:summon-ai', onSummonEvent)
})
</script>

<style scoped>
/* Endfield Full-Viewport Tactical Signal Perimeter Scan */
.ai-screen-aura {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: var(--z-ai);
  opacity: 0;
  transition: opacity 220ms var(--ease-out);
}
.ai-screen-aura.active {
  opacity: calc(0.28 + var(--aura-p, 1) * 0.72);
}
.ai-screen-aura::before,
.ai-screen-aura::after {
  content: "";
  position: absolute;
  inset: 0;
  background: conic-gradient(
    from var(--siri-angle),
    #fffa00 0deg,
    rgba(255, 250, 0, 0.12) 70deg,
    #00e599 150deg,
    rgba(255, 255, 255, 0.16) 235deg,
    #fffa00 360deg
  );
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
          mask-composite: exclude;
  animation: siriSpin 3.0s linear infinite;
}
.ai-screen-aura::before {
  padding: 12px;
  filter: blur(10px);
  opacity: 0.55;
}
.ai-screen-aura::after {
  padding: 2px;
  opacity: 0.92;
}

.ai-summon-gl {
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100dvh;
  pointer-events: none;
  z-index: var(--z-ai);
}

/* Endfield Tactical Edge Micro-Beacon (Offset away from scrollbar gutter) */
.ai-edge-beacon {
  position: fixed;
  z-index: var(--z-ai);
  width: 24px;
  height: 46px;
  border: 1px solid var(--border-strong);
  background: #141518;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
  clip-path: polygon(0 0, calc(100% - 6px) 0, 100% 6px, 100% 100%, 6px 100%, 0 calc(100% - 6px));
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
  transition: transform 150ms var(--ease-out), border-color 150ms var(--ease-out);
}
.ai-edge-beacon:hover {
  transform: translateX(-3px);
  border-color: var(--ef-yellow);
}
.beacon-core {
  width: 4px;
  height: 20px;
  background: linear-gradient(180deg, #fffa00 0 65%, #00e599 65% 100%);
}

/* Draggable Endfield Chamfered Tactical Orb */
.ai-fab {
  position: fixed;
  z-index: var(--z-ai);
  width: 46px;
  height: 46px;
  border: 1px solid var(--ef-yellow);
  background: #141518;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: grab;
  clip-path: polygon(8px 0, 100% 0, 100% calc(100% - 8px), calc(100% - 8px) 100%, 0 100%, 0 8px);
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.42);
  padding: 0;
  user-select: none;
  touch-action: none;
  transition: transform 150ms var(--ease-out), border-color 150ms var(--ease-out);
}
.ai-fab:active { cursor: grabbing; transform: scale(0.94); }
.ai-fab:hover { transform: scale(1.05); }

.orb-sphere {
  width: 18px;
  height: 18px;
  background: var(--ef-yellow);
  transform: rotate(45deg);
  box-shadow: 0 0 12px rgba(255, 250, 0, 0.55);
  position: relative;
}
.orb-sphere::after {
  content: "";
  position: absolute;
  inset: 4px;
  background: #141518;
}

/* Floating Endfield Chat Drawer */
.ai-drawer {
  position: fixed;
  z-index: var(--z-ai);
  width: 404px;
  height: 510px;
  max-width: calc(100vw - 24px);
  max-height: calc(100dvh - 80px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-color: var(--border-strong);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.48);
}
.ai-drawer.aura-active {
  border-color: var(--ef-yellow);
}
.ai-top-bar {
  height: 3px;
  background: var(--ef-prism);
  flex-shrink: 0;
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
}
.ai-hd-sub {
  font-size: 10px;
  letter-spacing: 0.08em;
  color: var(--muted);
}
.ai-hd-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}
.ai-hd-btn {
  height: 24px;
  padding: 0 8px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 11.5px;
  cursor: pointer;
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
