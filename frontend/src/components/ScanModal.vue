<template>
  <n-modal
    :show="scannerState.open"
    preset="card"
    class="ef-cmd-modal ef-scan-modal"
    :bordered="true"
    :style="{ width: 'min(440px, 94vw)' }"
    :closable="false"
    @update:show="onShowUpdate"
  >
    <div class="scan-hd">
      <div>
        <div class="scan-eyebrow mono"><span class="scan-sq" />SCANNER // TERMINAL INPUT</div>
        <h3 class="scan-title">{{ scannerState.title }}</h3>
      </div>
      <button type="button" class="scan-close" aria-label="关闭扫码窗" @click="cancel">×</button>
    </div>

    <!-- Live Camera Viewfinder (Auto-available on HTTPS / localhost / Capacitor WebView) -->
    <div v-if="cameraActive" class="camera-box">
      <video ref="videoRef" class="camera-video" playsinline muted autoplay />
      <div class="camera-reticle" aria-hidden="true">
        <span class="c-tl" />
        <span class="c-tr" />
        <span class="c-bl" />
        <span class="c-br" />
        <span class="scan-laser" />
      </div>
      <button type="button" class="cam-stop-btn mono" @click="stopCamera">停止摄像头</button>
    </div>

    <!-- Rapid Barcode Gun / Manual Entry Form -->
    <form class="scan-form" @submit.prevent="submitCode">
      <label for="ef-scan-input" class="scan-lbl">固资号 / 序列号 (SN)</label>
      <div class="scan-input-row">
        <n-input
          ref="inputRef"
          :input-props="{
            id: 'ef-scan-input',
            autocorrect: 'off',
            autocapitalize: 'none',
            spellcheck: 'false',
            enterkeyhint: 'search',
          }"
          v-model:value="draft"
          size="medium"
          clearable
          :placeholder="scannerState.placeholder"
          @keydown.enter="onEnterKey"
        />
        <button type="submit" class="scan-go-btn">确认</button>
      </div>
    </form>

    <div class="scan-cam-bar">
      <button
        v-if="!cameraActive"
        type="button"
        class="cam-start-btn"
        :disabled="!canTryCamera"
        @click="startCamera"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
          <path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2" />
          <path d="M7 12h10" />
        </svg>
        <span>{{ canTryCamera ? '启动摄像头实时扫码' : '摄像头扫码需 HTTPS 或原生 App' }}</span>
      </button>
      <p v-if="cameraErr" class="scan-err">{{ cameraErr }}</p>
      <p v-else class="scan-tip">
        {{ scannerState.hint || '支持蓝牙/USB 扫码枪直接扫入并自动提交；后续打包 Capacitor App 后将自动调用原生摄像头极速扫码。' }}
      </p>
    </div>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { NInput, NModal } from 'naive-ui'
import { resolveScan, scannerState } from '@/composables/useScanner'

const draft = ref('')
const inputRef = ref<any>(null)
const videoRef = ref<HTMLVideoElement | null>(null)
const cameraActive = ref(false)
const cameraErr = ref('')

let stream: MediaStream | null = null
let rafId = 0
let detector: any = null

const canTryCamera = computed(() => {
  if (typeof window === 'undefined') return false
  return Boolean(window.isSecureContext && navigator.mediaDevices?.getUserMedia && 'BarcodeDetector' in window)
})

function stopCamera() {
  if (rafId) {
    cancelAnimationFrame(rafId)
    rafId = 0
  }
  if (stream) {
    stream.getTracks().forEach((t) => t.stop())
    stream = null
  }
  cameraActive.value = false
}

async function startCamera() {
  cameraErr.value = ''
  if (!canTryCamera.value) {
    cameraErr.value = '当前为内网 HTTP 环境或浏览器未支持 BarcodeDetector，请使用蓝牙扫码枪、手动输入，或通过 Capacitor 打包原生 App 启用摄像头。'
    return
  }
  try {
    const DetectorCtor = (window as any).BarcodeDetector
    detector = new DetectorCtor({
      formats: ['qr_code', 'code_128', 'code_39', 'ean_13', 'ean_8', 'data_matrix'],
    })
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: 'environment' } },
      audio: false,
    })
    cameraActive.value = true
    await nextTick()
    if (videoRef.value) {
      videoRef.value.srcObject = stream
      await videoRef.value.play()
    }
    const tick = async () => {
      if (!cameraActive.value || !videoRef.value || !detector) return
      try {
        if (videoRef.value.readyState >= 2) {
          const codes = await detector.detect(videoRef.value)
          const raw = codes?.[0]?.rawValue
          if (raw && String(raw).trim()) {
            stopCamera()
            resolveScan(String(raw).trim())
            return
          }
        }
      } catch {
        // ignore transient frame error
      }
      rafId = requestAnimationFrame(tick)
    }
    rafId = requestAnimationFrame(tick)
  } catch (e: any) {
    stopCamera()
    cameraErr.value = e?.message || '无法启动摄像头，请检查权限设置'
  }
}

