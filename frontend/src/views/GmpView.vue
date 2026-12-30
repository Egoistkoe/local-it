<template>
  <div>
    <ExcelLedgerGrid
      :rows="flatRows"
      :columns="columns"
      :total="total"
      :loading="loading"
      :can-write="store.canWrite"
      :is-admin="store.isAdmin"
      :saved-views="savedViews"
      @search="(q) => { query = q; load() }"
      @view-change="onViewChange"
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

    <!-- Endfield Weak-Anchor Create GMP Drawer -->
    <n-drawer v-model:show="showCreate" :width="500" placement="right">
      <div class="ef-drawer-shell">
        <div class="ef-drawer-prism" />
        <header class="ef-drawer-head ef-stripes">
          <div>
            <div class="ef-drawer-eyebrow mono">
              <span class="ef-sq" />
              GMP LEDGER // WEAK ANCHOR
            </div>
            <h3 class="ef-drawer-title">新增 GMP 合规记录</h3>
          </div>
          <button type="button" class="ef-drawer-close" @click="showCreate = false">×</button>
        </header>

        <form id="create-gmp-form" class="ef-drawer-body" @submit.prevent="submitCreate">
          <div class="ef-cell">
            <label class="ef-lbl">计算机资产号（支持搜总资产固资号 / SN，也可手输）<span class="req-star">*</span></label>
            <n-select
              :value="gmpForm.asset_tag || null"
              size="small"
              filterable
              remote
              tag
              clearable
              :loading="anchorSearching"
              :options="anchorOptions"
              placeholder="搜索总资产固资号 / SN / 名称，或直接输入外部编号..."
              @search="searchAnchorAssets"
              @focus="() => { if (!anchorPool.length) searchAnchorAssets('') }"
              @update:value="onPickAnchor"
            />
            <div v-if="pickedAnchor" class="anchor-hit mono">
              已锚定主资产：<b>{{ pickedAnchor.name || pickedAnchor.model }}</b> · SN: {{ pickedAnchor.serial_number || '—' }} · [{{ pickedAnchor.status }}]
            </div>
            <div v-else-if="gmpForm.asset_tag" class="anchor-miss">
              未匹配到总资产，将以弱锚定独立入账（后续总资产补录后自动关联）
            </div>
          </div>

          <div class="ef-two">
            <div class="ef-cell">
              <label class="ef-lbl">Hostname</label>
              <n-input v-model:value="gmpForm.hostname" size="small" placeholder="例如：WX-GMP-HPLC01" />
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">IP 地址</label>
              <n-input v-model:value="gmpForm.ip_address" size="small" placeholder="例如：10.10.20.31" />
            </div>
          </div>

          <div class="ef-two">
            <div class="ef-cell">
              <label class="ef-lbl">序列号 (SN 备用锚点)</label>
              <n-input v-model:value="gmpForm.serial_number" size="small" placeholder="选总资产自动带出，也可手填" />
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">型号</label>
              <n-input v-model:value="gmpForm.model" size="small" placeholder="选总资产自动带出" />
            </div>
          </div>

          <div class="ef-two">
            <div class="ef-cell">
              <label class="ef-lbl">部门</label>
              <n-input v-model:value="gmpForm.department" size="small" placeholder="选总资产自动带出" />
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">基地位置</label>
              <n-input v-model:value="gmpForm.location" size="small" placeholder="选总资产自动带出" />
            </div>
          </div>

          <div class="ef-cell">
            <label class="ef-lbl">备注</label>
            <n-input v-model:value="gmpForm.notes" type="textarea" :rows="2" size="small" placeholder="其他合规项创建后可在表格双击直改" />
          </div>
        </form>

        <footer class="ef-drawer-foot">
          <button type="button" class="ef-btn-ghost" @click="showCreate = false">取消</button>
          <button type="submit" form="create-gmp-form" class="ef-btn-primary" :disabled="submitting">
            {{ submitting ? '保存中...' : '确认新增' }}
          </button>
        </footer>
      </div>
    </n-drawer>

    <AssetAnchorDrawer v-model:show="showAnchor" :asset="activeAnchor" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { NButton, NDrawer, NInput, NSelect, useMessage } from 'naive-ui'
import ExcelLedgerGrid, { type GridColumn } from '@/components/ExcelLedgerGrid.vue'
import AssetAnchorDrawer from '@/components/AssetAnchorDrawer.vue'
import { api, jsonPost, jsonPut } from '@/api/client'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const msg = useMessage()
const items = ref<any[]>([])
const layoutItems = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const query = ref('')
const filterParams = ref('')

const showAnchor = ref(false)
const activeAnchor = ref<Record<string, any> | null>(null)

const showCreate = ref(false)
const submitting = ref(false)
const anchorPool = ref<any[]>([])
const anchorSearching = ref(false)
const gmpForm = reactive({
  asset_tag: '',
  hostname: '',
  ip_address: '',
  serial_number: '',
  model: '',
  department: '',
  location: '',
  notes: '',
})

const anchorOptions = computed(() =>
  anchorPool.value.map((a) => {
    const parts = [a.asset_tag, a.serial_number ? `SN:${a.serial_number}` : '', a.name || a.model || '', `[${a.status || '在库'}]`].filter(Boolean)
    return { label: parts.join(' · '), value: a.asset_tag }
  })
)

