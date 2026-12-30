<template>
  <div>
    <ExcelLedgerGrid
      :rows="flatRows"
      :columns="columns"
      :total="total"
      :loading="loading"
      :can-write="store.canWrite"
      :is-admin="store.isAdmin"
      @search="(q) => { query = q; load() }"
      @refresh="load"
      @create="openCreate"
      @cell-save="onCellSave"
      @batch-delete="onBatchDelete"
    >
      <template #actions="{ row }">
        <n-button
          v-if="row.linked_asset"
          size="tiny"
          :type="row.linked_asset.match_by === 'serial_number' ? 'info' : 'success'"
          secondary
          @click="openAnchor(row.linked_asset)"
        >
          {{ row.linked_asset.match_by === 'serial_number' ? 'SN锚定' : '已锚定' }}
        </n-button>
        <span v-else class="unlinked-hint">未关联</span>
      </template>
    </ExcelLedgerGrid>

    <!-- Endfield Weak-Anchor Create Dynamic Ledger Record Drawer -->
    <n-drawer v-model:show="showCreate" :width="480" placement="right">
      <div class="ef-drawer-shell">
        <div class="ef-drawer-prism" />
        <header class="ef-drawer-head ef-stripes">
          <div>
            <div class="ef-drawer-eyebrow mono">
              <span class="ef-sq" />
              LEDGER // WEAK ANCHOR
            </div>
            <h3 class="ef-drawer-title">新增台账记录</h3>
          </div>
          <button type="button" class="ef-drawer-close" @click="showCreate = false">×</button>
        </header>

        <form id="create-dyn-form" class="ef-drawer-body" @submit.prevent="submitCreate">
          <div class="ef-cell">
            <label class="ef-lbl">编号 / 固资号（支持搜总资产固资号 / SN，也可手输）<span class="req-star">*</span></label>
            <n-select
              :value="dynForm.asset_tag || null"
              size="small"
              filterable
              remote
              tag
              clearable
              :loading="anchorSearching"
              :options="anchorOptions"
              placeholder="搜索总资产固资号 / SN / 名称，或直接输入编号..."
              @search="searchAnchorAssets"
              @focus="() => { if (!anchorPool.length) searchAnchorAssets('') }"
              @update:value="(v) => { dynForm.asset_tag = v == null ? '' : String(v) }"
            />
            <div v-if="pickedAnchor" class="anchor-hit mono">
              已锚定主资产：<b>{{ pickedAnchor.name || pickedAnchor.model }}</b> · SN: {{ pickedAnchor.serial_number || '—' }} · [{{ pickedAnchor.status }}]
            </div>
            <div v-else-if="dynForm.asset_tag" class="anchor-miss">
              未匹配到总资产，将以弱锚定独立入账（后续总资产补录后自动关联）
            </div>
          </div>

          <div v-for="c in customCols" :key="c.key" class="ef-cell">
            <label class="ef-lbl">{{ c.label }}</label>
            <n-select
              v-if="c.field_type === 'select' && Array.isArray(c.options) && c.options.length"
              :value="dynForm.custom_fields[c.field_key] || null"
              :options="c.options.map((o: string) => ({ label: o, value: o }))"
              filterable
              tag
              clearable
              size="small"
              :placeholder="`选择或输入${c.label}`"
              @update:value="(v) => { dynForm.custom_fields[c.field_key] = v == null ? '' : String(v) }"
            />
            <n-input
              v-else
              size="small"
              :value="dynForm.custom_fields[c.field_key] || ''"
              :placeholder="`输入${c.label}`"
              @update:value="(v) => { dynForm.custom_fields[c.field_key] = v }"
            />
          </div>
        </form>

        <footer class="ef-drawer-foot">
          <button type="button" class="ef-btn-ghost" @click="showCreate = false">取消</button>
          <button type="submit" form="create-dyn-form" class="ef-btn-primary" :disabled="submitting">
            {{ submitting ? '保存中...' : '确认新增' }}
          </button>
        </footer>
      </div>
    </n-drawer>

    <AssetAnchorDrawer v-model:show="showAnchor" :asset="activeAnchor" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { NButton, NDrawer, NInput, NSelect, useMessage } from 'naive-ui'
import ExcelLedgerGrid, { type GridColumn } from '@/components/ExcelLedgerGrid.vue'
import AssetAnchorDrawer from '@/components/AssetAnchorDrawer.vue'
import { api, jsonPost, jsonPut } from '@/api/client'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const store = useAppStore()
const msg = useMessage()

const modKey = computed(() => String(route.params.key || ''))
const rawItems = ref<any[]>([])
const layoutCols = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const query = ref('')

const showAnchor = ref(false)
const activeAnchor = ref<Record<string, any> | null>(null)
const showCreate = ref(false)
const submitting = ref(false)
const anchorPool = ref<any[]>([])
const anchorSearching = ref(false)
const dynForm = reactive<{ asset_tag: string; custom_fields: Record<string, string> }>({
  asset_tag: '',
  custom_fields: {},
})

const customCols = computed(() =>
  layoutCols.value.filter((c) => c.key !== 'asset_tag').map((c) => ({
    ...c,
    field_key: c.field_key || String(c.key || '').replace(/^cf:/, ''),
  }))
)