function submitCode() {
  const val = draft.value.trim()
  if (!val) return
  stopCamera()
  resolveScan(val)
}

function onEnterKey(e: KeyboardEvent) {
  if (e.isComposing || (e as any).keyCode === 229) return
  e.preventDefault()
  submitCode()
}

function cancel() {
  stopCamera()
  resolveScan(null)
}

function onShowUpdate(v: boolean) {
  if (!v) cancel()
}

watch(
  () => scannerState.open,
  (open) => {
    if (open) {
      draft.value = ''
      cameraErr.value = ''
      nextTick(() => inputRef.value?.focus?.())
    } else {
      stopCamera()
    }
  }
)

onBeforeUnmount(stopCamera)
</script>

<style scoped>
.scan-hd {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.scan-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: var(--muted);
}
.scan-sq {
  width: 6px;
  height: 6px;
  background: var(--ef-yellow);
  display: inline-block;
}
.scan-title {
  margin: 4px 0 0;
  font-size: 16px;
  font-weight: 800;
  color: var(--ink);
}
.scan-close {
  width: 36px;
  height: 36px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 18px;
  cursor: pointer;
  flex-shrink: 0;
}

.camera-box {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  background: #0a0b0e;
  border: 1px solid var(--border-strong);
  overflow: hidden;
  margin-bottom: 14px;
}
.camera-video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.camera-reticle {
  position: absolute;
  inset: 18%;
  pointer-events: none;
}
.camera-reticle span {
  position: absolute;
  width: 18px;
  height: 18px;
  border-color: var(--ef-yellow);
  border-style: solid;
  border-width: 0;
}
.c-tl { top: 0; left: 0; border-top-width: 2.5px; border-left-width: 2.5px; }
.c-tr { top: 0; right: 0; border-top-width: 2.5px; border-right-width: 2.5px; }
.c-bl { bottom: 0; left: 0; border-bottom-width: 2.5px; border-left-width: 2.5px; }
.c-br { bottom: 0; right: 0; border-bottom-width: 2.5px; border-right-width: 2.5px; }
.scan-laser {
  left: 4px;
  right: 4px;
  top: 50%;
  width: auto !important;
  height: 2px !important;
  border: none !important;
  background: var(--ef-yellow);
  box-shadow: 0 0 10px var(--ef-yellow);
}
.cam-stop-btn {
  position: absolute;
  right: 10px;
  bottom: 10px;
  height: 32px;
  padding: 0 10px;
  border: 1px solid rgba(255, 255, 255, 0.3);
  background: rgba(14, 15, 18, 0.85);
  color: #fff;
  font-size: 11px;
  cursor: pointer;
}

.scan-form {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.scan-lbl {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-2);
}
.scan-input-row {
  display: flex;
  gap: 8px;
  align-items: stretch;
}
.scan-input-row > :first-child {
  flex: 1;
  min-width: 0;
}
.scan-go-btn {
  min-width: 72px;
  min-height: 38px;
  padding: 0 16px;
  border: 1px solid var(--ef-yellow);
  background: var(--ef-yellow);
  color: #141414;
  font-size: 13px;
  font-weight: 800;
  cursor: pointer;
  flex-shrink: 0;
}

.scan-cam-bar {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cam-start-btn {
  width: 100%;
  min-height: 40px;
  padding: 0 14px;
  border: 1px solid var(--border-strong);
  background: var(--bg-subtle);
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  cursor: pointer;
}
.cam-start-btn:disabled {
  opacity: 0.62;
  cursor: not-allowed;
}
.scan-tip {
  margin: 0;
  font-size: 11.5px;
  color: var(--muted);
  line-height: 1.5;
}
.scan-err {
  margin: 0;
  font-size: 11.5px;
  color: var(--danger);
  line-height: 1.5;
}
</style>
