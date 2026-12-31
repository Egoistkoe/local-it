<template>
  <div class="excel-shell" :class="{ 'is-mobile-cards': showCardMode }" @paste="onClipboardPaste">
    <!-- Clean Responsive Toolbar Bar -->
    <div class="excel-toolbar surface-card">
      <div class="toolbar-left">
        <div class="search-box-wrap">
          <n-input
            ref="searchRef"
            v-model:value="keyword"
            size="small"
            clearable
            :placeholder="isMobile ? '搜固资号 / SN / 关键词...' : '搜索资产号 / 关键词... (按 / 聚焦)'"
            class="grid-search-input"
            @keyup.enter="$emit('search', keyword)"
            @clear="$emit('search', '')"
          />
          <button
            type="button"
            class="scan-inline-btn"
            title="扫码搜索"
            aria-label="扫码搜索"
            @click="onScanSearch"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="square" aria-hidden="true">
              <path d="M4 7V5a1 1 0 0 1 1-1h2M17 4h2a1 1 0 0 1 1 1v2M20 17v2a1 1 0 0 1-1 1h-2M7 20H5a1 1 0 0 1-1-1v-2" />
              <path d="M7 12h10" />
            </svg>
          </button>
        </div>
        <n-button size="small" type="primary" @click="$emit('search', keyword)">查询</n-button>
        <slot name="toolbar-extra" />
      </div>

      <div class="toolbar-right">
        <span class="meta-hint tnum">
          共 <strong>{{ total }}</strong> 条<span class="desktop-only-hint"> · 双击单元格直改 · 支持 Excel 粘贴</span>
        </span>

        <!-- Mobile Card / Table View Mode Switcher -->
        <div v-if="isMobile" class="mob-mode-toggle" role="group" aria-label="视图切换">
          <button
            type="button"
            class="mob-mode-btn"
            :class="{ active: mobileViewMode === 'cards' }"
            @click="mobileViewMode = 'cards'"
          >
            卡片
          </button>
          <button
            type="button"
            class="mob-mode-btn"
            :class="{ active: mobileViewMode === 'table' }"
            @click="switchToMobileTable"
          >
            表格
          </button>
        </div>

        <n-button v-if="canWrite && canCreate" size="small" type="primary" @click="$emit('create')">+ 新增</n-button>
        <n-button
          v-if="isAdmin && selectedIds.length"
          size="small"
          type="error"
          secondary
          @click="handleBatchDelete"
        >
          批量删除 ({{ selectedIds.length }})
        </n-button>
        <n-button size="small" secondary @click="$emit('refresh')">刷新</n-button>
      </div>
    </div>

    <!-- Endfield Diagonal-Stripe Saved Views Strip -->
    <div v-if="savedViews && savedViews.length" class="views-strip ef-stripes" role="tablist" aria-label="快捷筛选视图">
      <span class="views-lbl mono">FILTER //</span>
      <button
        v-for="v in savedViews"
        :key="v.key"
        type="button"
        role="tab"
        :aria-selected="activeView === v.key"
        class="view-chip"
        :class="{ active: activeView === v.key }"
        @click="selectView(v.key)"
      >
        {{ v.label }}
      </button>
    </div>

    <!-- Mobile App-Grade Industrial Card Stream (<= 768px Default) -->
    <div v-if="showCardMode" class="mob-cards-stage">
      <n-spin :show="loading">
        <div v-if="!rows.length" class="surface-card empty-box mob-empty-card">
          <div class="empty-title">{{ emptyText || '当前筛选条件下暂无记录' }}</div>
          <n-button v-if="canWrite && canCreate" size="small" type="primary" @click="$emit('create')">+ 新增第一条记录</n-button>
        </div>

        <div v-else class="mob-card-list">
          <article
            v-for="row in rows"
            :key="row.id ?? cardPrimaryValue(row)"
            class="mob-card surface-card"
            :class="`st-${statusTone(row.status)}`"
          >
            <header class="mob-card-hd">
              <div class="mob-card-id-wrap">
                <label v-if="isAdmin && row.id" class="mob-chk-lbl" @click.stop>
                  <input
                    type="checkbox"
                    :checked="selectedIds.includes(Number(row.id))"
                    @change="toggleMobileSelect(Number(row.id))"
                  />
                </label>
                <span class="mob-card-tag mono">{{ cardPrimaryValue(row) }}</span>
              </div>
              <span v-if="row.status" class="mob-status-pill" :class="`tone-${statusTone(row.status)}`">
                {{ row.status }}
              </span>
            </header>

            <div v-if="cardSubtitle(row)" class="mob-card-sub">
              {{ cardSubtitle(row) }}
            </div>

            <dl class="mob-card-kv">
              <div
                v-for="col in visibleCardCols(row)"
                :key="col.field"
                class="mob-kv-item"
              >
                <dt>
                  <span v-if="col.isRef" class="ref-dot" aria-hidden="true" />
                  <span>{{ col.title }}</span>
                </dt>
                <dd :class="{ mono: isMonoField(col.field), 'ref-cell-val': col.isRef && row[col.field] }">
                  {{ formatCardValue(col, row[col.field]) }}
                </dd>
              </div>
            </dl>

            <button
              v-if="hiddenCardColCount(row) > 0"
              type="button"
              class="mob-expand-btn mono"
              @click="toggleCardExpand(row.id)"
            >
              {{ expandedCards[row.id] ? '收起字段 ▲' : `展开其余 ${hiddenCardColCount(row)} 项字段 ▾` }}
            </button>

            <footer v-if="$slots.actions" class="mob-card-actions">
              <slot name="actions" :row="row" />
            </footer>
          </article>
        </div>
      </n-spin>
    </div>

    <!-- Full-Width & Full-Height Auto-Resizing vxe-table (Desktop Default + Mobile Table Mode) -->
    <div
      v-else
      ref="frameRef"
      class="grid-frame surface-card"
      role="region"
      tabindex="0"
      aria-label="数据台账表格区域"
    >
      <n-spin :show="loading" class="grid-spin">
        <vxe-table
          ref="tableRef"
          border
          stripe
          auto-resize
          show-overflow="title"
          show-header-overflow="title"
          keep-source
          size="small"
          :height="frameHeight"
          :data="rows"
          :tooltip-config="{ mode: 'title' }"
          :column-config="{ resizable: true }"
          :row-config="{ isHover: true, isCurrent: true, keyField: 'id' }"
          :scroll-y="{ enabled: true, gt: 40 }"
          :edit-config="canWrite ? { trigger: 'dblclick', mode: 'cell', showStatus: true, autoClear: true } : undefined"
          @checkbox-change="syncSelection"
          @checkbox-all="syncSelection"
          @edit-closed="onEditClosed"
          @cell-click="onCellClick"
        >
          <vxe-column type="checkbox" width="44" :fixed="isMobile ? undefined : 'left'" align="center" />
          <vxe-column
            v-for="col in columns"
            :key="col.field"
            :field="col.field"
            :title="col.title"
            :width="col.width || 140"
            :min-width="100"
            :fixed="isMobile ? undefined : col.fixed"
            :align="col.field === 'purchase_cost' ? 'right' : 'left'"
            :formatter="col.field === 'purchase_cost' ? formatCurrency : undefined"
            :sortable="true"
            :edit-render="canWrite && col.editable !== false && !col.isRef ? (col.options && col.options.length ? { autofocus: 'input' } : { name: 'input' }) : undefined"
          >
            <template v-if="col.isRef" #header>
              <span class="ref-col-head" title="实时引用自资产主表，随主资产同步更新">
                <span class="ref-dot" aria-hidden="true" />
                <span>{{ col.title }}</span>
              </span>
            </template>
            <template v-if="col.isRef" #default="{ row }">
              <span v-if="row[col.field]" class="ref-cell-val">{{ row[col.field] }}</span>
              <span v-else class="ref-cell-empty">—</span>
            </template>
            <template v-if="canWrite && col.editable !== false && !col.isRef && col.options && col.options.length" #edit="{ row }">
              <input
                v-model="row[col.field]"
                :list="`dl-${col.field}`"
                class="vxe-default-input"
                type="text"
                autocomplete="off"
              />
            </template>
          </vxe-column>
          <vxe-column
            v-if="$slots.actions && rows.length > 0"
            title="操作"
            :width="actionWidth"
            :fixed="isMobile ? undefined : 'right'"
            align="center"
          >
            <template #default="{ row }">
              <slot name="actions" :row="row" />
            </template>
          </vxe-column>
          <template #empty>
            <div class="empty-box">
              <div class="empty-title">{{ emptyText || '当前筛选条件下暂无记录' }}</div>
              <n-button v-if="canWrite && canCreate" size="small" type="primary" @click="$emit('create')">+ 新增第一条记录</n-button>
            </div>
          </template>
        </vxe-table>
      </n-spin>
    </div>

    <datalist v-for="col in columns.filter((c) => c.options && c.options.length)" :key="`dl-${col.field}`" :id="`dl-${col.field}`">
      <option v-for="opt in col.options" :key="opt" :value="opt" />
    </datalist>

    <!-- Real Server-Side Pagination Bar (Supports >200 Records on Desktop & Mobile) -->
    <div v-if="showPagination && total > 0" class="grid-pager surface-card">
      <span class="pager-info mono tnum">
        第 {{ page }} / {{ Math.max(1, Math.ceil(total / pageSize)) }} 页 · 共 {{ total }} 条
      </span>
      <n-pagination
        :page="page"
        :page-size="pageSize"
        :item-count="total"
        :page-sizes="[20, 50, 100, 200]"
        :show-size-picker="!isMobile"
        :page-slot="isMobile ? 5 : 7"
        size="small"
        @update:page="(p) => $emit('update:page', p)"
        @update:page-size="(ps) => $emit('update:page-size', ps)"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { NButton, NInput, NPagination, NSpin, useDialog, useMessage } from 'naive-ui'
