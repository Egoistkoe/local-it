<template>
  <div class="ops-tab-wrap">
    <!-- Top Mini KPI + Search + Action Bar -->
    <div class="ops-bar surface-card">
      <div class="ops-bar-l">
        <n-input
          v-model:value="q"
          size="small"
          clearable
          :placeholder="mode === 'maintenance' ? '搜索资产号 / 故障 / 服务商...' : '搜索资产号 / 借用人 / 部门...'"
          class="ops-search-input"
          @keyup.enter="load"
          @clear="load"
        />
        <n-button size="small" secondary @click="load">查询</n-button>

        <div v-if="mode === 'maintenance'" class="ops-kpis mono tnum">
          <span>维修中 <b>{{ stats.active || 0 }}</b></span>
          <span>待处理 <b>{{ stats.pending || 0 }}</b></span>
          <span>已完成 <b>{{ stats.done || 0 }}</b></span>
          <span>累计费用 <b>¥{{ Number(stats.total_cost || 0).toLocaleString() }}</b></span>
        </div>
        <div v-else class="ops-kpis mono tnum">
          <span>借用中 <b>{{ stats.active || 0 }}</b></span>
          <span :class="{ danger: (stats.overdue || 0) > 0 }">逾期 <b>{{ stats.overdue || 0 }}</b></span>
          <span>已归还 <b>{{ stats.returned || 0 }}</b></span>
        </div>
      </div>

      <div class="ops-bar-r">
        <n-button v-if="store.canWrite" size="small" type="primary" @click="openCreate()">
          {{ mode === 'maintenance' ? '+ 登记送修' : '+ 登记借用' }}
        </n-button>
        <n-button size="small" secondary @click="load">刷新</n-button>
      </div>
    </div>

    <!-- Mobile Ops Card Stream (<= 768px) -->
    <div v-if="isMobile" class="ops-mob-list">
      <div v-if="!rows.length && !loading" class="surface-card ops-mob-empty">
        暂无{{ mode === 'maintenance' ? '维修' : '借用' }}记录
      </div>
      <article v-for="r in rows" :key="r.id" class="surface-card ops-mob-card">
        <header class="ops-mob-hd">
          <span class="ops-mob-tag mono">{{ r.asset_tag || '—' }}</span>
          <n-tag
            size="small"
            :type="
              mode === 'maintenance'
                ? (r.status === '已完成' ? 'success' : (r.status === '无法修复' ? 'error' : 'warning'))
                : (r.status === '已归还' ? 'success' : (isOverdue(r) ? 'error' : 'info'))
            "
          >
            {{ r.status }}
          </n-tag>
        </header>

        <template v-if="mode === 'maintenance'">
          <div class="ops-mob-main">{{ r.issue_desc || '无故障描述' }}</div>
          <dl class="ops-mob-kv">
            <div><dt>服务商</dt><dd>{{ r.vendor || '—' }}</dd></div>
            <div><dt>费用</dt><dd class="mono tnum">¥{{ Number(r.cost || 0).toLocaleString('zh-CN') }}</dd></div>
            <div><dt>登记人</dt><dd>{{ r.reported_by || '—' }}</dd></div>
          </dl>
          <footer v-if="store.canWrite || store.isAdmin" class="ops-mob-acts">
            <n-button v-if="store.canWrite && (r.status === '维修中' || r.status === '待处理')" size="small" type="success" secondary @click="finishMt(r, '已完成')">完修入库</n-button>
            <n-button v-if="store.canWrite && (r.status === '维修中' || r.status === '待处理')" size="small" type="error" secondary @click="finishMt(r, '无法修复')">转报废</n-button>
            <n-button v-if="store.isAdmin" size="small" type="error" secondary @click="removeRow(r)">删除</n-button>
          </footer>
        </template>

        <template v-else>
          <div class="ops-mob-main">
            借用人：<b>{{ r.borrower || '—' }}</b>
            <span v-if="r.department" class="ops-mob-dept"> · {{ r.department }}</span>
          </div>
          <dl class="ops-mob-kv">
            <div>
              <dt>预计归还</dt>
              <dd :class="{ 'ops-overdue': isOverdue(r) }" class="mono">
                {{ String(r.expected_return_date || '').slice(0, 10) || '—' }}{{ isOverdue(r) ? ' (逾期)' : '' }}
              </dd>
            </div>
            <div><dt>备注</dt><dd>{{ r.note || '—' }}</dd></div>
          </dl>
          <footer v-if="store.canWrite || store.isAdmin" class="ops-mob-acts">
            <n-button v-if="store.canWrite && r.status === '借用中'" size="small" type="primary" secondary @click="returnLoan(r)">确认归还</n-button>
            <n-button v-if="store.isAdmin" size="small" type="error" secondary @click="removeRow(r)">删除</n-button>
          </footer>
        </template>
      </article>
    </div>

    <!-- Desktop Table -->
    <div v-else class="ops-table-box surface-card">
      <n-data-table
        :columns="mode === 'maintenance' ? mtCols : loanCols"
        :data="rows"
        size="small"
        :bordered="false"
        :loading="loading"
        :pagination="{ pageSize: 20 }"
      />
    </div>

    <!-- Endfield Slide-Over Create Drawer -->
    <n-drawer v-model:show="showCreate" :width="opsDrawerW" placement="right">
      <div class="ef-drawer-shell">
        <div class="ef-drawer-prism" />
        <header class="ef-drawer-head ef-stripes">
          <div>
            <div class="ef-drawer-eyebrow mono">
              <span class="ef-sq" />
              {{ mode === 'maintenance' ? 'OPS // MAINTENANCE' : 'OPS // LOAN RECORD' }}
            </div>
            <h3 class="ef-drawer-title">{{ mode === 'maintenance' ? '登记设备送修' : '登记临时借用' }}</h3>
          </div>
          <button type="button" class="ef-drawer-close" @click="showCreate = false">×</button>
        </header>

        <form id="ops-create-form" class="ef-drawer-body" @submit.prevent="submitCreate">
          <template v-if="mode === 'maintenance'">
            <div class="ef-cell">
              <label class="ef-lbl">选择已登记设备 <span class="req-star">*</span></label>
              <n-select
                :value="mtForm.asset_tag || null"
                size="small"
                filterable
                remote
                clearable
                :loading="assetSearching"
                :options="assetOptions"
                placeholder="搜索固资号 / SN / 名称 / 领用人选择已有设备..."
                @search="searchAssets"
                @focus="() => { if (!assetPool.length) searchAssets('') }"
                @update:value="(v) => { mtForm.asset_tag = v == null ? '' : String(v) }"
              />
              <div v-if="selectedAsset" class="picked-asset-card mono">
                <span><b>{{ selectedAsset.name || selectedAsset.model || selectedAsset.asset_tag }}</b></span>
                <span>SN: {{ selectedAsset.serial_number || '—' }}</span>
                <span>当前状态: <b>{{ selectedAsset.status }}</b></span>
                <span v-if="selectedAsset.employee_name">领用人: {{ selectedAsset.employee_name }}</span>
              </div>
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">故障描述 <span class="req-star">*</span></label>
              <n-input v-model:value="mtForm.issue_desc" type="textarea" :rows="3" size="small" placeholder="例如：屏幕花屏 / 电池鼓包无法开机" />
            </div>
            <div class="ef-two">
              <div class="ef-cell">
                <label class="ef-lbl">维修服务商</label>
                <n-input v-model:value="mtForm.vendor" size="small" placeholder="官方售后 / 内部IT" />
              </div>
              <div class="ef-cell">
                <label class="ef-lbl">预估费用 (¥)</label>
                <n-input v-model:value="mtForm.cost" size="small" placeholder="0" />
              </div>
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">初始状态</label>
              <n-select
                v-model:value="mtForm.status"
                size="small"
                :options="[
                  { label: '维修中（自动将资产设为维修中）', value: '维修中' },
                  { label: '待处理（自动将资产设为维修中）', value: '待处理' },
                ]"
              />
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">备注</label>
              <n-input v-model:value="mtForm.notes" size="small" placeholder="可选备注" />
            </div>
          </template>

          <template v-else>
            <div class="ef-cell">
              <label class="ef-lbl">选择在库设备 <span class="req-star">*</span></label>
              <n-select
                :value="loanForm.asset_tag || null"
                size="small"
                filterable
                remote
                clearable
                :loading="assetSearching"
                :options="assetOptions"
                placeholder="仅显示「在库」可借设备，可搜固资号 / SN / 名称..."
                @search="searchAssets"
                @focus="() => { if (!assetPool.length) searchAssets('') }"
                @update:value="(v) => { loanForm.asset_tag = v == null ? '' : String(v) }"
              />
              <div v-if="selectedAsset" class="picked-asset-card mono">
                <span><b>{{ selectedAsset.name || selectedAsset.model || selectedAsset.asset_tag }}</b></span>
                <span>SN: {{ selectedAsset.serial_number || '—' }}</span>
                <span>当前状态: <b>{{ selectedAsset.status }}</b></span>
                <span v-if="selectedAsset.location">位置: {{ selectedAsset.location }}</span>
              </div>
            </div>
            <div class="ef-two">
              <div class="ef-cell">
                <label class="ef-lbl">借用人 <span class="req-star">*</span></label>
                <n-select
                  :value="loanForm.borrower || null"
                  size="small"
                  filterable
                  tag
                  clearable
                  :options="empSelectOptions"
                  placeholder="搜索员工或直接输入姓名"
                  @update:value="onLoanEmpPick"
                />
              </div>
              <div class="ef-cell">
                <label class="ef-lbl">所属部门</label>
                <n-input v-model:value="loanForm.department" size="small" placeholder="选员工自动带出" />
              </div>
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">预计归还日期</label>
              <n-input v-model:value="loanForm.expected_return_date" :input-props="{ type: 'date' }" size="small" />
            </div>
            <div class="ef-cell">
              <label class="ef-lbl">借用事由 / 备注</label>
              <n-input v-model:value="loanForm.note" type="textarea" :rows="3" size="small" placeholder="例如：出差临时借用 / 会议演示" />
            </div>
          </template>
        </form>

        <footer class="ef-drawer-foot">
          <button type="button" class="ef-btn-ghost" @click="showCreate = false">取消</button>
          <button type="submit" form="ops-create-form" class="ef-btn-primary" :disabled="submitting">
            {{ submitting ? '提交中...' : '确认提交' }}
          </button>
        </footer>
      </div>
    </n-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, h, onMounted, reactive, ref, watch } from 'vue'
