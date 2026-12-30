<template>
  <n-drawer :show="show" :width="440" placement="right" @update:show="$emit('update:show', $event)">
    <div v-if="asset" class="ef-drawer-shell">
      <div class="ef-drawer-prism" />
      <header class="ef-drawer-head ef-stripes">
        <div>
          <div class="ef-drawer-eyebrow mono">
            <span class="ef-sq" />
            ANCHOR // {{ asset.match_by === 'serial_number' ? 'SN FALLBACK MATCH' : 'ASSET TAG MATCH' }}
          </div>
          <h3 class="ef-drawer-title">关联主资产速览</h3>
        </div>
        <button type="button" class="ef-drawer-close" @click="$emit('update:show', false)">×</button>
      </header>

      <div class="ef-drawer-body">
        <div class="anchor-banner">
          <span class="anchor-tag mono">{{ asset.asset_tag }}</span>
          <span class="anchor-mode">
            {{ asset.match_by === 'serial_number' ? 'SN 码兜底锚定' : '固资号精准锚定' }}
          </span>
        </div>

        <dl class="anchor-kv">
          <div class="kv-row">
            <dt>资产名称</dt>
            <dd>{{ asset.name || '—' }}</dd>
          </div>
          <div class="kv-row">
            <dt>序列号 (SN)</dt>
            <dd class="mono">{{ asset.serial_number || '—' }}</dd>
          </div>
          <div class="kv-row">
            <dt>品牌 / 型号</dt>
            <dd>{{ [asset.brand, asset.model].filter(Boolean).join(' ') || '—' }}</dd>
          </div>
          <div class="kv-row">
            <dt>设备分类</dt>
            <dd>{{ asset.category || '—' }}</dd>
          </div>
          <div class="kv-row">
            <dt>当前状态</dt>
            <dd><b>{{ asset.status || '—' }}</b></dd>
          </div>
          <div class="kv-row">
            <dt>领用 / 借用人</dt>
            <dd>{{ asset.employee_name || '—' }}</dd>
          </div>
          <div class="kv-row">
            <dt>所属部门</dt>
            <dd>{{ asset.department || '—' }}</dd>
          </div>
          <div class="kv-row">
            <dt>存放位置</dt>
            <dd>{{ asset.location || '—' }}</dd>
          </div>
        </dl>
      </div>

      <footer class="ef-drawer-foot">
        <button type="button" class="ef-btn-ghost" @click="$emit('update:show', false)">关闭</button>
        <button type="button" class="ef-btn-primary" @click="goToMasterAsset">前往资产台账定位</button>
      </footer>
    </div>
  </n-drawer>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import { NDrawer } from 'naive-ui'

const props = defineProps<{
  show: boolean
  asset: Record<string, any> | null
}>()

const emit = defineEmits<{ (e: 'update:show', v: boolean): void }>()
const router = useRouter()

function goToMasterAsset() {
  if (!props.asset?.asset_tag) return
  emit('update:show', false)
  router.push({ path: '/assets', query: { q: props.asset.asset_tag } })
}
</script>

<style scoped>
.ef-drawer-shell {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--panel);
  color: var(--text);
  border-left: 1px solid var(--border-strong);
}
.ef-drawer-prism {
  height: 3px;
  background: var(--ef-prism);
}
.ef-drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  border-bottom: 1px solid var(--border);
}
.ef-drawer-eyebrow {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 10.5px;
  letter-spacing: 0.08em;
  color: var(--muted);
}
.ef-sq {
  width: 6px;
  height: 6px;
  background: var(--ef-yellow);
  display: inline-block;
}
.ef-drawer-title {
  margin: 3px 0 0;
  font-size: 17px;
  font-weight: 800;
  color: var(--ink);
}
.ef-drawer-close {
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  width: 28px;
  height: 28px;
  cursor: pointer;
}
.ef-drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.anchor-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border: 1px solid var(--accent-border);
  background: var(--accent-soft);
}
.anchor-tag {
  font-size: 15px;
  font-weight: 800;
  color: var(--ink);
}
.anchor-mode {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 7px;
  background: var(--panel);
  border: 1px solid var(--border-strong);
  color: var(--ink);
}
.anchor-kv {
  margin: 0;
  display: flex;
  flex-direction: column;
  border-top: 1px solid var(--border);
}
.kv-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 10px 2px;
  border-bottom: 1px solid var(--border);
  font-size: 13px;
}
.kv-row dt {
  color: var(--muted);
  font-weight: 600;
  flex-shrink: 0;
}
.kv-row dd {
  margin: 0;
  color: var(--ink);
  text-align: right;
}
.ef-drawer-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 20px;
  border-top: 1px solid var(--border);
  background: var(--bg-subtle);
}
.ef-btn-ghost {
  height: 32px;
  padding: 0 14px;
  border: 1px solid var(--border-strong);
  background: transparent;
  color: var(--text);
  font-size: 12.5px;
  cursor: pointer;
}
.ef-btn-primary {
  height: 32px;
  padding: 0 18px;
  border: 1px solid var(--accent);
  background: var(--accent);
  color: var(--accent-ink);
  font-size: 12.5px;
  font-weight: 800;
  cursor: pointer;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 0 100%);
}
</style>