import { useMobile } from '@/composables/useMobile'
import { requestScan } from '@/composables/useScanner'

export interface GridColumn {
  field: string
  title: string
  width?: number
  options?: string[]
  fixed?: 'left' | 'right'
  editable?: boolean
  isRef?: boolean
}

export interface SavedViewItem {
  key: string
  label: string
}

const props = withDefaults(
  defineProps<{
    rows: Record<string, any>[]
    columns: GridColumn[]
    total: number
    page?: number
    pageSize?: number
    showPagination?: boolean
    saveRow?: (row: Record<string, any>, fields: string[]) => Promise<void>
    loading?: boolean
    canWrite?: boolean
    canCreate?: boolean
    emptyText?: string
    isAdmin?: boolean
    savedViews?: SavedViewItem[]
    actionWidth?: number
  }>(),
  {
    page: 1,
    pageSize: 50,
    showPagination: true,
    saveRow: undefined,
    loading: false,
    canWrite: false,
    canCreate: true,
    emptyText: '',
    isAdmin: false,
    savedViews: () => [],
    actionWidth: 248,
  }
)

const emit = defineEmits<{
  (e: 'search', keyword: string): void
  (e: 'view-change', key: string): void
  (e: 'refresh'): void
  (e: 'create'): void
  (e: 'cell-save', payload: { row: Record<string, any>; field: string; value: any }): void
  (e: 'batch-delete', ids: number[]): void
  (e: 'update:page', page: number): void
  (e: 'update:page-size', pageSize: number): void
}>()

