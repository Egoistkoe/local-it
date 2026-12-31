<template>
  <div>
    <div v-if="moduleRemoved" class="surface-card gmp-removed-box">
      <div class="gmp-removed-code mono">MODULE // NOT INSTALLED</div>
      <h3>GMP 台账模块当前未启用或已被删除</h3>
      <p>您可以在「模块化配置」中按需创建新的业务台账，新建台账默认自动绑定「固资号 + SN」双核心锚点。</p>
      <div class="gmp-removed-acts">
        <n-button size="small" type="primary" @click="$router.push('/modules')">前往模块化配置</n-button>
        <n-button size="small" secondary @click="$router.push('/dashboard')">返回总览</n-button>
      </div>
    </div>
    <ExcelLedgerGrid
      v-else
      :rows="flatRows"
      :columns="columns"
      :total="total"
      :page="page"
      :page-size="pageSize"
      :save-row="saveGmpRow"
      :loading="loading"
      :can-write="store.canWrite"
      :is-admin="store.isAdmin"
      :saved-views="savedViews"
      :action-width="112"
      @search="(q) => { query = q; page = 1; load() }"
      @update:page="(p) => { page = p; load() }"
      @update:page-size="(ps) => { pageSize = ps; page = 1; load() }"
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
    <n-drawer v-model:show="showCreate" :width="createDrawerW" placement="right">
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
            <label class="ef-lbl">计算机资产号（支持搜总资产固资号 / SN，也可手输或扫码）<span class="req-star">*</span></label>
            <div class="lookup-row">
              <n-select
                :value="gmpForm.asset_tag || null"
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
                @update:value="onPickAnchor"
              />
              <button type="button" class="lookup-scan-btn" title="扫码填入固资号/SN" aria-label="扫码填入固资号或SN" @click="scanAnchorCode">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="square" aria-hidden="true">
                  <path d="M4 7V5a1 1 0 0 1 1-1h2M17 4h2a1 1 0 0 1 1 1v2M20 17v2a1 1 0 0 1-1 1h-2M7 20H5a1 1 0 0 1-1-1v-2" />
                  <path d="M7 12h10" />
                </svg>
              </button>
              <button type="button" class="lookup-btn" :disabled="lookingUp" @click="lookupMasterAsset(true)">
                {{ lookingUp ? '查询中...' : '⚡ 自动带出' }}
              </button>
            </div>
            <div v-if="resolvedAnchor" class="anchor-hit mono">
              <div class="anchor-hit-top">
                <span>
                  ✓ 已{{ resolvedAnchor.match_by === 'serial_number' ? '按 SN' : '按固资号' }}匹配主资产：<b>{{ resolvedAnchor.asset_tag }}</b> · {{ resolvedAnchor.name || resolvedAnchor.model || '—' }} · [{{ resolvedAnchor.status || '在库' }}]
                </span>
                <button type="button" class="anchor-sync-btn" @click="applyMasterToGmp(resolvedAnchor, true)">覆盖重填</button>
              </div>
              <div v-if="lastFilledLabels.length" class="anchor-filled-hint">
                已自动带出：{{ lastFilledLabels.join('、') }}
              </div>
            </div>
            <div v-else-if="gmpForm.asset_tag || gmpForm.serial_number" class="anchor-miss">
              未匹配到总资产，将以弱锚定独立入账（后续总资产补录后自动关联）
            </div>
          </div>

          <div class="ef-two">
            <div class="ef-cell">
              <label class="ef-lbl">序列号 (SN 备用锚点 · 失焦自动带出)</label>
              <n-input
                v-model:value="gmpForm.serial_number"
                size="small"
                placeholder="输入/扫入 SN 也可反查固资号与型号"
                @blur="lookupMasterAsset(false)"
              />
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">Hostname</label>
              <n-input v-model:value="gmpForm.hostname" size="small" placeholder="例如：WX-GMP-HPLC01" />
            </div>
          </div>

          <div class="ef-two">
            <div class="ef-cell">
              <label class="ef-lbl">IP 地址</label>
              <n-input v-model:value="gmpForm.ip_address" size="small" placeholder="例如：10.10.20.31" />
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">型号</label>
              <n-input v-model:value="gmpForm.model" size="small" placeholder="匹配主资产自动带出" />
            </div>
          </div>

          <div class="ef-two">
            <div class="ef-cell">
              <label class="ef-lbl">部门</label>
              <n-input v-model:value="gmpForm.department" size="small" placeholder="匹配主资产自动带出" />
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">基地位置</label>
              <n-input v-model:value="gmpForm.location" size="small" placeholder="匹配主资产自动带出" />
            </div>
          </div>

          <div v-if="gmpCustomCols.length" class="ef-two">
            <div v-for="c in gmpCustomCols" :key="c.key" class="ef-cell">
              <label class="ef-lbl">{{ c.label }}</label>
              <n-input
                size="small"
                :value="gmpForm.custom_fields[c.field_key] || ''"
                :placeholder="`输入${c.label}`"
                @update:value="(v) => { gmpForm.custom_fields[c.field_key] = v }"
              />
            </div>
          </div>

          <div v-if="resolvedAnchor && refLayoutCols.length" class="ref-preview-box">
            <div class="ref-preview-title mono">LIVE VLOOKUP // 主资产实时引用列预览</div>
            <div class="ref-preview-grid">
              <div v-for="rc in refLayoutCols" :key="rc.key" class="ref-preview-item">
                <span class="ref-preview-k">{{ rc.label }}</span>
                <span class="ref-preview-v">{{ resolveRef(resolvedAnchor, rc.ref_key) || '—' }}</span>
              </div>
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
import { useMobile } from '@/composables/useMobile'
import { requestScan } from '@/composables/useScanner'
import { useAppStore } from '@/stores/app'

