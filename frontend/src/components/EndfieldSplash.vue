<template>
  <teleport to="body">
    <div
      v-if="visible"
      class="ef-splash"
      :class="{ leaving: stage === 'wipe' || stage === 'fade' }"
      role="status"
      aria-label="系统启动中"
      @click="skipNow"
    >
      <!-- Blurred Topographic & Grid Backdrop -->
      <div class="ef-splash-bg" aria-hidden="true" />
      <div class="ef-splash-grid" aria-hidden="true" />

      <!-- Top-Left Updating Status -->
      <div class="ef-splash-top mono">
        <span class="ef-blink-dot" />
        <span>INITIALIZING TERMINAL...</span>
      </div>

      <!-- Top-Right Skip Hint -->
      <div class="ef-splash-skip mono">CLICK / ANY KEY TO SKIP</div>

      <!-- Full-Height Far-Left Industrial Yellow Progress Bar -->
      <div class="ef-edge-rail" aria-hidden="true">
        <div class="ef-edge-fill" :style="{ transform: `scaleY(${progress / 100})` }" />
      </div>

      <!-- Center Stacked Brand Emblem -->
      <div class="ef-splash-center">
        <div class="ef-emblem-row">
          <img
            v-if="store.brand.logo_url"
            :src="store.brand.logo_url"
            alt="Logo"
            class="ef-emblem-img"
          />
          <div v-else class="ef-emblem-box mono">IT</div>
          <div class="ef-emblem-titles">
            <div class="ef-emblem-en mono">ENDFIELD // ASSET PROTOCOL</div>
            <div class="ef-emblem-cn">{{ store.brand.site_name || 'local-it' }}</div>
          </div>
        </div>

        <div class="ef-splash-rule" />

        <div class="ef-splash-subrow mono">
          <svg width="11" height="10" viewBox="0 0 12 10" fill="#fffa00" aria-hidden="true">
            <polygon points="6,0 12,10 0,10" />
          </svg>
          <span>ONSITE IT ASSET &amp; GMP COMPLIANCE TERMINAL</span>
          <span class="ef-prism-mini" aria-hidden="true" />
        </div>
      </div>

      <!-- Bottom-Left Bold Industrial Yellow Percentage Counter -->
      <div class="ef-splash-pct mono tnum">
        <span class="ef-pct-tick" aria-hidden="true" />
        <span class="ef-pct-num">{{ progress }}%</span>
        <span class="ef-pct-lbl">LOADING DATA</span>
      </div>

      <!-- Full-Screen #FFFA00 Horizontal Shutter Wipe Curtain -->
      <div class="ef-yellow-curtain" :class="{ sweep: stage === 'wipe' || stage === 'fade' }" aria-hidden="true" />
    </div>
  </teleport>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const visible = ref(false)
const progress = ref(0)
const stage = ref<'load' | 'wipe' | 'fade'>('load')

let raf = 0
let wipeTimer = 0
let doneTimer = 0

function cleanupTimers() {
  cancelAnimationFrame(raf)
  clearTimeout(wipeTimer)
  clearTimeout(doneTimer)
}

function skipNow() {
  cleanupTimers()
  visible.value = false
}

function playSplash() {
  cleanupTimers()
  visible.value = true
  progress.value = 0
  stage.value = 'load'

  const start = performance.now()
  const loadDuration = 1050

  const step = (now: number) => {
    const t = Math.min(1, (now - start) / loadDuration)
    const eased = 1 - Math.pow(1 - t, 3)
    progress.value = Math.min(100, Math.round(eased * 100))
    if (t < 1) {
      raf = requestAnimationFrame(step)
    } else {
      progress.value = 100
      stage.value = 'wipe'
      wipeTimer = window.setTimeout(() => {
        stage.value = 'fade'
      }, 460)
      doneTimer = window.setTimeout(() => {
        visible.value = false
      }, 980)
    }
  }
  raf = requestAnimationFrame(step)
}

function onKeySkip() {
  if (visible.value) skipNow()
}

function onReplay() {
  playSplash()
}

onMounted(() => {
  window.addEventListener('keydown', onKeySkip)
  window.addEventListener('local-it:replay-splash', onReplay)
  playSplash()
})

onBeforeUnmount(() => {
  cleanupTimers()
  window.removeEventListener('keydown', onKeySkip)
  window.removeEventListener('local-it:replay-splash', onReplay)
})
</script>