const pickedAnchor = computed(() => {
  const t = String(gmpForm.asset_tag || '').trim()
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

function onPickAnchor(val: string | null) {
  const t = String(val || '').trim()
  gmpForm.asset_tag = t
  const matched = anchorPool.value.find((a) => a.asset_tag === t)
  if (matched) {
    if (!gmpForm.serial_number && matched.serial_number) gmpForm.serial_number = matched.serial_number
    if (!gmpForm.model && matched.model) gmpForm.model = matched.model
    if (!gmpForm.department && matched.department) gmpForm.department = matched.department
    if (!gmpForm.location && matched.location) gmpForm.location = matched.location
  }
}

function openAnchor(asset: Record<string, any>) {
  activeAnchor.value = asset
  showAnchor.value = true
}

const savedViews = [
  { key: 'all', label: '全部 GMP 台账' },
  { key: 'gmp', label: '仅 GMP 计算机' },
  { key: 'vendor', label: '供应商电脑' },
  { key: 'usb', label: 'USB 权限开放' },
]

const GMP_WIDTH: Record<string, number> = {
  asset_tag: 150,
  hostname: 150,
  ip_address: 130,
  mac_address: 145,
  serial_number: 140,
  model: 130,
  location: 110,
  building: 85,
  room: 85,
  department: 120,
  system_owner_name: 120,
  is_gmp: 90,
  is_vendor_pc: 100,
  instrument_name: 150,
  sep_version: 120,
  has_usb_permission: 95,
  no_local_admin: 110,
  anti_delete_enabled: 85,
  sccm_status: 105,
  notes: 180,
}

function cfKeyOf(item: any): string {
  return item.field_key || String(item.key || '').replace(/^cf:/, '')
}

const columns = computed<GridColumn[]>(() => {
  if (!layoutItems.value.length) {
    return [
      { field: 'asset_tag', title: '计算机资产号', width: 150, fixed: 'left' },
      { field: 'hostname', title: 'Hostname', width: 150 },
      { field: 'ip_address', title: 'IP 地址', width: 130 },
      { field: 'department', title: '部门', width: 120 },
      { field: 'notes', title: '备注', width: 180 },
    ]
  }
  const cols: GridColumn[] = []
  for (const item of layoutItems.value) {
    if (item.visible === false) continue
    const isCf = item.is_custom || String(item.key).startsWith('cf:')
    const field = isCf ? `cf__${cfKeyOf(item)}` : item.key
    cols.push({
      field,
      title: item.label || field,
      width: GMP_WIDTH[item.key] || 135,
      fixed: item.key === 'asset_tag' ? 'left' : undefined,
      options: item.field_type === 'select' && Array.isArray(item.options) && item.options.length ? item.options : undefined,
    })
  }
  return cols
})

const flatRows = computed(() =>
  items.value.map((r) => {
    const flat: Record<string, any> = { ...r }
    const cf = r.custom_fields || {}
    for (const [k, v] of Object.entries(cf)) {
      flat[`cf__${k}`] = v
    }
    return flat
  })
)

function onViewChange(k: string) {
  if (k === 'gmp') filterParams.value = '&is_gmp=是'
  else if (k === 'vendor') filterParams.value = '&is_vendor_pc=是'
  else if (k === 'usb') filterParams.value = '&has_usb_permission=是'
  else filterParams.value = ''
  load()
}

async function load() {
  loading.value = true
  try {
    const [lay, d] = await Promise.all([
      api('/api/layouts/gmp'),
      api(`/api/gmp?q=${encodeURIComponent(query.value)}${filterParams.value}&page=1&page_size=200`),
    ])
    layoutItems.value = Array.isArray(lay) ? lay : []
    items.value = d.items || []
    total.value = d.total || 0
  } catch (e: any) { msg.error(e.message) }
  finally { loading.value = false }
}

async function onCellSave({ row, field }: { row: any; field: string }) {
  const payload: Record<string, any> = {}
  const mergedCf: Record<string, any> = { ...(row.custom_fields || {}) }
  for (const [k, v] of Object.entries(row)) {
    if (k.startsWith('_') || k === 'custom_fields' || k === 'linked_asset') continue
    if (k.startsWith('cf__')) {
      mergedCf[k.slice(4)] = v == null ? '' : String(v)
    } else {
      payload[k] = v
    }
  }
  payload.custom_fields = mergedCf
  try {
    await jsonPut(`/api/gmp/${row.id}`, payload)
    const label = columns.value.find((c) => c.field === field)?.title || field
    msg.success(`GMP 记录 ${row.asset_tag} · ${label} 已保存`)
    if (field === 'asset_tag' || field === 'serial_number') load()
  } catch (e: any) {
    msg.error('保存失败：' + e.message)
    load()
  }
}

function openCreate() {
  Object.assign(gmpForm, {
    asset_tag: '',
    hostname: '',
    ip_address: '',
    serial_number: '',
    model: '',
    department: '',
    location: '',
    notes: '',
  })
  searchAnchorAssets('')
  showCreate.value = true
}

async function submitCreate() {
  if (!String(gmpForm.asset_tag || '').trim()) return msg.warning('计算机资产号不能为空')
  submitting.value = true
  try {
    await jsonPost('/api/gmp', { ...gmpForm })
    showCreate.value = false
    msg.success('已创建 GMP 记录')
    load()
  } catch (e: any) { msg.error(e.message) }
  finally { submitting.value = false }
}

async function onBatchDelete(ids: number[]) {
  try {
    await jsonPost('/api/gmp/batch-delete', { ids })
    msg.success(`已删除 ${ids.length} 条`)
    load()
  } catch (e: any) { msg.error(e.message) }
}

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
.ef-two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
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
