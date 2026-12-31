<template>
  <div>
    <ExcelLedgerGrid
      :rows="flatRows"
      :columns="columns"
      :total="total"
      :page="page"
      :page-size="pageSize"
      :save-row="saveDynRow"
      :loading="loading"
      :can-write="store.canWrite"
      :is-admin="store.isAdmin"
      :action-width="112"
      @search="(q) => { query = q; page = 1; load() }"
      @update:page="(p) => { page = p; load() }"
      @update:page-size="(ps) => { pageSize = ps; page = 1; load() }"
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
    <n-drawer v-model:show="showCreate" :width="createDrawerW" placement="right">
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
            <label class="ef-lbl">固资号 / 编号（核心锚点 1 · 支持搜总资产固资号 / SN，也可手输或扫码）<span class="req-star">*</span></label>
            <div class="lookup-row">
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
                @update:value="onPickAnchor"
              />
              <button type="button" class="lookup-scan-btn" title="扫码填入编号/SN" aria-label="扫码填入编号或SN" @click="scanAnchorCode">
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
                <button type="button" class="anchor-sync-btn" @click="applyMasterToDyn(resolvedAnchor, true)">覆盖重填</button>
              </div>
              <div v-if="lastFilledLabels.length" class="anchor-filled-hint">
                已自动带出：{{ lastFilledLabels.join('、') }}
              </div>
            </div>
            <div v-else-if="dynForm.asset_tag || dynForm.serial_number" class="anchor-miss">
              未匹配到总资产，将以弱锚定独立入账（后续总资产补录后自动关联）
            </div>
          </div>

          <div class="ef-cell">
            <label class="ef-lbl">序列号 (SN · 核心锚点 2 · 失焦自动反查固资号与主资产)</label>
            <div class="lookup-row">
              <n-input
                v-model:value="dynForm.serial_number"
                size="small"
                placeholder="输入或扫入 SN，自动匹配主资产固资号..."
                @blur="lookupMasterAsset(false)"
              />
              <button type="button" class="lookup-scan-btn" title="扫码填入 SN" aria-label="扫码填入序列号" @click="scanAnchorCode">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="square" aria-hidden="true">
                  <path d="M4 7V5a1 1 0 0 1 1-1h2M17 4h2a1 1 0 0 1 1 1v2M20 17v2a1 1 0 0 1-1 1h-2M7 20H5a1 1 0 0 1-1-1v-2" />
                  <path d="M7 12h10" />
                </svg>
              </button>
            </div>
          </div>

          <div v-for="c in customCols" :key="c.key" class="ef-cell">
            <label class="ef-lbl">
              {{ c.label }}
              <span v-if="isSnCol(c)" class="sn-hint">（失焦可反查主资产）</span>
            </label>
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
              @blur="() => { if (isSnCol(c)) lookupMasterAsset(false) }"
            />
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
import { useMobile } from '@/composables/useMobile'
import { requestScan } from '@/composables/useScanner'
import { useAppStore } from '@/stores/app'

const { drawerWidth } = useMobile()
const createDrawerW = drawerWidth(520)

async function scanAnchorCode() {
  const code = await requestScan({
    title: '扫码锚定主资产',
    placeholder: '扫入固资号或 SN 自动带出主资产信息...',
  })
  if (!code) return
  await lookupMasterAsset(true, code)
}

const route = useRoute()
const store = useAppStore()
const msg = useMessage()

const modKey = computed(() => String(route.params.key || ''))
const rawItems = ref<any[]>([])
const layoutCols = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
const loading = ref(false)
const query = ref('')

const showAnchor = ref(false)
const activeAnchor = ref<Record<string, any> | null>(null)
const showCreate = ref(false)
const submitting = ref(false)
const anchorPool = ref<any[]>([])
const anchorSearching = ref(false)
const lookingUp = ref(false)
const resolvedAnchor = ref<Record<string, any> | null>(null)
const lastFilledLabels = ref<string[]>([])
const dynForm = reactive<{ asset_tag: string; serial_number: string; custom_fields: Record<string, string> }>({
  asset_tag: '',
  serial_number: '',
  custom_fields: {},
})