const { drawerWidth } = useMobile()
const createDrawerW = drawerWidth(540)

async function scanAnchorCode() {
  const code = await requestScan({
    title: '扫码锚定主资产',
    placeholder: '扫入固资号或 SN 自动带出主资产信息...',
  })
  if (!code) return
  await lookupMasterAsset(true, code)
}

const store = useAppStore()
const msg = useMessage()
const items = ref<any[]>([])
const layoutItems = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
const loading = ref(false)
const moduleRemoved = ref(false)
const query = ref('')
const filterParams = ref('')

const showAnchor = ref(false)
const activeAnchor = ref<Record<string, any> | null>(null)

const showCreate = ref(false)
const submitting = ref(false)
const anchorPool = ref<any[]>([])
const anchorSearching = ref(false)
const lookingUp = ref(false)
const resolvedAnchor = ref<Record<string, any> | null>(null)
const lastFilledLabels = ref<string[]>([])
const gmpForm = reactive<{
  asset_tag: string
  hostname: string
  ip_address: string
  serial_number: string
  model: string
  department: string
  location: string
  notes: string
  custom_fields: Record<string, string>
}>({
  asset_tag: '',
  hostname: '',
  ip_address: '',
  serial_number: '',
  model: '',
  department: '',
  location: '',
  notes: '',
  custom_fields: {},
})

const gmpCustomCols = computed(() =>
  layoutItems.value
    .filter((c) => c.is_custom || String(c.key || '').startsWith('cf:'))
    .map((c) => ({ ...c, field_key: cfKeyOf(c) }))
)

const refLayoutCols = computed(() =>
  layoutItems.value
    .filter((c) => c.is_ref || String(c.key || '').startsWith('ref:'))
    .map((c) => ({ ...c, ref_key: c.ref_key || String(c.key || '').replace(/^ref:/, '') }))
)

function normLabel(s: string): string {
  return String(s || '').trim().toLowerCase().replace(/（/g, '(').replace(/）/g, ')').replace(/\s+/g, '')
}

function resolveRef(asset: Record<string, any> | null | undefined, refKey: string): string {
  if (!asset || !refKey) return ''
  const rv = asset.ref_values || {}
  if (refKey in rv) return String(rv[refKey] ?? '')
  if (refKey.startsWith('cf:') && refKey.slice(3) in rv) return String(rv[refKey.slice(3)] ?? '')
  return String(asset[refKey] ?? '')
}

const anchorOptions = computed(() =>
  anchorPool.value.map((a) => {
    const parts = [a.asset_tag, a.serial_number ? `SN:${a.serial_number}` : '', a.name || a.model || '', `[${a.status || '在库'}]`].filter(Boolean)
    return { label: parts.join(' · '), value: a.asset_tag }
  })
)

async function searchAnchorAssets(kw = '') {
  anchorSearching.value = true
  try {
    const d = await api(`/api/assets?q=${encodeURIComponent(kw)}&page=1&page_size=50`)
    anchorPool.value = d.items || []
  } catch (_) {}
  finally { anchorSearching.value = false }
}