import { NButton, NDataTable, NDrawer, NInput, NSelect, NSpace, NTag, useDialog, useMessage } from 'naive-ui'
import { api, apiDelete, jsonPost, jsonPut } from '@/api/client'
import { useMobile } from '@/composables/useMobile'
import { useAppStore } from '@/stores/app'

const { isMobile, drawerWidth } = useMobile()
const opsDrawerW = drawerWidth(460)

const props = defineProps<{ mode: 'maintenance' | 'loans' }>()
const emit = defineEmits<{ (e: 'changed'): void }>()

const store = useAppStore()
const msg = useMessage()
const dialog = useDialog()

const q = ref('')
const loading = ref(false)
const submitting = ref(false)
const rows = ref<any[]>([])
const stats = ref<any>({})
const showCreate = ref(false)
const assetPool = ref<any[]>([])
const assetSearching = ref(false)
const empPool = ref<any[]>([])

const mtForm = reactive({ asset_tag: '', issue_desc: '', vendor: '', cost: '0', status: '维修中', notes: '' })
const loanForm = reactive({ asset_tag: '', borrower: '', department: '', expected_return_date: '', note: '' })

const empSelectOptions = computed(() =>
  empPool.value.map((e) => ({
    label: e.department ? `${e.name} · ${e.department}` : e.name,
    value: e.name,
  }))
)