<style scoped>
.ef-splash {
  position: fixed;
  inset: 0;
  z-index: 200;
  background: #141414;
  color: #ffffff;
  overflow: hidden;
  cursor: pointer;
  user-select: none;
  transition: opacity 420ms cubic-bezier(0.22, 1, 0.36, 1);
}
.ef-splash.leaving {
  pointer-events: none;
}
.ef-splash.leaving:has(.ef-yellow-curtain.sweep) {
  animation: splashFadeOut 460ms ease-out 440ms forwards;
}
@keyframes splashFadeOut {
  to { opacity: 0; }
}

.ef-splash-bg {
  position: absolute;
  inset: -12px;
  background: url('/static/v2/art/endfield-topo-bg.jpg') center / cover no-repeat;
  filter: blur(2px) brightness(1.25) contrast(1.15);
  opacity: 0.92;
}
.ef-splash-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(to right, rgba(255, 255, 255, 0.04) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255, 255, 255, 0.04) 1px, transparent 1px);
  background-size: 64px 64px;
}

.ef-splash-top {
  position: absolute;
  top: 22px;
  left: 28px;
  z-index: 3;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11px;
  letter-spacing: 0.12em;
  color: rgba(255, 255, 255, 0.65);
}
.ef-blink-dot {
  width: 6px;
  height: 6px;
  background: #fffa00;
}

.ef-splash-skip {
  position: absolute;
  top: 22px;
  right: 28px;
  z-index: 3;
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: rgba(255, 255, 255, 0.36);
}

/* Far-Left Full-Height Industrial Yellow Progress Rail */
.ef-edge-rail {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 5px;
  background: rgba(255, 255, 255, 0.08);
  z-index: 4;
}
.ef-edge-fill {
  width: 100%;
  height: 100%;
  background: #fffa00;
  transform-origin: bottom;
  transition: transform 80ms linear;
}

.ef-splash-center {
  position: absolute;
  inset: 0;
  z-index: 3;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 24px;
}
.ef-emblem-row {
  display: flex;
  align-items: center;
  gap: 16px;
}
.ef-emblem-box {
  width: 54px;
  height: 54px;
  background: #fffa00;
  color: #141414;
  font-size: 22px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
  clip-path: polygon(0 0, calc(100% - 12px) 0, 100% 12px, 100% 100%, 12px 100%, 0 calc(100% - 12px));
}
.ef-emblem-img {
  width: 54px;
  height: 54px;
  object-fit: cover;
}
.ef-emblem-en {
  font-size: 11px;
  letter-spacing: 0.18em;
  color: rgba(255, 255, 255, 0.55);
}
.ef-emblem-cn {
  font-size: 32px;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: #ffffff;
  line-height: 1.15;
}

.ef-splash-rule {
  width: min(440px, 78vw);
  height: 1px;
  margin: 18px 0 14px;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.35), transparent);
}
.ef-splash-subrow {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 11px;
  letter-spacing: 0.16em;
  color: rgba(255, 255, 255, 0.72);
}
.ef-prism-mini {
  width: 24px;
  height: 4px;
  background: linear-gradient(90deg, #ff1aac 0 33%, #00ffa2 33% 66%, #fffa00 66% 100%);
}

/* Bottom-Left Bold #FFFA00 Counter */
.ef-splash-pct {
  position: absolute;
  left: 26px;
  bottom: 24px;
  z-index: 4;
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.ef-pct-tick {
  width: 3px;
  height: 22px;
  background: #fffa00;
  align-self: center;
}
.ef-pct-num {
  font-size: 36px;
  font-weight: 800;
  color: #fffa00;
  line-height: 1;
  letter-spacing: -0.03em;
}
.ef-pct-lbl {
  font-size: 11px;
  letter-spacing: 0.14em;
  color: rgba(255, 255, 255, 0.48);
}

/* Full-Screen #FFFA00 Horizontal Shutter Wipe Curtain */
.ef-yellow-curtain {
  position: absolute;
  inset: 0;
  z-index: 10;
  background: #fffa00;
  transform: scaleX(0);
  transform-origin: left;
  pointer-events: none;
}
.ef-yellow-curtain.sweep {
  animation: efCurtainSweep 520ms cubic-bezier(0.85, 0, 0.25, 1) forwards;
}
@keyframes efCurtainSweep {
  0% { transform: scaleX(0); transform-origin: left; }
  52% { transform: scaleX(1); transform-origin: left; }
  53% { transform: scaleX(1); transform-origin: right; }
  100% { transform: scaleX(0); transform-origin: right; }
}
</style>