function applyMasterToGmp(asset: Record<string, any>, overwrite = false) {
  const filled: string[] = []
  const rv = asset.ref_values || {}
  const bl = asset.by_label || {}
  const setIf = (key: 'asset_tag' | 'serial_number' | 'model' | 'department' | 'location' | 'hostname', label: string, val: string) => {
    if (!val) return
    if (overwrite || !String(gmpForm[key] || '').trim()) {
      gmpForm[key] = val
      filled.push(label)
    }
  }
  setIf('asset_tag', '固资号', String(asset.asset_tag || '').trim())
  setIf('serial_number', 'SN', String(asset.serial_number || '').trim())
  setIf('model', '型号', String(rv.model || asset.model || bl['型号'] || '').trim())
  setIf('department', '部门', String(rv.department || asset.department || bl['部门'] || '').trim())
  setIf('location', '位置', String(rv.location || asset.location || bl['位置'] || '').trim())
  let hostVal = String(rv.hostname || rv['cf:hostname'] || bl['hostname'] || bl['主机名'] || bl['计算机名'] || '').trim()
  if (!hostVal) {
    for (const [lblKey, v] of Object.entries(bl)) {
      if ((lblKey.includes('主机名') || lblKey.includes('hostname')) && String(v || '').trim()) {
        hostVal = String(v).trim()
        break
      }
    }
  }
  setIf('hostname', 'Hostname', hostVal)

  for (const c of gmpCustomCols.value) {
    const candidate = String(
      rv[c.field_key] || rv[`cf:${c.field_key}`] || bl[normLabel(c.label)] || ''
    ).trim()
    if (candidate && (overwrite || !String(gmpForm.custom_fields[c.field_key] || '').trim())) {
      gmpForm.custom_fields[c.field_key] = candidate
      filled.push(c.label)
    }
  }
  lastFilledLabels.value = filled
}

async function lookupMasterAsset(forceNotify = false, directQuery = '') {
  const dq = String(directQuery || '').trim()
  const tag = String(gmpForm.asset_tag || '').trim()
  const sn = String(gmpForm.serial_number || '').trim()
  if (!dq && !tag && !sn) {
    resolvedAnchor.value = null
    lastFilledLabels.value = []
    if (forceNotify) msg.info('请先输入固资号或 SN 码')
    return
  }
  lookingUp.value = true
  try {
    const url = dq
      ? `/api/assets/lookup?q=${encodeURIComponent(dq)}`
      : `/api/assets/lookup?asset_tag=${encodeURIComponent(tag)}&serial_number=${encodeURIComponent(sn)}&q=${encodeURIComponent(tag || sn)}`
    const res = await api(url)
    if (res?.found && res.asset) {
      resolvedAnchor.value = res.asset
      applyMasterToGmp(res.asset, forceNotify || Boolean(dq))
      if (forceNotify) {
        msg.success(`已匹配主资产 ${res.asset.asset_tag}，带出 ${lastFilledLabels.value.length} 项字段`)
      }
    } else {
      if (dq && !gmpForm.asset_tag) gmpForm.asset_tag = dq
      resolvedAnchor.value = null
      lastFilledLabels.value = []
      if (forceNotify) msg.warning('未在资产台账中匹配到该固资号或 SN 码')
    }
  } catch (e: any) {
    if (forceNotify) msg.error(e.message)
  } finally {
    lookingUp.value = false
  }
}

async function onPickAnchor(val: string | null) {
  gmpForm.asset_tag = String(val || '').trim()
  await lookupMasterAsset(false)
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
    const isRef = item.is_ref || String(item.key || '').startsWith('ref:')
    if (isRef) {
      const rk = item.ref_key || String(item.key || '').replace(/^ref:/, '')
      cols.push({
        field: `ref__${rk}`,
        title: item.label || rk,
        width: 130,
        editable: false,
        isRef: true,
      })
      continue
    }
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
    for (const rc of refLayoutCols.value) {
      flat[`ref__${rc.ref_key}`] = resolveRef(r.linked_asset, rc.ref_key)
    }
    return flat
  })
)

function onViewChange(k: string) {
  if (k === 'gmp') filterParams.value = '&is_gmp=是'
  else if (k === 'vendor') filterParams.value = '&is_vendor_pc=是'
  else if (k === 'usb') filterParams.value = '&has_usb_permission=是'
  else filterParams.value = ''
  page.value = 1
  load()
}

async function load() {
  loading.value = true
  try {
    const [lay, d] = await Promise.all([
      api('/api/layouts/gmp'),
      api(`/api/gmp?q=${encodeURIComponent(query.value)}${filterParams.value}&page=${page.value}&page_size=${pageSize.value}`),
    ])
    moduleRemoved.value = false
    layoutItems.value = Array.isArray(lay) ? lay : []
    items.value = d.items || []
    total.value = d.total || 0
  } catch (e: any) {
    if (e?.status === 404) {
      moduleRemoved.value = true
    } else {
      msg.error(e.message)
    }
  } finally {
    loading.value = false
  }
}