const message = useMessage()
const dialog = useDialog()
const { isMobile } = useMobile()

const tableRef = ref<any>(null)
const frameRef = ref<HTMLElement | null>(null)
const searchRef = ref<any>(null)
const keyword = ref('')
const activeView = ref(props.savedViews?.[0]?.key || '')
const selectedIds = ref<number[]>([])
const focusedCell = ref<{ row: any; rowIndex: number; colIndex: number } | null>(null)
const frameHeight = ref(520)
const mobileViewMode = ref<'cards' | 'table'>('cards')
const expandedCards = reactive<Record<number | string, boolean>>({})
let ro: ResizeObserver | null = null

const showCardMode = computed(() => isMobile.value && mobileViewMode.value === 'cards')

const MONO_FIELDS = new Set(['asset_tag', 'serial_number', 'purchase_date', 'purchase_cost', 'warranty_months', 'hostname', 'ip_address'])
const HEADER_SKIP_FIELDS = new Set(['asset_tag', 'status', 'name'])

function isMonoField(field: string): boolean {
  return MONO_FIELDS.has(field)
}

function statusTone(status: any): string {
  const s = String(status || '')
  if (s === '在库') return 'ready'
  if (s === '已领用') return 'assigned'
  if (s === '借用中') return 'loan'
  if (s === '维修中' || s === '待回收') return 'warn'
  if (s === '已报废') return 'scrap'
  return 'neutral'
}

