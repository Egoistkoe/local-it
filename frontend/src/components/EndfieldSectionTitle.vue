<template>
  <header class="ef-sec-head">
    <div class="ef-sec-left">
      <div class="ef-micro-row">
        <span class="ef-micro-en mono">LOCAL-IT // {{ code || 'PROTOCOL' }}</span>
        <span class="ef-prism-bar" aria-hidden="true" />
      </div>
      <div class="ef-slug-row">
        <span class="ef-arrow-block" :class="{ settled }">
          <svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
            <path d="M4 4l8 8M12 5v7H5" />
          </svg>
        </span>
        <span class="ef-slug-en mono">{{ slug }}</span>
        <span v-if="subtitle" class="ef-slug-sep" aria-hidden="true">//</span>
        <span v-if="subtitle" class="ef-slug-sub">{{ subtitle }}</span>
      </div>
      <h2 class="ef-sec-title">{{ title }}</h2>
    </div>
    <div v-if="$slots.right" class="ef-sec-right">
      <slot name="right" />
    </div>
  </header>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

defineProps<{
  title: string
  slug: string
  code?: string
  subtitle?: string
}>()

const settled = ref(false)
onMounted(() => {
  requestAnimationFrame(() => {
    settled.value = true
  })
})
</script>

<style scoped>
.ef-sec-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 14px;
  padding-bottom: 14px;
  margin-bottom: 18px;
  border-bottom: 1px solid var(--border);
  position: relative;
}
.ef-sec-head::after {
  content: "";
  position: absolute;
  left: 0;
  bottom: -1px;
  width: 64px;
  height: 2px;
  background: var(--ef-yellow);
}

.ef-micro-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
}
.ef-micro-en {
  font-size: 10px;
  letter-spacing: 0.16em;
  color: var(--muted);
}

.ef-slug-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 10px;
  margin-bottom: 6px;
}

.ef-arrow-block {
  width: 44px;
  height: 20px;
  background: var(--ef-block-bg);
  color: var(--ef-block-ink);
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  padding-right: 6px;
  transform: translateX(-10px);
  opacity: 0;
  transition: transform 280ms var(--ease-out), opacity 220ms var(--ease-out);
}
.ef-arrow-block svg {
  transform: rotate(-45deg);
  transition: transform 220ms var(--ease-out) 160ms;
}
.ef-arrow-block.settled {
  transform: translateX(0);
  opacity: 1;
}
.ef-arrow-block.settled svg {
  transform: rotate(0deg);
}

.ef-slug-en {
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--ink);
}
.ef-slug-sep {
  color: var(--muted);
  font-size: 12px;
}
.ef-slug-sub {
  font-size: 12px;
  color: var(--text-2);
}

.ef-sec-title {
  margin: 0;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: -0.02em;
  line-height: 1.2;
}
</style>