const assetOptions = computed(() =>
  assetPool.value
    .filter((a) => {
      if (props.mode === 'loans') return a.status === '在库'
      return a.status !== '已报废' && a.status !== '维修中'
    })
    .map((a) => {
      const parts = [a.asset_tag, a.serial_number ? `SN:${a.serial_number}` : '', a.name || a.model || '', `[${a.status || '在库'}]`, a.employee_name || ''].filter(Boolean)
      return { label: parts.join(' · '), value: a.asset_tag }
    })
)

function onLoanEmpPick(name: string | null) {
  loanForm.borrower = String(name || '').trim()
  const emp = empPool.value.find((e) => e.name === loanForm.borrower)
  if (emp?.department) loanForm.department = emp.department
}

async function ensureEmployees() {
  if (empPool.value.length) return
  try {
    const d = await api('/api/employees')
    empPool.value = Array.isArray(d) ? d : (d.items || [])
  } catch (_) {}
}

const selectedAsset = computed(() => {
  const tag = props.mode === 'maintenance' ? mtForm.asset_tag : loanForm.asset_tag
  if (!tag) return null
  return assetPool.value.find((a) => a.asset_tag === tag) || null
})

async function searchAssets(kw = '') {
  assetSearching.value = true
  try {
    const statusParam = props.mode === 'loans' ? '&status=%E5%9C%A8%E5%BA%93' : ''
    const d = await api(`/api/assets?q=${encodeURIComponent(kw)}${statusParam}&page=1&page_size=50`)
    assetPool.value = d.items || []
  } catch (_) {
    // ignore
  } finally {
    assetSearching.value = false
  }
}