const refLayoutCols = computed(() =>
  layoutCols.value
    .filter((c) => c.is_ref || String(c.key || '').startsWith('ref:'))
    .map((c) => ({ ...c, ref_key: c.ref_key || String(c.key || '').replace(/^ref:/, '') }))
)

const customCols = computed(() =>
  layoutCols.value
    .filter((c) => c.key !== 'asset_tag' && c.key !== 'serial_number' && !c.is_ref && !String(c.key || '').startsWith('ref:'))
    .map((c) => ({
      ...c,
      field_key: c.field_key || String(c.key || '').replace(/^cf:/, ''),
    }))
)

function normLabel(s: string): string {
  return String(s || '').trim().toLowerCase().replace(/（/g, '(').replace(/）/g, ')').replace(/\s+/g, '')
}

function isSnCol(c: any): boolean {
  const fk = String(c.field_key || '').toLowerCase()
  const lb = normLabel(c.label)
  return fk === 'serial_number' || fk === 'sn' || lb.includes('序列号') || lb === 'sn' || lb === 'sn码'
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

function findSnInputVal(): string {
  const direct = String(dynForm.serial_number || '').trim()
  if (direct) return direct
  for (const c of customCols.value) {
    if (isSnCol(c)) {
      const v = String(dynForm.custom_fields[c.field_key] || '').trim()
      if (v) return v
    }
  }
  return ''
}

function applyMasterToDyn(asset: Record<string, any>, overwrite = false) {
  const filled: string[] = []
  const rv = asset.ref_values || {}
  const bl = asset.by_label || {}
  if (asset.asset_tag && (overwrite || !String(dynForm.asset_tag || '').trim())) {
    dynForm.asset_tag = String(asset.asset_tag)
    filled.push('固资号')
  }
  if (asset.serial_number && (overwrite || !String(dynForm.serial_number || '').trim())) {
    dynForm.serial_number = String(asset.serial_number)
    filled.push('序列号(SN)')
  }
  for (const c of customCols.value) {
    const candidate = String(
      rv[c.field_key] || rv[`cf:${c.field_key}`] || bl[normLabel(c.label)] || ''
    ).trim()
    if (candidate && (overwrite || !String(dynForm.custom_fields[c.field_key] || '').trim())) {
      dynForm.custom_fields[c.field_key] = candidate
      filled.push(c.label)
    }
  }
  lastFilledLabels.value = filled
}

async function lookupMasterAsset(forceNotify = false, directQuery = '') {
  const dq = String(directQuery || '').trim()
  const tag = String(dynForm.asset_tag || '').trim()
  const sn = findSnInputVal()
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
      applyMasterToDyn(res.asset, forceNotify || Boolean(dq))
      if (forceNotify) {
        msg.success(`已匹配主资产 ${res.asset.asset_tag}，自动带出 ${lastFilledLabels.value.length} 项字段`)
      }
    } else {
      if (dq && !dynForm.asset_tag) dynForm.asset_tag = dq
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
  dynForm.asset_tag = val == null ? '' : String(val).trim()
  await lookupMasterAsset(false)
}

function openAnchor(asset: Record<string, any>) {
  activeAnchor.value = asset
  showAnchor.value = true
}

const columns = computed<GridColumn[]>(() => {
  const tagColDef = layoutCols.value.find((c) => c.key === 'asset_tag')
  const snColDef = layoutCols.value.find((c) => c.key === 'serial_number')
  const cols: GridColumn[] = [
    { field: 'asset_tag', title: tagColDef?.label || '固资号 / 编号', width: 155, fixed: 'left' },
  ]
  if (!snColDef || snColDef.visible !== false) {
    cols.push({ field: 'serial_number', title: snColDef?.label || '序列号 (SN)', width: 145 })
  }
  for (const c of layoutCols.value) {
    if (c.key === 'asset_tag' || c.key === 'serial_number' || c.visible === false) continue
    const isRef = c.is_ref || String(c.key || '').startsWith('ref:')
    if (isRef) {
      const rk = c.ref_key || String(c.key || '').replace(/^ref:/, '')
      cols.push({
        field: `ref__${rk}`,
        title: c.label || rk,
        width: 135,
        editable: false,
        isRef: true,
      })
      continue
    }
    cols.push({
      field: c.field_key || String(c.key || '').replace(/^cf:/, ''),
      title: c.label,
      width: 145,
      options: c.field_type === 'select' && Array.isArray(c.options) && c.options.length ? c.options : undefined,
    })
  }
  return cols
})

const flatRows = computed(() =>
  rawItems.value.map((r) => {
    const out: Record<string, any> = {
      id: r.id,
      asset_tag: r.asset_tag,
      serial_number: r.serial_number || '',
      linked_asset: r.linked_asset || null,
      ...(r.custom_fields || {}),
    }
    for (const rc of refLayoutCols.value) {
      out[`ref__${rc.ref_key}`] = resolveRef(r.linked_asset, rc.ref_key)
    }
    return out
  })
)

async function load() {
  if (!modKey.value) return
  loading.value = true
  try {
    const [lay, rec] = await Promise.all([
      api(`/api/layouts/${modKey.value}`),
      api(`/api/ledgers/${modKey.value}/records?q=${encodeURIComponent(query.value)}&page=${page.value}&page_size=${pageSize.value}`),
    ])
    layoutCols.value = Array.isArray(lay) ? lay : []
    rawItems.value = rec.items || []
    total.value = rec.total || 0
  } catch (e: any) { msg.error(e.message) }
  finally { loading.value = false }
}

async function saveDynRow(row: any, fields: string[] = []) {
  const cf: Record<string, any> = {}
  for (const [k, v] of Object.entries(row)) {
    if (k === 'id' || k === 'asset_tag' || k === 'serial_number' || k === 'linked_asset' || k.startsWith('_') || k.startsWith('ref__')) continue
    cf[k] = v == null ? '' : String(v)
  }
  await jsonPut(`/api/ledgers/${modKey.value}/records/${row.id}`, {
    asset_tag: row.asset_tag,
    serial_number: row.serial_number || '',
    custom_fields: cf,
  })
  if (fields.some((f) => f === 'asset_tag' || f === 'serial_number' || f === 'sn')) {
    load()
  }
}

async function onCellSave({ row, field }: { row: any; field: string }) {
  if (field.startsWith('ref__')) return
  try {
    await saveDynRow(row, [field])
    msg.success(`已保存 ${row.asset_tag} · ${field}`)
  } catch (e: any) { msg.error(e.message); load() }
}

function openCreate() {
  resolvedAnchor.value = null
  lastFilledLabels.value = []
  dynForm.asset_tag = ''
  dynForm.serial_number = ''
  dynForm.custom_fields = {}
  searchAnchorAssets('')
  showCreate.value = true
}

async function submitCreate() {
  const tag = String(dynForm.asset_tag || '').trim()
  const sn = String(dynForm.serial_number || '').trim()
  if (!tag && !sn) return msg.warning('固资号 / 编号与 SN 至少填写一项')
  submitting.value = true
  try {
    await jsonPost(`/api/ledgers/${modKey.value}/records`, {
      asset_tag: tag,
      serial_number: sn,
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

watch(modKey, () => { page.value = 1; load() })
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
  box-sizing: border-box;
}
.ef-drawer-shell * { box-sizing: border-box; }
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
.ef-cell { display: flex; flex-direction: column; gap: 5px; min-width: 0; width: 100%; }
.ef-cell :deep(.n-input),
.ef-cell :deep(.n-select) { width: 100%; min-width: 0; }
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
.lookup-row {
  display: flex;
  align-items: center;
  gap: 6px;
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
  cursor: pointer;
}
.lookup-btn:hover { background: var(--ef-yellow); color: #141414; }
.anchor-hit-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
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
}
.sn-hint {
  font-weight: 400;
  font-size: 11px;
  color: var(--muted);
}
.ref-preview-box {
  border: 1px dashed color-mix(in srgb, var(--info) 45%, var(--border));
  background: var(--bg-subtle);
  padding: 10px 12px;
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
}
.ref-preview-k { color: var(--muted); }
.ref-preview-v { color: var(--ink); font-weight: 600; }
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
