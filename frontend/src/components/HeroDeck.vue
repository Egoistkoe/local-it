<template>
  <header class="exec-header">
    <div class="exec-left">
      <div class="exec-kicker mono">
        <span class="status-dot" aria-hidden="true" />
        <span>SYSTEM ONLINE</span>
        <span class="sep" aria-hidden="true">·</span>
        <span class="tnum">{{ clock }}</span>
      </div>
      <h2 class="exec-title">{{ title }}</h2>
    </div>
    <p v-if="subtitle" class="exec-sub">{{ subtitle }}</p>
  </header>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

defineProps<{ title: string; subtitle?: string }>()

const clock = ref('--:--:--')
let timer = 0

function updateClock() {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  clock.value = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

onMounted(() => {
  updateClock()
  timer = window.setInterval(updateClock, 1000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.exec-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding-bottom: 16px;
  margin-bottom: 18px;
  border-bottom: 1px solid var(--border);
}
.exec-kicker {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11px;
  letter-spacing: 0.06em;
  color: var(--muted);
  margin-bottom: 6px;
}
.sep {
  opacity: 0.45;
}
.exec-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.25;
}
.exec-sub {
  margin: 0;
  font-size: 12.5px;
  color: var(--text-2);
}
</style>
