<template>
  <canvas ref="canvasRef" class="fx-shader-canvas login-shader" aria-hidden="true" />
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const canvasRef = ref<HTMLCanvasElement | null>(null)
let raf = 0
const mouse = { x: 0.5, y: 0.5, tx: 0.5, ty: 0.5 }

const VS = `
attribute vec2 a_pos;
varying vec2 v_uv;
void main() {
  v_uv = a_pos * 0.5 + 0.5;
  gl_Position = vec4(a_pos, 0.0, 1.0);
}`

/* Monochrome Architectural Silk & Subtle Cobalt Topography (Zero Purple Slop) */
const FS = `
precision mediump float;
varying vec2 v_uv;
uniform float u_time;
uniform vec2 u_res;
uniform vec2 u_mouse;
uniform float u_light;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
float noise(vec2 p) {
  vec2 i = floor(p); vec2 f = fract(p); vec2 u = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1.0,0.0)), u.x),
             mix(hash(i+vec2(0.0,1.0)), hash(i+vec2(1.0,1.0)), u.x), u.y);
}
float fbm(vec2 p) {
  float v = 0.0; float a = 0.5; mat2 r = mat2(0.8, 0.6, -0.6, 0.8);
  for (int i = 0; i < 4; i++) { v += a * noise(p); p = r * p * 2.02; a *= 0.5; }
  return v;
}
void main() {
  vec2 aspect = vec2(u_res.x / max(u_res.y, 1.0), 1.0);
  vec2 p = (v_uv - 0.5) * aspect;
  vec2 m = (u_mouse - 0.5) * aspect * 0.25;
  float t = u_time * 0.11;
  vec2 q = vec2(fbm(p*1.4 + vec2(t, -t*0.5)), fbm(p*1.4 + vec2(-t*0.4, t*0.6)));
  float silk = fbm(p*1.9 + q*1.2 - m + vec2(0.0, t*0.3));
  float contour = smoothstep(0.955, 0.992, abs(sin(silk * 20.0)));

  vec3 colDark = mix(vec3(0.035, 0.035, 0.043), vec3(0.075, 0.095, 0.145), smoothstep(0.28, 0.82, silk));
  colDark += vec3(0.23, 0.51, 0.96) * contour * 0.065;

  vec3 colLight = mix(vec3(0.972, 0.980, 0.988), vec3(0.922, 0.945, 0.976), smoothstep(0.25, 0.82, silk));
  colLight -= vec3(0.05, 0.09, 0.16) * contour * 0.055;

  vec3 col = mix(colDark, colLight, u_light);
  float dMouse = length(p - (u_mouse - 0.5) * aspect);
  col += vec3(0.23, 0.51, 0.96) * exp(-dMouse * 3.8) * (u_light > 0.5 ? 0.035 : 0.08);
  col += (hash(v_uv * u_res + fract(u_time)) - 0.5) * 0.012;
  gl_FragColor = vec4(col, 1.0);
}`

function onMove(e: PointerEvent) {
  mouse.tx = e.clientX / Math.max(window.innerWidth, 1)
  mouse.ty = e.clientY / Math.max(window.innerHeight, 1)
}

function stop() {
  if (raf) { cancelAnimationFrame(raf); raf = 0 }
}

function start() {
  stop()
  if (document.hidden || !canvasRef.value) return
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
  const canvas = canvasRef.value
  const gl = canvas.getContext('webgl', { alpha: false, antialias: false, powerPreference: 'low-power' })
  if (!gl) return
  const compile = (type: number, src: string) => {
    const s = gl.createShader(type)!
    gl.shaderSource(s, src); gl.compileShader(s)
    return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null
  }
  const vs = compile(gl.VERTEX_SHADER, VS)
  const fs = compile(gl.FRAGMENT_SHADER, FS)
  if (!vs || !fs) return
  const prog = gl.createProgram()!
  gl.attachShader(prog, vs); gl.attachShader(prog, fs); gl.linkProgram(prog)
  const buf = gl.createBuffer()
  gl.bindBuffer(gl.ARRAY_BUFFER, buf)
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)
  const loc = gl.getAttribLocation(prog, 'a_pos')
  gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0)

  const uTime = gl.getUniformLocation(prog, 'u_time')
  const uRes = gl.getUniformLocation(prog, 'u_res')
  const uMouse = gl.getUniformLocation(prog, 'u_mouse')
  const uLight = gl.getUniformLocation(prog, 'u_light')
  const t0 = performance.now()

  const loop = (now: number) => {
    if (document.hidden) { raf = 0; return }
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5)
    const w = Math.max(1, Math.floor(window.innerWidth * dpr * 0.7))
    const h = Math.max(1, Math.floor(window.innerHeight * dpr * 0.7))
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h }
    mouse.x += (mouse.tx - mouse.x) * 0.05
    mouse.y += (mouse.ty - mouse.y) * 0.05
    gl.viewport(0, 0, w, h)
    gl.useProgram(prog)
    gl.uniform1f(uTime, (now - t0) * 0.001)
    gl.uniform2f(uRes, w, h)
    gl.uniform2f(uMouse, mouse.x, 1 - mouse.y)
    gl.uniform1f(uLight, store.theme === 'light' ? 1.0 : 0.0)
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
    raf = requestAnimationFrame(loop)
  }
  raf = requestAnimationFrame(loop)
}

function onVisibility() {
  if (document.hidden) stop()
  else start()
}

onMounted(() => {
  window.addEventListener('pointermove', onMove, { passive: true })
  document.addEventListener('visibilitychange', onVisibility)
  start()
})
onBeforeUnmount(() => {
  window.removeEventListener('pointermove', onMove)
  document.removeEventListener('visibilitychange', onVisibility)
  stop()
})
</script>

<style scoped>
.login-shader {
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: var(--z-base);
  pointer-events: none;
}
</style>