function cardPrimaryValue(row: Record<string, any>): string {
  if (row.asset_tag) return String(row.asset_tag)
  const first = props.columns[0]
  if (first && row[first.field]) return String(row[first.field])
  return `#${row.id ?? '—'}`
}

function cardSubtitle(row: Record<string, any>): string {
  const parts: string[] = []
  if (row.name) parts.push(String(row.name))
  const bm = [row.brand, row.model].filter(Boolean).join(' ')
  if (bm && (!row.name || !String(row.name).includes(bm))) parts.push(bm)
  if (!parts.length && row.hostname) parts.push(String(row.hostname))
  if (!parts.length && props.columns[1] && props.columns[1].field !== 'status') {
    const v = row[props.columns[1].field]
    if (v) parts.push(`${props.columns[1].title}: ${v}`)
  }
  return parts.join(' · ')
}

function cardDetailCols(row: Record<string, any>): GridColumn[] {
  const primaryField = row.asset_tag ? 'asset_tag' : props.columns[0]?.field
  return props.columns.filter((c) => c.field !== primaryField && !HEADER_SKIP_FIELDS.has(c.field))
}

function visibleCardCols(row: Record<string, any>): GridColumn[] {
  const cols = cardDetailCols(row)
  if (expandedCards[row.id]) return cols
  // Prioritize non-empty & ref columns in the top 6 preview slots
  const nonEmpty = cols.filter((c) => row[c.field] !== null && row[c.field] !== undefined && String(row[c.field]).trim() !== '')
  const pool = nonEmpty.length >= 4 ? nonEmpty : cols
  return pool.slice(0, 6)
}

function hiddenCardColCount(row: Record<string, any>): number {
  const all = cardDetailCols(row)
  return Math.max(0, all.length - 6)
}

function toggleCardExpand(id: number | string) {
  expandedCards[id] = !expandedCards[id]
}

function toggleMobileSelect(id: number) {
  const idx = selectedIds.value.indexOf(id)
  if (idx >= 0) selectedIds.value.splice(idx, 1)
  else selectedIds.value.push(id)
}

function formatCardValue(col: GridColumn, val: any): string {
  if (col.field === 'purchase_cost') return formatCurrency({ cellValue: val })
  if (val === null || val === undefined || String(val).trim() === '') return '—'
  return String(val)
}

async function onScanSearch() {
  const code = await requestScan({
    title: '扫码搜索台账',
    placeholder: '扫入固资号或 SN 立即定位...',
  })
  if (!code) return
  keyword.value = code
  emit('search', code)
}

function switchToMobileTable() {
  mobileViewMode.value = 'table'
  nextTick(() => {
    observeFrame()
    updateFrameSize()
  })
}

function formatCurrency({ cellValue }: { cellValue: any }) {
  if (cellValue === null || cellValue === undefined || cellValue === '') return '—'
  const num = Number(cellValue)
  if (!Number.isFinite(num)) return String(cellValue)
  return `¥${num.toLocaleString('zh-CN')}`
}