const anchorOptions = computed(() =>
  anchorPool.value.map((a) => {
    const parts = [a.asset_tag, a.serial_number ? `SN:${a.serial_number}` : '', a.name || a.model || '', `[${a.status || '在库'}]`].filter(Boolean)
    return { label: parts.join(' · '), value: a.asset_tag }
  })
)

const pickedAnchor = computed(() => {
  const t = String(dynForm.asset_tag || '').trim()
  if (!t) return null
  return anchorPool.value.find((a) => a.asset_tag === t || (a.serial_number && a.serial_number === t)) || null
})

async function searchAnchorAssets(kw = '') {
  anchorSearching.value = true
  try {
    const d = await api(`/api/assets?q=${encodeURIComponent(kw)}&page=1&page_size=50`)
    anchorPool.value = d.items || []
  } catch (_) {}
  finally { anchorSearching.value = false }
}

function openAnchor(asset: Record<string, any>) {
  activeAnchor.value = asset
  showAnchor.value = true
}

const columns = computed<GridColumn[]>(() => {
  const cols: GridColumn[] = [{ field: 'asset_tag', title: '编号 / 固资号', width: 155, fixed: 'left' }]
  for (const c of layoutCols.value) {
    if (c.key !== 'asset_tag' && c.visible !== false) {
      cols.push({
        field: c.field_key || String(c.key || '').replace(/^cf:/, ''),
        title: c.label,
        width: 145,
        options: c.field_type === 'select' && Array.isArray(c.options) && c.options.length ? c.options : undefined,
      })
    }
  }
  return cols
})

const flatRows = computed(() =>
  rawItems.value.map((r) => ({
    id: r.id,
    asset_tag: r.asset_tag,
    linked_asset: r.linked_asset || null,
    ...(r.custom_fields || {}),
  }))
)

async function load() {
  if (!modKey.value) return
  loading.value = true
  try {
    const [lay, rec] = await Promise.all([
      api(`/api/layouts/${modKey.value}`),
      api(`/api/ledgers/${modKey.value}/records?q=${encodeURIComponent(query.value)}&page=1&page_size=200`),
    ])
    layoutCols.value = Array.isArray(lay) ? lay : []
    rawItems.value = rec.items || []
    total.value = rec.total || 0
  } catch (e: any) { msg.error(e.message) }
  finally { loading.value = false }
}

async function onCellSave({ row, field }: { row: any; field: string }) {
  const cf: Record<string, any> = {}
  for (const [k, v] of Object.entries(row)) {
    if (k === 'id' || k === 'asset_tag' || k === 'linked_asset' || k.startsWith('_')) continue
    cf[k] = v == null ? '' : String(v)
  }
  try {
    await jsonPut(`/api/ledgers/${modKey.value}/records/${row.id}`, { asset_tag: row.asset_tag, custom_fields: cf })
    msg.success(`已保存 ${row.asset_tag} · ${field}`)
    if (field === 'asset_tag' || field === 'serial_number' || field === 'sn') load()
  } catch (e: any) { msg.error(e.message); load() }
}

function openCreate() {
  dynForm.asset_tag = ''
  dynForm.custom_fields = {}
  searchAnchorAssets('')
  showCreate.value = true
}

async function submitCreate() {
  const tag = String(dynForm.asset_tag || '').trim()
  if (!tag) return msg.warning('编号 / 固资号不能为空')
  submitting.value = true
  try {
    await jsonPost(`/api/ledgers/${modKey.value}/records`, {
      asset_tag: tag,
      custom_fields: { ...dynForm.custom_fields },
    })
    showCreate.value = false
    msg.success('新增成功')
    load()
  } catch (e: any) { msg.error(e.message) }
  finally { submitting.value = false }
}

async function onBatchDelete(ids: number[]) {
  try {
    await jsonPost(`/api/ledgers/${modKey.value}/records/batch-delete`, { ids })
    msg.success(`已删除 ${ids.length} 条`)
    load()
  } catch (e: any) { msg.error(e.message) }
}

watch(modKey, load)
onMounted(load)
</script>

<style scoped>
.unlinked-hint {
  font-size: 11px;
  color: var(--muted);
}
.ef-drawer-shell {
  width: 100%;
  max-width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--panel);
  color: var(--text);
  border-left: 1px solid var(--border-strong);
  overflow-x: hidden;
}
.ef-drawer-prism { height: 3px; background: var(--ef-prism); }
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
.ef-sq { width: 6px; height: 6px; background: var(--ef-yellow); display: inline-block; }
.ef-drawer-title { margin: 3px 0 0; font-size: 17px; font-weight: 800; color: var(--ink); }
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
  gap: 14px;
}
.ef-cell { display: flex; flex-direction: column; gap: 5px; }
.ef-lbl { font-size: 12px; font-weight: 600; color: var(--text-2); }
.req-star { color: var(--danger); }
.anchor-hit {
  padding: 6px 9px;
  font-size: 11.5px;
  border: 1px solid var(--accent-border);
  background: var(--accent-soft);
  color: var(--ink);
}
.anchor-miss {
  font-size: 11.5px;
  color: var(--muted);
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