function getLocalTodayIso(): string {
  const T = (globalThis as any).Temporal
  if (T?.Now?.plainDateISO) {
    return String(T.Now.plainDateISO())
  }
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function isOverdue(row: any): boolean {
  if (row.status !== '借用中' || !row.expected_return_date) return false
  const due = String(row.expected_return_date).slice(0, 10)
  if (!/^\d{4}-\d{2}-\d{2}$/.test(due)) return false
  const T = (globalThis as any).Temporal
  if (T?.PlainDate?.from && T?.Now?.plainDateISO && T?.PlainDate?.compare) {
    try {
      return T.PlainDate.compare(T.PlainDate.from(due), T.Now.plainDateISO()) < 0
    } catch (_) {}
  }
  return due < getLocalTodayIso()
}

const mtCols = [
  { title: '资产编号', key: 'asset_tag', width: 135 },
  { title: '故障描述', key: 'issue_desc', ellipsis: { tooltip: true } },
  { title: '服务商', key: 'vendor', width: 148, ellipsis: { tooltip: true } },
  { title: '费用', key: 'cost', width: 92, align: 'right' as const, render: (r: any) => `¥${Number(r.cost || 0).toLocaleString('zh-CN')}` },
  {
    title: '状态',
    key: 'status',
    width: 90,
    render: (r: any) => h(NTag, { size: 'small', type: r.status === '已完成' ? 'success' : (r.status === '无法修复' ? 'error' : 'warning') }, () => r.status),
  },
  { title: '登记人', key: 'reported_by', width: 92 },
  {
    title: '操作',
    key: '_act',
    width: 210,
    render: (r: any) => {
      const btns: any[] = []
      if (store.canWrite && (r.status === '维修中' || r.status === '待处理')) {
        btns.push(
          h(NButton, { size: 'tiny', type: 'success', secondary: true, onClick: () => finishMt(r, '已完成') }, () => '完修入库'),
          h(NButton, { size: 'tiny', type: 'error', secondary: true, onClick: () => finishMt(r, '无法修复') }, () => '转报废')
        )
      }
      if (store.isAdmin) {
        btns.push(h(NButton, { size: 'tiny', type: 'error', secondary: true, onClick: () => removeRow(r) }, () => '删除'))
      }
      return h(NSpace, { size: 4 }, () => btns)
    },
  },
]

const loanCols = [
  { title: '资产编号', key: 'asset_tag', width: 135 },
  { title: '借用人', key: 'borrower', width: 100 },
  { title: '部门', key: 'department', width: 120 },
  {
    title: '预计归还',
    key: 'expected_return_date',
    width: 162,
    render: (r: any) => {
      const d = String(r.expected_return_date || '').slice(0, 10) || '—'
      return isOverdue(r)
        ? h('span', { style: 'color: var(--danger); font-weight: 700; white-space: nowrap;' }, `${d} (逾期)`)
        : h('span', { style: 'white-space: nowrap;' }, d)
    },
  },
  {
    title: '状态',
    key: 'status',
    width: 90,
    render: (r: any) => h(NTag, { size: 'small', type: r.status === '已归还' ? 'success' : (isOverdue(r) ? 'error' : 'info') }, () => r.status),
  },
  { title: '备注', key: 'note', ellipsis: { tooltip: true }, render: (r: any) => r.note || '—' },
  {
    title: '操作',
    key: '_act',
    width: 158,
    render: (r: any) => {
      const btns: any[] = []
      if (store.canWrite && r.status === '借用中') {
        btns.push(h(NButton, { size: 'tiny', type: 'primary', secondary: true, onClick: () => returnLoan(r) }, () => '确认归还'))
      }
      if (store.isAdmin) {
        btns.push(h(NButton, { size: 'tiny', type: 'error', secondary: true, onClick: () => removeRow(r) }, () => '删除'))
      }
      return h(NSpace, { size: 4 }, () => btns)
    },
  },
]

async function load() {
  loading.value = true
  try {
    const url = props.mode === 'maintenance'
      ? `/api/maintenance?q=${encodeURIComponent(q.value)}`
      : `/api/loans?q=${encodeURIComponent(q.value)}`
    const d = await api(url)
    rows.value = d.items || []
    stats.value = d.stats || {}
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    loading.value = false
  }
}

async function openCreate(prefillTag = '') {
  if (props.mode === 'maintenance') {
    Object.assign(mtForm, { asset_tag: prefillTag, issue_desc: '', vendor: '', cost: '0', status: '维修中', notes: '' })
  } else {
    Object.assign(loanForm, { asset_tag: prefillTag, borrower: '', department: '', expected_return_date: '', note: '' })
    ensureEmployees()
  }
  searchAssets(prefillTag)
  showCreate.value = true
}

function filterByTag(tag: string) {
  q.value = tag
  load()
}

async function submitCreate() {
  if (props.mode === 'maintenance') {
    if (!mtForm.asset_tag.trim() || !mtForm.issue_desc.trim()) {
      msg.warning('请填写资产编号和故障描述')
      return
    }
    const costRaw = String(mtForm.cost ?? '').trim()
    const parsedCost = costRaw === '' ? 0 : Number(costRaw)
    if (!Number.isFinite(parsedCost) || parsedCost < 0) {
      msg.warning('维修费用必须为非负有效数字')
      return
    }
    submitting.value = true
    try {
      await jsonPost('/api/maintenance', {
        asset_tag: mtForm.asset_tag.trim(),
        issue_desc: mtForm.issue_desc.trim(),
        vendor: mtForm.vendor.trim(),
        cost: parsedCost,
        status: mtForm.status,
        notes: mtForm.notes.trim(),
      })
      msg.success('已登记送修，资产状态已同步为「维修中」')
      showCreate.value = false
      await load()
      emit('changed')
    } catch (e: any) {
      msg.error(e.message)
    } finally {
      submitting.value = false
    }
    return
  }

  if (!loanForm.asset_tag.trim() || !loanForm.borrower.trim()) {
    msg.warning('请填写资产编号和借用人')
    return
  }
  submitting.value = true
  try {
    await jsonPost('/api/loans', {
      asset_tag: loanForm.asset_tag.trim(),
      borrower: loanForm.borrower.trim(),
      department: loanForm.department.trim(),
      expected_return_date: loanForm.expected_return_date.trim(),
      note: loanForm.note.trim(),
    })
    msg.success('已登记借用，资产状态已同步为「借用中」')
    showCreate.value = false
    await load()
    emit('changed')
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    submitting.value = false
  }
}

async function finishMt(r: any, nextStatus: string) {
  try {
    await jsonPut(`/api/maintenance/${r.id}`, { status: nextStatus })
    msg.success(nextStatus === '已完成' ? '已完修并自动恢复「在库」' : '已标记无法修复并转为「已报废」')
    await load()
    emit('changed')
  } catch (e: any) {
    msg.error(e.message)
  }
}

async function returnLoan(r: any) {
  try {
    await jsonPost(`/api/loans/${r.id}/return`, {})
    msg.success(`已确认归还，资产 ${r.asset_tag} 已恢复「在库」`)
    await load()
    emit('changed')
  } catch (e: any) {
    msg.error(e.message)
  }
}

function removeRow(r: any) {
  dialog.warning({
    title: '删除记录',
    content: `确认删除资产「${r.asset_tag}」的这条记录？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await apiDelete(props.mode === 'maintenance' ? `/api/maintenance/${r.id}` : `/api/loans/${r.id}`)
        msg.success('已删除')
        await load()
        emit('changed')
      } catch (e: any) { msg.error(e.message) }
    },
  })
}

watch(() => props.mode, () => { q.value = ''; load() })
defineExpose({ openCreate, filterByTag, load })
onMounted(load)
</script>

<style scoped>
.ops-tab-wrap {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.mt-substrip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
}
.sub-lbl {
  font-size: 10.5px;
  letter-spacing: 0.08em;
  color: var(--muted);
  margin-inline-end: 4px;
}
.sub-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 26px;
  padding: 0 11px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--text-2);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.sub-chip.active {
  background: var(--accent);
  color: var(--accent-ink);
  border-color: var(--accent);
  font-weight: 800;
}
.sub-cnt {
  font-size: 10.5px;
  opacity: 0.8;
}
.scrap-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 4px 10px;
}
.scrap-hint {
  font-size: 12px;
  color: var(--muted);
}
.ops-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 10px 14px;
}
.ops-bar-l,
.ops-bar-r {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.ops-kpis {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 12px;
  color: var(--text-2);
  margin-inline-start: 6px;
}
.ops-kpis b {
  color: var(--ink);
  font-weight: 700;
}
.ops-kpis .danger b {
  color: var(--danger);
}
.ops-table-box {
  padding: 10px 12px;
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
  gap: 14px;
}
.ef-two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.ef-cell {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.ef-lbl {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-2);
}
.req-star {
  color: var(--danger);
}
.picked-asset-card {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  padding: 7px 10px;
  font-size: 11.5px;
  border: 1px solid var(--accent-border);
  background: var(--bg-subtle);
  color: var(--text-2);
}
.picked-asset-card b {
  color: var(--ink);
}
.ef-drawer-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 20px max(12px, var(--ef-safe-bottom, 0px));
  border-top: 1px solid var(--border);
  background: var(--bg-subtle);
}
.ops-search-input {
  width: 240px;
}
.ops-mob-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.ops-mob-empty {
  padding: 28px 16px;
  text-align: center;
  font-size: 13px;
  color: var(--muted);
}
.ops-mob-card {
  padding: 12px 13px;
  border-left: 3px solid var(--ef-yellow);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ops-mob-hd {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.ops-mob-tag {
  font-size: 14px;
  font-weight: 800;
  color: var(--ink);
}
.ops-mob-main {
  font-size: 13px;
  color: var(--text);
  line-height: 1.45;
}
.ops-mob-dept {
  color: var(--muted);
}
.ops-mob-kv {
  margin: 0;
  padding-top: 8px;
  border-top: 1px dashed var(--border);
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 12px;
}
.ops-mob-kv dt {
  font-size: 10.5px;
  color: var(--muted);
}
.ops-mob-kv dd {
  margin: 1px 0 0;
  font-size: 12.5px;
  color: var(--ink);
  overflow-wrap: break-word;
}
.ops-overdue {
  color: var(--danger) !important;
  font-weight: 700;
}
.ops-mob-acts {
  padding-top: 8px;
  border-top: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
@media (max-width: 768px) {
  .ops-search-input {
    width: 100%;
    flex: 1;
    min-width: 160px;
  }
  .ef-two {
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