function updateFrameSize() {
  if (!frameRef.value) return
  const h = Math.max(280, Math.floor(frameRef.value.clientHeight))
  if (h !== frameHeight.value) {
    frameHeight.value = h
  }
  nextTick(() => {
    tableRef.value?.recalculate?.(true)
  })
}

function observeFrame() {
  ro?.disconnect()
  if (frameRef.value && typeof ResizeObserver !== 'undefined') {
    ro = new ResizeObserver(updateFrameSize)
    ro.observe(frameRef.value)
  }
}

function selectView(key: string) {
  activeView.value = key
  emit('view-change', key)
}

watch(
  () => props.rows,
  (val) => {
    nextTick(() => {
      tableRef.value?.reloadData?.(val || [])
      selectedIds.value = []
    })
  }
)

watch(showCardMode, (cards) => {
  if (!cards) {
    nextTick(() => {
      observeFrame()
      updateFrameSize()
    })
  }
})

function syncSelection() {
  const $t = tableRef.value
  if (!$t) return
  const recs = $t.getCheckboxRecords() || []
  selectedIds.value = recs.map((r: any) => Number(r.id)).filter(Boolean)
}

function onCellClick({ row, rowIndex, column }: any) {
  const field = column?.field
  if (!field) return
  const colIndex = props.columns.findIndex((c) => c.field === field)
  if (colIndex >= 0) {
    focusedCell.value = { row, rowIndex, colIndex }
  }
}

function onEditClosed({ row, column }: any) {
  const field = column?.field
  if (!field) return
  const $t = tableRef.value
  if ($t?.isUpdateByRow?.(row, field)) {
    emit('cell-save', { row, field, value: row[field] })
  }
}

async function onClipboardPaste(e: ClipboardEvent) {
  if (!props.canWrite || !focusedCell.value) return
  const tag = (document.activeElement?.tagName || '').toUpperCase()
  if (tag === 'INPUT' || tag === 'TEXTAREA') return
  const raw = e.clipboardData?.getData('text/plain') || ''
  if (!raw.trim()) return

  const lines = raw.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n').filter((l) => l.length > 0)
  if (!lines.length) return
  e.preventDefault()

  // Use visually sorted table rows instead of unsorted props.rows
  const visibleRows: Record<string, any>[] =
    tableRef.value?.getTableData?.()?.visibleData || props.rows
  let startR = focusedCell.value.row
    ? visibleRows.indexOf(focusedCell.value.row)
    : focusedCell.value.rowIndex
  if (startR < 0 && focusedCell.value.row?.id != null) {
    startR = visibleRows.findIndex((r) => r.id === focusedCell.value?.row?.id)
  }
  if (startR < 0) startR = focusedCell.value.rowIndex
  const startC = focusedCell.value.colIndex

  // Aggregate changes per row first to eliminate concurrent PUT overwrites
  const pendingRows: Array<{
    row: Record<string, any>
    changes: Array<{ field: string; oldVal: any; newVal: string }>
  }> = []

  lines.forEach((line, dr) => {
    const cells = line.split('\t')
    const targetRow = visibleRows[startR + dr]
    if (!targetRow) return
    const rowChanges: Array<{ field: string; oldVal: any; newVal: string }> = []
    cells.forEach((val, dc) => {
      const col = props.columns[startC + dc]
      if (!col || col.editable === false || col.isRef) return
      const trimmed = val.trim()
      const oldVal = targetRow[col.field]
      if (String(oldVal ?? '') !== trimmed) {
        rowChanges.push({ field: col.field, oldVal, newVal: trimmed })
      }
    })
    if (rowChanges.length) {
      pendingRows.push({ row: targetRow, changes: rowChanges })
    }
  })

  if (!pendingRows.length) return

  let okCells = 0
  let failedRows = 0
  for (const item of pendingRows) {
    for (const ch of item.changes) {
      item.row[ch.field] = ch.newVal
    }
    if (props.saveRow) {
      try {
        await props.saveRow(
          item.row,
          item.changes.map((c) => c.field)
        )
        okCells += item.changes.length
      } catch (err: any) {
        // Roll back this row on failure
        for (const ch of item.changes) {
          item.row[ch.field] = ch.oldVal
        }
        failedRows += 1
        message.error(`行 ${item.row.asset_tag || item.row.id || ''} 粘贴保存失败：${err?.message || '请求错误'}`)
      }
    } else {
      for (const ch of item.changes) {
        emit('cell-save', { row: item.row, field: ch.field, value: ch.newVal })
      }
      okCells += item.changes.length
    }
  }

  if (failedRows === 0 && okCells > 0) {
    message.success(`已按当前视图顺序粘贴并保存 ${pendingRows.length} 行（${okCells} 个单元格）`)
  } else if (okCells > 0) {
    message.warning(`部分保存成功：已保存 ${okCells} 个单元格，${failedRows} 行失败已自动回滚`)
  }
}

