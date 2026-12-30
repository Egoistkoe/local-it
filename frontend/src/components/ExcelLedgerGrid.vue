<template>
  <div class="excel-shell" @paste="onClipboardPaste">
    <!-- Clean Toolbar Bar -->
    <div class="excel-toolbar surface-card">
      <div class="toolbar-left">
        <n-input
          ref="searchRef"
          v-model:value="keyword"
          size="small"
          clearable
          placeholder="搜索资产号 / 关键词... (按 / 聚焦)"
          style="width: 280px"
          @keyup.enter="$emit('search', keyword)"
          @clear="$emit('search', '')"
        />
        <n-button size="small" type="primary" @click="$emit('search', keyword)">查询</n-button>
        <slot name="toolbar-extra" />
      </div>

      <div class="toolbar-right">
        <span class="meta-hint tnum">
          共 <strong>{{ total }}</strong> 条 · 双击单元格直改 · 支持 Excel 粘贴
        </span>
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

    <!-- Full-Width & Full-Height Auto-Resizing vxe-table -->
    <div ref="frameRef" class="grid-frame surface-card">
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
          <vxe-column type="checkbox" width="44" fixed="left" align="center" />
          <vxe-column
            v-for="col in columns"
            :key="col.field"
            :field="col.field"
            :title="col.title"
            :width="col.width || 140"
            :min-width="100"
            :fixed="col.fixed"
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
          <vxe-column v-if="$slots.actions && rows.length > 0" title="操作" :width="actionWidth" fixed="right" align="center">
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
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { NButton, NInput, NSpin, useDialog, useMessage } from 'naive-ui'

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
    loading?: boolean
    canWrite?: boolean
    canCreate?: boolean
    emptyText?: string
    isAdmin?: boolean
    savedViews?: SavedViewItem[]
    actionWidth?: number
  }>(),
  {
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
}>()

const message = useMessage()
const dialog = useDialog()
const tableRef = ref<any>(null)
const frameRef = ref<HTMLElement | null>(null)
const searchRef = ref<any>(null)
const keyword = ref('')
const activeView = ref(props.savedViews?.[0]?.key || '')
const selectedIds = ref<number[]>([])
const focusedCell = ref<{ rowIndex: number; colIndex: number } | null>(null)
const frameHeight = ref(520)
let ro: ResizeObserver | null = null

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

function syncSelection() {
  const $t = tableRef.value
  if (!$t) return
  const recs = $t.getCheckboxRecords() || []
  selectedIds.value = recs.map((r: any) => Number(r.id)).filter(Boolean)
}

function onCellClick({ rowIndex, column }: any) {
  const field = column?.field
  if (!field) return
  const colIndex = props.columns.findIndex((c) => c.field === field)
  if (colIndex >= 0) {
    focusedCell.value = { rowIndex, colIndex }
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

function onClipboardPaste(e: ClipboardEvent) {
  if (!props.canWrite || !focusedCell.value) return
  const tag = (document.activeElement?.tagName || '').toUpperCase()
  if (tag === 'INPUT' || tag === 'TEXTAREA') return
  const raw = e.clipboardData?.getData('text/plain') || ''
  if (!raw.trim()) return

  const lines = raw.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n').filter((l) => l.length > 0)
  if (!lines.length) return
  e.preventDefault()

  let updatedCount = 0
  const { rowIndex: startR, colIndex: startC } = focusedCell.value
  lines.forEach((line, dr) => {
    const cells = line.split('\t')
    const targetRow = props.rows[startR + dr]
    if (!targetRow) return
    cells.forEach((val, dc) => {
      const col = props.columns[startC + dc]
      if (!col || col.editable === false || col.isRef) return
      const trimmed = val.trim()
      if (String(targetRow[col.field] ?? '') !== trimmed) {
        targetRow[col.field] = trimmed
        emit('cell-save', { row: targetRow, field: col.field, value: trimmed })
        updatedCount++
      }
    })
  })
  if (updatedCount > 0) {
    message.success(`已从剪贴板批量粘贴并提交 ${updatedCount} 个单元格`)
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
  if (frameRef.value && typeof ResizeObserver !== 'undefined') {
    ro = new ResizeObserver(updateFrameSize)
    ro.observe(frameRef.value)
  }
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

.meta-hint {
  font-size: 12px;
  color: var(--muted);
  margin-right: 4px;
}
.meta-hint strong {
  color: var(--ink);
  font-weight: 600;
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
}
.ref-col-head {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--info);
}
.ref-dot {
  width: 6px;
  height: 6px;
  background: var(--info);
  display: inline-block;
  flex-shrink: 0;
}
.ref-cell-val {
  display: inline-block;
  padding: 0 5px;
  border-left: 2px solid var(--info);
  background: var(--bg-subtle);
  color: var(--ink);
  font-size: 12px;
  line-height: 1.5;
}
.ref-cell-empty {
  color: var(--muted);
}
</style>