async function saveGmpRow(row: any, fields: string[] = []) {
  const payload: Record<string, any> = {}
  const mergedCf: Record<string, any> = { ...(row.custom_fields || {}) }
  for (const [k, v] of Object.entries(row)) {
    if (k.startsWith('_') || k.startsWith('ref__') || k === 'custom_fields' || k === 'linked_asset') continue
    if (k.startsWith('cf__')) {
      mergedCf[k.slice(4)] = v == null ? '' : String(v)
    } else {
      payload[k] = v
    }
  }
  payload.custom_fields = mergedCf
  await jsonPut(`/api/gmp/${row.id}`, payload)
  row.custom_fields = mergedCf
  if (fields.some((f) => f === 'asset_tag' || f === 'serial_number')) {
    load()
  }
}

async function onCellSave({ row, field }: { row: any; field: string }) {
  if (field.startsWith('ref__')) return
  try {
    await saveGmpRow(row, [field])
    const label = columns.value.find((c) => c.field === field)?.title || field
    msg.success(`GMP 记录 ${row.asset_tag} · ${label} 已保存`)
  } catch (e: any) {
    msg.error('保存失败：' + e.message)
    load()
  }
}

function openCreate() {
  resolvedAnchor.value = null
  lastFilledLabels.value = []
  Object.assign(gmpForm, {
    asset_tag: '',
    hostname: '',
    ip_address: '',
    serial_number: '',
    model: '',
    department: '',
    location: '',
    notes: '',
    custom_fields: {},
  })
  searchAnchorAssets('')
  showCreate.value = true
}

async function submitCreate() {
  if (!String(gmpForm.asset_tag || '').trim()) return msg.warning('计算机资产号不能为空')
  submitting.value = true
  try {
    await jsonPost('/api/gmp', { ...gmpForm, custom_fields: { ...gmpForm.custom_fields } })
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
.gmp-removed-box {
  padding: 36px 24px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.gmp-removed-code {
  font-size: 11px;
  letter-spacing: 0.12em;
  color: var(--muted);
}
.gmp-removed-box h3 {
  margin: 0;
  font-size: 16px;
  color: var(--ink);
}
.gmp-removed-box p {
  margin: 0;
  font-size: 13px;
  color: var(--text-2);
}
.gmp-removed-acts {
  display: flex;
  gap: 8px;
  margin-top: 6px;
}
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
  box-sizing: border-box;
}
.ef-drawer-shell * {
  box-sizing: border-box;
}
.ef-drawer-prism { height: 3px; background: var(--ef-prism); flex-shrink: 0; }
.ef-drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 14px 20px;
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
  min-width: 0;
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
  flex-shrink: 0;
  cursor: pointer;
}
.ef-drawer-body {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.lookup-row {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  min-width: 0;
}
.lookup-row > :first-child { flex: 1; min-width: 0; max-width: 100%; overflow: hidden; }
.lookup-row :deep(.n-select),
.lookup-row :deep(.n-base-selection) { min-width: 0; max-width: 100%; }
.lookup-btn {
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--accent-border);
  background: var(--accent-soft);
  color: var(--ink);
  font-size: 11.5px;
  font-weight: 700;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
}
.lookup-btn:hover { background: var(--ef-yellow); color: #141414; }
.anchor-hit-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.anchor-sync-btn {
  border: 1px solid var(--border-strong);
  background: var(--panel);
  color: var(--ink);
  font-size: 11px;
  padding: 2px 7px;
  cursor: pointer;
  flex-shrink: 0;
}
.anchor-filled-hint {
  margin-top: 4px;
  font-size: 11px;
  color: var(--text-2);
  word-break: break-word;
}
.ref-preview-box {
  border: 1px dashed color-mix(in srgb, var(--info) 45%, var(--border));
  background: var(--bg-subtle);
  padding: 10px 12px;
  min-width: 0;
}
.ref-preview-title {
  font-size: 10.5px;
  color: var(--info);
  letter-spacing: 0.06em;
  margin-bottom: 8px;
}
.ref-preview-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 12px;
}
.ref-preview-item {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  min-width: 0;
}
.ref-preview-k { color: var(--muted); flex-shrink: 0; }
.ref-preview-v { color: var(--ink); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ef-two {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  width: 100%;
  min-width: 0;
}
.ef-cell {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  width: 100%;
}
.ef-cell :deep(.n-input),
.ef-cell :deep(.n-select) {
  width: 100%;
  min-width: 0;
}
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
.lookup-scan-btn {
  width: 28px;
  height: 28px;
  padding: 0;
  border: 1px solid var(--border-strong);
  background: var(--bg-subtle);
  color: var(--ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}
.lookup-scan-btn:hover { background: var(--ef-yellow); color: #141414; border-color: var(--ef-yellow); }
.ef-drawer-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 20px max(12px, var(--ef-safe-bottom, 0px));
  border-top: 1px solid var(--border);
  background: var(--bg-subtle);
}
@media (max-width: 560px) {
  .ef-two,
  .ref-preview-grid {
    grid-template-columns: 1fr;
  }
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