function handleBatchDelete() {
  if (!selectedIds.value.length) return
  const ids = [...selectedIds.value]
  dialog.warning({
    title: '确认批量删除',
    content: `即将永久删除选中的 ${ids.length} 条记录，此操作不可撤销。是否继续？`,
    positiveText: '确认删除',
    negativeText: '取消',
    onPositiveClick: () => {
      emit('batch-delete', ids)
      selectedIds.value = []
    },
  })
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const tag = (document.activeElement?.tagName || '').toUpperCase()
    if (tag === 'INPUT' || tag === 'TEXTAREA') return
    e.preventDefault()
    searchRef.value?.focus?.()
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', updateFrameSize)
  observeFrame()
  nextTick(updateFrameSize)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', updateFrameSize)
  ro?.disconnect()
})
</script>

<style scoped>
.excel-shell {
  width: 100%;
  height: var(--excel-shell-h, calc(100dvh - 114px));
  min-height: 400px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.excel-shell.is-mobile-cards {
  height: auto;
  min-height: 0;
}

.excel-toolbar {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 10px 14px;
  flex-shrink: 0;
}

.toolbar-left,
.toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.search-box-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
}
.grid-search-input {
  width: 260px;
}
.scan-inline-btn {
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
  transition: background-color var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.scan-inline-btn:hover {
  background: var(--ef-yellow);
  color: #141414;
  border-color: var(--ef-yellow);
}

.meta-hint {
  font-size: 12px;
  color: var(--muted);
  margin-right: 4px;
}
.meta-hint strong {
  color: var(--ink);
  font-weight: 600;
}

.mob-mode-toggle {
  display: inline-flex;
  border: 1px solid var(--border-strong);
  background: var(--bg-subtle);
}
.mob-mode-btn {
  min-height: 28px;
  padding: 0 10px;
  border: none;
  background: transparent;
  color: var(--text-2);
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
}
.mob-mode-btn.active {
  background: var(--accent);
  color: var(--accent-ink);
  font-weight: 800;
}

.views-strip {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  flex-shrink: 0;
  padding: 6px 10px;
  border: 1px solid var(--border);
}
.views-lbl {
  font-size: 11px;
  letter-spacing: 0.1em;
  color: var(--muted);
  margin-right: 4px;
}
.view-chip {
  height: 26px;
  padding: 0 12px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--text-2);
  font-size: 12px;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out), border-color var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.view-chip:hover {
  color: var(--ink);
  border-color: var(--border-strong);
}
.view-chip.active {
  background: var(--ef-yellow);
  border-color: var(--ef-yellow);
  color: #141414;
  font-weight: 700;
}

/* Mobile Industrial Card Stream */
.mob-cards-stage {
  width: 100%;
}
.mob-card-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.mob-card {
  padding: 12px 13px;
  border-left: 3px solid var(--ef-yellow);
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.mob-card.st-ready { border-left-color: var(--success); }
.mob-card.st-assigned { border-left-color: #38bdf8; }
.mob-card.st-loan { border-left-color: var(--ef-yellow); }
.mob-card.st-warn { border-left-color: var(--warn); }
.mob-card.st-scrap { border-left-color: var(--danger); }

.mob-card-hd {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.mob-card-id-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.mob-chk-lbl {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  min-height: 24px;
}
.mob-chk-lbl input {
  width: 16px;
  height: 16px;
  accent-color: var(--ef-yellow);
}
.mob-card-tag {
  font-size: 14px;
  font-weight: 800;
  color: var(--ink);
  letter-spacing: 0.02em;
  overflow-wrap: anywhere;
}
.mob-status-pill {
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 700;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--ink);
  white-space: nowrap;
  flex-shrink: 0;
}
.mob-status-pill.tone-ready {
  color: var(--success);
  background: var(--success-bg);
  border-color: color-mix(in srgb, var(--success) 40%, transparent);
}
.mob-status-pill.tone-assigned {
  color: #38bdf8;
  background: rgba(56, 189, 248, 0.12);
  border-color: rgba(56, 189, 248, 0.35);
}
.mob-status-pill.tone-warn,
.mob-status-pill.tone-loan {
  color: var(--warn);
  background: var(--warn-bg);
  border-color: color-mix(in srgb, var(--warn) 40%, transparent);
}
.mob-status-pill.tone-scrap {
  color: var(--danger);
  background: var(--danger-bg);
  border-color: color-mix(in srgb, var(--danger) 40%, transparent);
}

.mob-card-sub {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
  line-height: 1.35;
}

.mob-card-kv {
  margin: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px 12px;
  padding-top: 8px;
  border-top: 1px dashed var(--border);
}
.mob-kv-item {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.mob-kv-item dt {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 10.5px;
  color: var(--muted);
}
.mob-kv-item dd {
  margin: 0;
  font-size: 12.5px;
  color: var(--ink);
  font-weight: 500;
  overflow-wrap: break-word;
}

.mob-expand-btn {
  align-self: flex-start;
  padding: 4px 8px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 11px;
  cursor: pointer;
}

.mob-card-actions {
  padding-top: 9px;
  border-top: 1px solid var(--border);
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.mob-card-actions :deep(.n-space) {
  flex-wrap: wrap !important;
  justify-content: flex-start !important;
  gap: 6px !important;
}
.mob-card-actions :deep(.n-button) {
  min-height: 32px;
  padding: 0 11px;
  font-size: 12px;
}

.grid-frame {
  flex: 1;
  width: 100%;
  min-height: 280px;
  overflow: hidden;
}
.grid-spin {
  width: 100%;
  height: 100%;
}

.empty-box {
  padding: 36px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}
.empty-title {
  font-size: 13px;
  color: var(--muted);
  text-align: center;
}

.ref-col-head {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--info, #38bdf8);
}
.ref-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--info, #38bdf8);
  flex-shrink: 0;
}
.ref-cell-val {
  display: inline-block;
  color: var(--ink);
  font-weight: 500;
  border-left: 2px solid color-mix(in srgb, var(--info, #38bdf8) 55%, transparent);
  padding-left: 6px;
}
.ref-cell-empty {
  color: var(--muted);
  opacity: 0.65;
}
.grid-pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 14px;
  flex-shrink: 0;
}
.pager-info {
  font-size: 11.5px;
  color: var(--muted);
}

@media (max-width: 768px) {
  .excel-toolbar {
    padding: 10px 10px;
    gap: 8px;
  }
  .toolbar-left {
    width: 100%;
  }
  .search-box-wrap {
    flex: 1;
    min-width: 0;
  }
  .grid-search-input {
    width: 100%;
    flex: 1;
    min-width: 0;
  }
  .scan-inline-btn {
    width: 34px;
    height: 32px;
  }
  .toolbar-right {
    width: 100%;
    justify-content: space-between;
  }
  .desktop-only-hint {
    display: none;
  }
  .views-strip {
    flex-wrap: nowrap;
    overflow-x: auto;
    scrollbar-width: none;
  }
  .views-strip::-webkit-scrollbar {
    display: none;
  }
  .view-chip {
    flex-shrink: 0;
    min-height: 32px;
  }
  .excel-shell:not(.is-mobile-cards) {
    height: calc(100dvh - 196px);
    min-height: 360px;
  }
}
</style>
