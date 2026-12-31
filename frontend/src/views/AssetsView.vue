<template>
  <div class="asset-hub">
    <!-- Single-Row Flat Navigation Bar (Zero Nested Tabs) -->
    <div class="hub-tabs surface-card" role="tablist" aria-label="资产状态与业务视图">
      <button
        v-for="t in flatTabs"
        :key="t.key"
        type="button"
        role="tab"
        :aria-selected="activeTab === t.key"
        class="hub-tab"
        :class="{ active: activeTab === t.key }"
        @click="selectFlatTab(t.key)"
      >
        <span>{{ t.label }}</span>
        <span v-if="t.key === '__loans__' && opsBadge.loan > 0" class="hub-badge mono tnum">{{ opsBadge.loan }}</span>
        <span v-if="t.key === '__maintenance__' && opsBadge.mt > 0" class="hub-badge warn mono tnum">{{ opsBadge.mt }}</span>
      </button>
    </div>

    <AssetOpsTab
      v-if="activeTab === '__loans__'"
      ref="loanTabRef"
      mode="loans"
      @changed="onOpsChanged"
    />

    <AssetOpsTab
      v-else-if="activeTab === '__maintenance__'"
      ref="mtTabRef"
      mode="maintenance"
      @changed="onOpsChanged"
    />

    <ExcelLedgerGrid
      v-else
      :rows="flatRows"
      :columns="columns"
      :total="total"
      :page="page"
      :page-size="pageSize"
      :save-row="saveAssetRow"
      :loading="loading"
      :can-write="store.canWrite"
      :can-create="activeTab === '' || activeTab === '在库'"
      :empty-text="activeTab === '已领用' ? '暂无已领用设备（可在「全部设备 / 在库可用」行尾点击领用）' : (activeTab === '已报废' ? '暂无已报废设备' : '当前筛选条件下暂无记录')"
      :is-admin="store.isAdmin"
      :action-width="292"
      @search="(q) => { query = q; page = 1; load() }"
      @update:page="(p) => { page = p; load() }"
      @update:page-size="(ps) => { pageSize = ps; page = 1; load() }"
      @refresh="load"
      @create="openCreate"
      @cell-save="onCellSave"
      @batch-delete="onBatchDelete"
    >
      <template #toolbar-extra>
        <n-button v-if="store.canWrite" size="small" secondary @click="showDictDrawer = true">选项字典</n-button>
      </template>
      <template #actions="{ row }">
        <n-space :key="`${row.id}-${row.status}`" size="small" justify="center" :wrap="false">
          <n-button v-if="store.canWrite && row.status === '在库'" size="tiny" type="primary" secondary @click="openCheckoutDrawer(row)">领用</n-button>
          <n-button v-if="store.canWrite && row.status === '在库'" size="tiny" secondary @click="openLoanFromRow(row)">借出</n-button>
          <n-button v-if="store.canWrite && (row.status === '已领用' || row.status === '借用中')" size="tiny" type="warning" secondary @click="quickCheckin(row)">归还</n-button>
          <n-button v-if="store.canWrite && row.status !== '维修中' && row.status !== '已报废'" size="tiny" type="info" secondary @click="openMtFromRow(row)">报修</n-button>
          <n-button v-if="store.canWrite && row.status === '维修中'" size="tiny" type="info" secondary @click="inspectMtRow(row)">维修单</n-button>
          <n-button v-if="store.canWrite && row.status === '待回收'" size="tiny" type="success" secondary @click="quickRecover(row)">回收入库</n-button>
          <n-button v-if="store.canWrite" size="tiny" quaternary title="复制此设备的型号、品牌、配置等快速入库下一台" @click="openCloneCreate(row)">复制</n-button>
          <n-button v-if="store.isAdmin && row.status !== '已报废'" size="tiny" type="error" secondary @click="quickScrap(row)">报废</n-button>
          <n-button v-if="store.isAdmin && row.status === '已报废'" size="tiny" type="success" secondary @click="quickRecover(row)">恢复在库</n-button>
        </n-space>
      </template>
    </ExcelLedgerGrid>

    <!-- Endfield Tactical Slide-Over Create Asset Drawer -->
    <n-drawer v-model:show="showAdd" :width="createDrawerW" placement="right" class="ef-asset-drawer">
      <div class="ef-drawer-shell">
        <div class="ef-drawer-prism" />
        <header class="ef-drawer-head ef-stripes">
          <div class="ef-drawer-head-l">
            <div class="ef-drawer-eyebrow mono">
              <span class="ef-sq" />
              ASSET // NEW ENTRY
            </div>
            <h3 class="ef-drawer-title">新增资产入库</h3>
          </div>
          <button type="button" class="ef-drawer-close" aria-label="关闭" @click="showAdd = false">
            <span class="mono">ESC</span>
            <span>×</span>
          </button>
        </header>

        <form id="create-asset-form" class="ef-drawer-body" @submit.prevent="submitCreate">
          <!-- Snipe-IT Style Quick Model Preset Reuse Bar -->
          <div class="preset-bar">
            <div class="preset-bar-head">
              <span class="preset-eyebrow mono">FAST CLONE // 同型号复用</span>
              <span v-if="batchCreatedCount > 0" class="batch-cnt mono tnum">本次已连扫 {{ batchCreatedCount }} 台</span>
            </div>
            <div class="preset-row">
              <n-select
                :value="selectedPresetIdx"
                size="small"
                filterable
                clearable
                :options="presetOptions"
                placeholder="选历史同款型号，一键带出品牌/分类/配置，只需扫固资号和SN..."
                @update:value="applyModelPreset"
              />
            </div>
            <div v-if="categoryFilterNotice" class="cat-scope-hint mono">
              {{ categoryFilterNotice }}
            </div>
          </div>

          <section v-for="(grp, gIdx) in groupedFormFields" :key="grp.name" class="ef-form-sec">
            <div class="ef-sec-bar">
              <span class="ef-sec-num mono tnum">{{ String(gIdx + 1).padStart(2, '0') }}</span>
              <span class="ef-sec-name">{{ grp.name }}</span>
              <span class="ef-sec-line" />
            </div>

            <div class="ef-form-grid">
              <div v-for="f in grp.items" :key="f.key" class="ef-cell" :class="{ full: f.field_type === 'textarea' }">
                <label :for="`af-${f.key}`" class="ef-lbl">
                  <span>{{ f.label }}</span>
                  <span v-if="f.key === 'asset_tag'" class="req-star" aria-hidden="true">*</span>
                </label>

                <template v-if="f.field_type === 'select'">
                  <div class="select-with-add">
                    <n-select
                      :input-props="{ id: `af-${f.key}` }"
                      :value="getFormVal(f) || null"
                      :options="optionsForField(f).map((o: string) => ({ label: o, value: o }))"
                      filterable
                      tag
                      clearable
                      size="small"
                      :placeholder="`选择或输入${f.label}`"
                      @update:value="(v) => setFormVal(f, v)"
                    />
                    <button
                      type="button"
                      class="quick-dict-btn"
                      :class="{ active: inlineDictKey === f.key }"
                      :title="`新增${f.label}到常用字典`"
                      :aria-label="`新增${f.label}选项`"
                      @click="toggleInlineDict(f)"
                    >
                      +
                    </button>
                  </div>
                  <div v-if="inlineDictKey === f.key" class="inline-dict-panel">
                    <div class="inline-dict-bar">
                      <n-input
                        v-model:value="inlineDictDraft"
                        size="tiny"
                        :placeholder="`新${f.label}名称，回车保存`"
                        @keydown.enter="(e: KeyboardEvent) => onInlineDictEnter(e, f)"
                      />
                      <button type="button" class="inline-dict-save" @click="confirmInlineDict(f)">存为常用</button>
                      <button type="button" class="inline-dict-cancel" @click="inlineDictKey = ''">×</button>
                    </div>
                    <div v-if="Array.isArray(f.options) && f.options.length" class="inline-dict-tags">
                      <span v-for="opt in f.options" :key="opt" class="inline-dict-tag">
                        <span>{{ opt }}</span>
                        <button
                          type="button"
                          class="inline-dict-tag-del"
                          :aria-label="`删除 ${opt}`"
                          title="从字典删除此项"
                          @click="removeQuickOption(f, opt)"
                        >
                          ×
                        </button>
                      </span>
                    </div>
                  </div>
                </template>

                <n-input
                  v-else-if="f.field_type === 'textarea'"
                  :input-props="{ id: `af-${f.key}` }"
                  type="textarea"
                  :autosize="{ minRows: 2, maxRows: 4 }"
                  size="small"
                  :value="getFormVal(f)"
                  :placeholder="`输入${f.label}`"
                  @update:value="(v) => setFormVal(f, v)"
                />
                <div v-else-if="f.key === 'asset_tag' || f.key === 'serial_number'" class="scan-field-row">
                  <n-input
                    :input-props="{
                      id: `af-${f.key}`,
                      type: 'text',
                      required: f.key === 'asset_tag',
                      autocorrect: 'off',
                      autocapitalize: 'none',
                      spellcheck: 'false',
                    }"
                    size="small"
                    :value="getFormVal(f)"
                    :placeholder="fieldPlaceholder(f)"
                    @update:value="(v) => setFormVal(f, v)"
                  />
                  <button
                    type="button"
                    class="quick-dict-btn"
                    :title="`扫码录入${f.label}`"
                    :aria-label="`扫码录入${f.label}`"
                    @click="scanIntoField(f)"
                  >
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="square" aria-hidden="true">
                      <path d="M4 7V5a1 1 0 0 1 1-1h2M17 4h2a1 1 0 0 1 1 1v2M20 17v2a1 1 0 0 1-1 1h-2M7 20H5a1 1 0 0 1-1-1v-2" />
                      <path d="M7 12h10" />
                    </svg>
                  </button>
                </div>
                <n-input
                  v-else
                  :input-props="{
                    id: `af-${f.key}`,
                    type: f.field_type === 'date' ? 'date' : (f.field_type === 'number' ? 'number' : 'text'),
                    required: f.key === 'asset_tag',
                    autocorrect: 'off',
                    autocapitalize: 'none',
                    spellcheck: 'false',
                  }"
                  size="small"
                  :value="getFormVal(f)"
                  :placeholder="f.field_type === 'date' ? '' : fieldPlaceholder(f)"
                  @update:value="(v) => setFormVal(f, v)"
                />
              </div>
            </div>
          </section>
        </form>

        <footer class="ef-drawer-foot">
          <label for="continuous-scan-chk" class="scan-mode-toggle">
            <input id="continuous-scan-chk" v-model="continuousScan" type="checkbox" />
            <span>连续扫码入库（保留同款配置）</span>
          </label>
          <div class="ef-foot-actions">
            <button type="button" class="ef-btn-ghost" @click="showAdd = false">关闭</button>
            <button type="submit" form="create-asset-form" class="ef-btn-primary" :disabled="submitting">
              {{ submitting ? '入库中...' : (continuousScan ? '入库并扫下一台' : '确认入库') }}
            </button>
          </div>
        </footer>
      </div>
    </n-drawer>

    <!-- Quick Option Dictionary Drawer (GLPI / Snipe-IT style) -->
    <n-drawer v-model:show="showDictDrawer" :width="dictDrawerW" placement="right">
      <n-drawer-content title="选项字典管理（品牌 / 分类 / 位置 / 部门）" closable :native-scrollbar="true">
        <OptionDictPanel scope="asset" @updated="load" />
      </n-drawer-content>
    </n-drawer>

    <!-- Endfield Slide-Over Checkout Drawer (Replaces window.prompt) -->
    <n-drawer v-model:show="showCheckoutDrawer" :width="checkoutDrawerW" placement="right">
      <div class="ef-drawer-shell">
        <div class="ef-drawer-prism" />
        <header class="ef-drawer-head ef-stripes">
          <div class="ef-drawer-head-l">
            <div class="ef-drawer-eyebrow mono">
              <span class="ef-sq" />
              ASSET // CHECKOUT
            </div>
            <h3 class="ef-drawer-title">资产领用分配</h3>
          </div>
          <button type="button" class="ef-drawer-close" @click="showCheckoutDrawer = false">×</button>
        </header>

        <form id="checkout-asset-form" class="ef-drawer-body" @submit.prevent="submitCheckout">
          <div v-if="checkoutTarget" class="picked-info mono">
            <span><b>{{ checkoutTarget.asset_tag }}</b> · {{ checkoutTarget.name || checkoutTarget.model || '—' }}</span>
            <span v-if="checkoutTarget.serial_number">SN: {{ checkoutTarget.serial_number }}</span>
          </div>

          <div class="ef-cell">
            <label class="ef-lbl">领用人 <span class="req-star">*</span></label>
            <n-select
              :value="checkoutForm.employee_name || null"
              size="small"
              filterable
              tag
              clearable
              :options="empSelectOptions"
              placeholder="搜索员工姓名或直接输入..."
              @update:value="onCheckoutEmpPick"
            />
          </div>

          <div v-if="hasDepartmentCol" class="ef-cell">
            <label class="ef-lbl">所属部门</label>
            <n-input v-model:value="checkoutForm.department" size="small" placeholder="选员工自动带出，也可手填" />
          </div>

          <div class="ef-cell">
            <label class="ef-lbl">领用备注</label>
            <n-input v-model:value="checkoutForm.note" type="textarea" :rows="3" size="small" placeholder="例如：新员工入职配发 / 替换旧机" />
          </div>
        </form>

        <footer class="ef-drawer-foot">
          <span class="ef-foot-hint mono">SYNC TO ASSET LEDGER</span>
          <div class="ef-foot-actions">
            <button type="button" class="ef-btn-ghost" @click="showCheckoutDrawer = false">取消</button>
            <button type="submit" form="checkout-asset-form" class="ef-btn-primary" :disabled="checkoutSaving">
              {{ checkoutSaving ? '分配中...' : '确认领用' }}
            </button>
          </div>
        </footer>
      </div>
    </n-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NDrawer, NDrawerContent, NInput, NSelect, NSpace, useDialog, useMessage } from 'naive-ui'
import ExcelLedgerGrid, { type GridColumn } from '@/components/ExcelLedgerGrid.vue'
import OptionDictPanel from '@/components/OptionDictPanel.vue'
import AssetOpsTab from '@/components/AssetOpsTab.vue'
import { api, jsonPost, jsonPut } from '@/api/client'
import { useMobile } from '@/composables/useMobile'
import { requestScan } from '@/composables/useScanner'
import { useAppStore } from '@/stores/app'

const { drawerWidth } = useMobile()
const createDrawerW = drawerWidth(560)
const dictDrawerW = drawerWidth(640)
const checkoutDrawerW = drawerWidth(440)

const route = useRoute()
const router = useRouter()
const store = useAppStore()
const msg = useMessage()
const dialog = useDialog()
const activeTab = ref<string>('')
const mtTabRef = ref<any>(null)
const loanTabRef = ref<any>(null)
const opsBadge = reactive({ mt: 0, loan: 0 })
const items = ref<any[]>([])
const layoutItems = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
const loading = ref(false)
const submitting = ref(false)
const query = ref('')
const statusFilter = ref('')
const showAdd = ref(false)
const showDictDrawer = ref(false)
const inlineDictKey = ref('')
const inlineDictDraft = ref('')
const continuousScan = ref(false)
const batchCreatedCount = ref(0)
const modelPresets = ref<any[]>([])
const selectedPresetIdx = ref<number | null>(null)

const presetOptions = computed(() =>
  modelPresets.value.map((p, idx) => ({
    label: p.specs ? `${p.label} · ${p.specs}` : p.label,
    value: idx,
  }))
)

// Slide-over Checkout drawer
const showCheckoutDrawer = ref(false)
const checkoutTarget = ref<any>(null)
const checkoutSaving = ref(false)
const checkoutForm = reactive({ employee_name: '', department: '', note: '' })
const empPool = ref<any[]>([])
const empSelectOptions = computed(() =>
  empPool.value.map((e) => ({
    label: e.department ? `${e.name} · ${e.department}` : e.name,
    value: e.name,
  }))
)
const hasDepartmentCol = computed(() =>
  !layoutItems.value.length || layoutItems.value.some((x) => x.key === 'department')
)

const CORE_WIDTH: Record<string, number> = {
  asset_tag: 145,
  serial_number: 150,
  name: 160,
  category: 100,
  brand: 100,
  model: 140,
  status: 95,
  employee_name: 110,
  department: 130,
  location: 130,
  purchase_date: 120,
  purchase_cost: 110,
  warranty_months: 100,
  specs: 170,
  notes: 180,
}

const form = reactive<Record<string, any>>({
  asset_tag: '',
  serial_number: '',
  name: '',
  category: '笔记本',
  brand: '',
  model: '',
  status: '在库',
  employee_name: '',
  department: '',
  location: '',
  purchase_date: '',
  purchase_cost: '',
  warranty_months: '',
  specs: '',
  notes: '',
  custom_fields: {} as Record<string, string>,
})

const flatTabs = [
  { key: '', label: '全部设备' },
  { key: '在库', label: '在库可用' },
  { key: '已领用', label: '已领用' },
  { key: '__loans__', label: '借用记录' },
  { key: '__maintenance__', label: '维修记录' },
  { key: '待回收', label: '待回收' },
  { key: '已报废', label: '已报废' },
]

function cfKeyOf(item: any): string {
  return item.field_key || String(item.key || '').replace(/^cf:/, '')
}

function optionsForField(item: any): string[] {
  const seen = new Set<string>()
  const out: string[] = []
  const pushVal = (v: any) => {
    const s = String(v ?? '').trim()
    if (s && !seen.has(s)) {
      seen.add(s)
      out.push(s)
    }
  }
  if (Array.isArray(item.options)) {
    for (const o of item.options) pushVal(o)
  }
  const isCf = item.is_custom || String(item.key || '').startsWith('cf:')
  const cfKey = isCf ? cfKeyOf(item) : ''
  for (const r of items.value) {
    pushVal(isCf ? r.custom_fields?.[cfKey] : r[item.key])
  }
  return out
}

const columns = computed<GridColumn[]>(() => {
  if (!layoutItems.value.length) {
    return [
      { field: 'asset_tag', title: '固资号', width: 145, fixed: 'left' },
      { field: 'serial_number', title: '序列号 (SN)', width: 150 },
      { field: 'name', title: '资产名称', width: 160 },
      { field: 'category', title: '分类', width: 100 },
      { field: 'brand', title: '品牌', width: 100 },
      { field: 'model', title: '型号', width: 140 },
      { field: 'status', title: '状态', width: 95 },
      { field: 'employee_name', title: '领用人', width: 110 },
      { field: 'department', title: '所属部门', width: 130 },
      { field: 'location', title: '存放位置', width: 130 },
      { field: 'specs', title: '配置规格', width: 170 },
      { field: 'notes', title: '备注', width: 180 },
    ]
  }
  const cols: GridColumn[] = []
  for (const item of layoutItems.value) {
    if (item.visible === false) continue
    const isCf = item.is_custom || String(item.key).startsWith('cf:')
    const field = isCf ? `cf__${cfKeyOf(item)}` : item.key
    const isFlowLocked = item.key === 'status' || item.key === 'employee_name'
    cols.push({
      field,
      title: item.label || field,
      width: CORE_WIDTH[item.key] || 145,
      fixed: item.key === 'asset_tag' ? 'left' : undefined,
      editable: !isFlowLocked,
      options: item.field_type === 'select' && !isFlowLocked ? optionsForField(item) : undefined,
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

function fieldVisibleForCategory(item: any): boolean {
  if (!Array.isArray(item.categories) || !item.categories.length) return true
  if (!layoutItems.value.some((x) => x.key === 'category')) return true
  const curCat = String(form.category || '').trim()
  if (!curCat) return true
  return item.categories.includes(curCat)
}

const categoryFilterNotice = computed(() => {
  const scoped = layoutItems.value.filter((x) => Array.isArray(x.categories) && x.categories.length > 0)
  if (!scoped.length) return ''
  const curCat = String(form.category || '').trim() || '全部'
  const activeCnt = scoped.filter((x) => fieldVisibleForCategory(x)).length
  const hiddenCnt = scoped.length - activeCnt
  return `分类视图「${curCat}」：已展开 ${activeCnt} 项专属字段${hiddenCnt > 0 ? `，自动收起 ${hiddenCnt} 项其他品类字段` : ''}`
})

const groupedFormFields = computed(() => {
  const groups: Array<{ name: string; items: any[] }> = []
  const map = new Map<string, any[]>()
  for (const item of layoutItems.value) {
    if (!fieldVisibleForCategory(item)) continue
    const g = item.group || '基础信息'
    if (!map.has(g)) {
      map.set(g, [])
      groups.push({ name: g, items: map.get(g)! })
    }
    map.get(g)!.push(item)
  }
  return groups
})

function getFormVal(f: any): string {
  if (f.is_custom || String(f.key).startsWith('cf:')) {
    return String(form.custom_fields[cfKeyOf(f)] ?? '')
  }
  return String(form[f.key] ?? '')
}

function setFormVal(f: any, val: any) {
  const s = val == null ? '' : String(val)
  if (f.is_custom || String(f.key).startsWith('cf:')) {
    form.custom_fields[cfKeyOf(f)] = s
  } else {
    form[f.key] = s
  }
}

async function saveQuickOption(f: any, val: string) {
  const existing = Array.isArray(f.options) ? f.options : []
  try {
    const res = await jsonPost('/api/layouts/asset/options', {
      key: f.key,
      add_option: val,
      enable_select: true,
    })
    f.options = res.options || [...existing, val]
    setFormVal(f, val)
    inlineDictKey.value = ''
    inlineDictDraft.value = ''
    msg.success(`已将「${val}」保存到${f.label}字典`)
  } catch (e: any) {
    msg.error(e.message)
  }
}

async function toggleInlineDict(f: any) {
  const current = getFormVal(f).trim()
  const existing = Array.isArray(f.options) ? f.options : []
  if (current && !existing.includes(current)) {
    await saveQuickOption(f, current)
    return
  }
  if (inlineDictKey.value === f.key) {
    inlineDictKey.value = ''
    return
  }
  inlineDictKey.value = f.key
  inlineDictDraft.value = ''
}

function onInlineDictEnter(e: KeyboardEvent, f: any) {
  if (e.isComposing || e.keyCode === 229) return
  e.preventDefault()
  confirmInlineDict(f)
}

async function confirmInlineDict(f: any) {
  const val = inlineDictDraft.value.trim()
  if (!val) return
  await saveQuickOption(f, val)
}

async function removeQuickOption(f: any, opt: string) {
  const next = (Array.isArray(f.options) ? f.options : []).filter((x: string) => x !== opt)
  try {
    const res = await jsonPost('/api/layouts/asset/options', {
      key: f.key,
      options: next,
      enable_select: true,
    })
    f.options = res.options || next
    if (getFormVal(f) === opt) setFormVal(f, '')
    msg.success(`已从${f.label}字典删除「${opt}」`)
  } catch (e: any) {
    msg.error(e.message)
  }
}

function fieldPlaceholder(f: any): string {
  const map: Record<string, string> = {
    asset_tag: 'FA26120001',
    name: 'ThinkPad X1 Carbon',
    brand: 'Lenovo',
    model: 'X1 Gen12',
    location: 'A栋 IT 仓库',
    purchase_cost: '例如：6500',
    warranty_months: '例如：36',
  }
  return map[f.key] || `输入${f.label}`
}

function parseOptionalNumber(val: any, isInt = false): number | null {
  if (val === null || val === undefined || String(val).trim() === '') return null
  const num = Number(val)
  if (!Number.isFinite(num)) return null
  return isInt ? Math.trunc(num) : num
}

async function load() {
  loading.value = true
  try {
    const [lay, d] = await Promise.all([
      api('/api/layouts/asset'),
      api(`/api/assets?q=${encodeURIComponent(query.value)}&status=${encodeURIComponent(statusFilter.value)}&page=${page.value}&page_size=${pageSize.value}`),
    ])
    layoutItems.value = Array.isArray(lay) ? lay : []
    items.value = d.items || []
    total.value = d.total || 0
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    loading.value = false
  }
}

async function saveAssetRow(row: any) {
  const mergedCf: Record<string, any> = { ...(row.custom_fields || {}) }
  for (const [k, v] of Object.entries(row)) {
    if (k.startsWith('cf__')) {
      mergedCf[k.slice(4)] = v == null ? '' : String(v)
    }
  }
  await jsonPut(`/api/assets/${row.id}`, {
    asset_tag: row.asset_tag || '',
    serial_number: row.serial_number || '',
    name: row.name || '',
    category: row.category || '笔记本',
    brand: row.brand || '',
    model: row.model || '',
    status: row.status || '在库',
    employee_name: row.employee_name || '',
    department: row.department || '',
    location: row.location || '',
    purchase_date: row.purchase_date ? String(row.purchase_date).slice(0, 10) : '',
    purchase_cost: parseOptionalNumber(row.purchase_cost, false),
    warranty_months: parseOptionalNumber(row.warranty_months, true),
    specs: row.specs || '',
    notes: row.notes || '',
    custom_fields: mergedCf,
  })
  row.custom_fields = mergedCf
}

async function onCellSave({ row, field }: { row: any; field: string }) {
  try {
    await saveAssetRow(row)
    const label = columns.value.find((c) => c.field === field)?.title || field
    msg.success(`已保存 ${row.asset_tag} · ${label}`)
  } catch (e: any) {
    msg.error('保存失败：' + e.message)
    load()
  }
}

async function loadModelPresets() {
  try {
    const list = await api('/api/assets/model-presets')
    modelPresets.value = Array.isArray(list) ? list : []
  } catch (_) {}
}

function focusAssetTagInput() {
  nextTick(() => {
    const el = document.getElementById('af-asset_tag') as HTMLInputElement | null
    el?.focus()
    el?.select()
  })
}

function applyPresetData(src: Record<string, any>) {
  Object.assign(form, {
    asset_tag: '',
    serial_number: '',
    name: src.name || '',
    category: src.category || '笔记本',
    brand: src.brand || '',
    model: src.model || '',
    status: '在库',
    employee_name: '',
    department: src.department || '',
    location: src.location || '',
    purchase_date: src.purchase_date ? String(src.purchase_date).slice(0, 10) : '',
    purchase_cost: src.purchase_cost != null ? String(src.purchase_cost) : '',
    warranty_months: src.warranty_months != null ? String(src.warranty_months) : '',
    specs: src.specs || '',
    notes: src.notes || '',
    custom_fields: { ...(src.custom_fields || {}) },
  })
  focusAssetTagInput()
}

function applyModelPreset(idx: number | null) {
  selectedPresetIdx.value = idx
  if (idx === null || idx === undefined || !modelPresets.value[idx]) return
  applyPresetData(modelPresets.value[idx])
  msg.success(`已复用「${modelPresets.value[idx].label}」配置，请扫码或输入新固资号与 SN`)
}

function openCreate() {
  inlineDictKey.value = ''
  selectedPresetIdx.value = null
  batchCreatedCount.value = 0
  Object.assign(form, {
    asset_tag: '',
    serial_number: '',
    name: '',
    category: '笔记本',
    brand: '',
    model: '',
    status: '在库',
    employee_name: '',
    department: '',
    location: '',
    purchase_date: '',
    purchase_cost: '',
    warranty_months: '',
    specs: '',
    notes: '',
    custom_fields: {},
  })
  loadModelPresets()
  showAdd.value = true
  focusAssetTagInput()
}

function openCloneCreate(row: any) {
  inlineDictKey.value = ''
  selectedPresetIdx.value = null
  batchCreatedCount.value = 0
  continuousScan.value = true
  applyPresetData(row)
  loadModelPresets()
  showAdd.value = true
  msg.info(`已复制「${row.model || row.name || row.asset_tag}」同款参数，请扫码输入新固资号和 SN`)
}

async function submitCreate() {
  const tag = String(form.asset_tag || '').trim()
  if (!tag) return msg.warning('固资号不能为空')
  submitting.value = true
  try {
    await jsonPost('/api/assets', {
      asset_tag: tag,
      serial_number: String(form.serial_number || '').trim(),
      name: String(form.name || '').trim(),
      category: String(form.category || '笔记本').trim(),
      brand: String(form.brand || '').trim(),
      model: String(form.model || '').trim(),
      status: String(form.status || '在库').trim(),
      employee_name: String(form.employee_name || '').trim(),
      department: String(form.department || '').trim(),
      location: String(form.location || '').trim(),
      purchase_date: String(form.purchase_date || '').trim(),
      purchase_cost: parseOptionalNumber(form.purchase_cost, false),
      warranty_months: parseOptionalNumber(form.warranty_months, true),
      specs: String(form.specs || '').trim(),
      notes: String(form.notes || '').trim(),
      custom_fields: { ...form.custom_fields },
    })
    if (continuousScan.value) {
      batchCreatedCount.value += 1
      form.asset_tag = ''
      form.serial_number = ''
      msg.success(`✓ 已入库 ${tag}（同款参数已保留，可继续扫码下一台）`)
      load()
      focusAssetTagInput()
    } else {
      showAdd.value = false
      msg.success('新增成功')
      load()
    }
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    submitting.value = false
  }
}

async function openCheckoutDrawer(row: any) {
  checkoutTarget.value = row
  Object.assign(checkoutForm, { employee_name: '', department: row.department || '', note: '' })
  showCheckoutDrawer.value = true
  if (!empPool.value.length) {
    try {
      const d = await api('/api/employees')
      empPool.value = Array.isArray(d) ? d : (d.items || [])
    } catch (_) {}
  }
}

function onCheckoutEmpPick(name: string | null) {
  checkoutForm.employee_name = String(name || '').trim()
  const emp = empPool.value.find((e) => e.name === checkoutForm.employee_name)
  if (emp?.department) checkoutForm.department = emp.department
}

async function submitCheckout() {
  if (!checkoutTarget.value) return
  if (!checkoutForm.employee_name.trim()) return msg.warning('请选择或输入领用人')
  checkoutSaving.value = true
  try {
    await jsonPost(`/api/assets/${checkoutTarget.value.id}/checkout`, {
      employee_name: checkoutForm.employee_name.trim(),
      department: checkoutForm.department.trim(),
      note: checkoutForm.note.trim() || '快捷领用',
    })
    showCheckoutDrawer.value = false
    msg.success(`已领用给 ${checkoutForm.employee_name.trim()}`)
    load()
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    checkoutSaving.value = false
  }
}

async function quickSetStatus(row: any, nextStatus: string) {
  try {
    await jsonPut(`/api/assets/${row.id}`, {
      asset_tag: row.asset_tag || '',
      serial_number: row.serial_number || '',
      name: row.name || '',
      category: row.category || '笔记本',
      brand: row.brand || '',
      model: row.model || '',
      status: nextStatus,
      employee_name: row.employee_name || '',
      department: row.department || '',
      location: row.location || '',
      purchase_date: row.purchase_date ? String(row.purchase_date).slice(0, 10) : '',
      purchase_cost: parseOptionalNumber(row.purchase_cost, false),
      warranty_months: parseOptionalNumber(row.warranty_months, true),
      specs: row.specs || '',
      notes: row.notes || '',
      custom_fields: row.custom_fields || {},
    })
    msg.success(`资产「${row.asset_tag}」已转入${nextStatus}`)
    load()
  } catch (e: any) {
    msg.error(e.message)
  }
}

function quickCheckin(row: any) {
  dialog.info({
    title: '确认归还入库',
    content: `确认将资产「${row.asset_tag}」归还入库？`,
    positiveText: '确认归还',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await jsonPost(`/api/assets/${row.id}/checkin`, { location: row.location || '', status: '在库', note: '快捷归还' })
        msg.success('已归还入库')
        load()
        loadOpsBadges()
      } catch (e: any) { msg.error(e.message) }
    },
  })
}

async function onBatchDelete(ids: number[]) {
  try {
    await jsonPost('/api/assets/batch-delete', { ids })
    msg.success(`已删除 ${ids.length} 条`)
    load()
  } catch (e: any) { msg.error(e.message) }
}

async function loadOpsBadges() {
  try {
    const [mt, ln] = await Promise.all([
      api('/api/maintenance').catch(() => null),
      api('/api/loans').catch(() => null),
    ])
    opsBadge.mt = Number((mt?.stats?.active || 0) + (mt?.stats?.pending || 0))
    opsBadge.loan = Number(ln?.stats?.active || 0)
  } catch (_) {}
}

function selectFlatTab(key: string) {
  if (activeTab.value === key) return
  activeTab.value = key
  if (key === '__loans__') {
    router.replace({ path: '/assets', query: { tab: 'loans' } })
  } else if (key === '__maintenance__') {
    router.replace({ path: '/assets', query: { tab: 'maintenance' } })
  } else {
    statusFilter.value = key
    page.value = 1
    router.replace({ path: '/assets', query: key ? { status: key } : {} })
    load()
  }
}

async function openLoanFromRow(row: any) {
  activeTab.value = '__loans__'
  await nextTick()
  loanTabRef.value?.openCreate(row.asset_tag || '')
}

async function openMtFromRow(row: any) {
  activeTab.value = '__maintenance__'
  await nextTick()
  mtTabRef.value?.openCreate(row.asset_tag || '')
}

async function inspectMtRow(row: any) {
  activeTab.value = '__maintenance__'
  await nextTick()
  mtTabRef.value?.filterByTag(row.asset_tag || '')
}

async function quickRecover(row: any) {
  try {
    await jsonPost(`/api/recycle/${row.id}/recover`, {})
    msg.success(`资产「${row.asset_tag}」已回收入库`)
    load()
  } catch (e: any) { msg.error(e.message) }
}

function quickScrap(row: any) {
  dialog.warning({
    title: '确认转为报废',
    content: `确认将资产「${row.asset_tag}」标记为已报废？`,
    positiveText: '确认报废',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await jsonPost(`/api/recycle/${row.id}/scrap`, {})
        msg.success(`资产「${row.asset_tag}」已转为已报废`)
        load()
        loadOpsBadges()
      } catch (e: any) { msg.error(e.message) }
    },
  })
}

function onOpsChanged() {
  loadOpsBadges()
  load()
}

async function scanIntoField(f: any) {
  const code = await requestScan({
    title: `扫码录入${f.label}`,
    placeholder: `扫入或输入${f.label}...`,
  })
  if (code) setFormVal(f, code)
}

function syncFromRoute() {
  const t = String(route.query.tab || '')
  if (t === 'maintenance') {
    activeTab.value = '__maintenance__'
  } else if (t === 'loans') {
    activeTab.value = '__loans__'
  } else {
    const st = typeof route.query.status === 'string' ? route.query.status : ''
    activeTab.value = st
    statusFilter.value = st
  }
  if (typeof route.query.q === 'string') {
    query.value = route.query.q
  }
  const newTag = typeof route.query.new_tag === 'string' ? route.query.new_tag.trim() : ''
  if (newTag && store.canWrite) {
    openCreate()
    form.asset_tag = newTag
    router.replace({ path: '/assets' })
  }
}

watch(() => route.query, () => {
  syncFromRoute()
  if (activeTab.value !== '__loans__' && activeTab.value !== '__maintenance__') load()
})

onMounted(() => {
  syncFromRoute()
  if (activeTab.value !== '__loans__' && activeTab.value !== '__maintenance__') load()
  loadOpsBadges()
})
</script>

<style scoped>
.asset-hub {
  display: flex;
  flex-direction: column;
  gap: 8px;
  --excel-shell-h: calc(100dvh - 166px);
}
.hub-tabs {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  padding: 5px 8px;
}
.hub-tab {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding: 0 14px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-2);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out), border-color var(--dur-fast) var(--ease-out);
}
.hub-tab:hover {
  color: var(--ink);
  background: var(--bg-hover);
}
.hub-tab.active {
  background: var(--accent);
  color: var(--accent-ink);
  font-weight: 800;
  clip-path: polygon(0 0, calc(100% - 6px) 0, 100% 6px, 100% 100%, 0 100%);
}
.hub-num {
  font-size: 10.5px;
  opacity: 0.72;
}
.hub-badge {
  font-size: 10.5px;
  padding: 0 5px;
  line-height: 16px;
  background: var(--bg-elev);
  color: var(--ink);
  border: 1px solid var(--border-strong);
}
.hub-badge.warn {
  background: var(--warn-bg);
  color: var(--warn);
  border-color: var(--accent-border);
}
.hub-tab.active .hub-badge {
  background: rgba(0, 0, 0, 0.2);
  color: inherit;
  border-color: transparent;
}
.asset-filter-strip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  flex-wrap: wrap;
}
.views-lbl {
  font-size: 10.5px;
  letter-spacing: 0.08em;
  color: var(--muted);
  margin-inline-end: 4px;
}
.view-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 11px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--text-2);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color var(--dur-fast) var(--ease-out), background var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.view-chip:hover {
  border-color: var(--border-strong);
  color: var(--ink);
}
.view-chip.active {
  background: var(--accent);
  color: var(--accent-ink);
  border-color: var(--accent);
  font-weight: 800;
}
.chip-cnt {
  font-size: 10.5px;
  padding: 0 4px;
  background: rgba(0, 0, 0, 0.16);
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
.ef-drawer-prism {
  height: 3px;
  background: var(--ef-prism);
  flex-shrink: 0;
}
.ef-drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 22px;
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}
.ef-drawer-head-l {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.ef-drawer-eyebrow {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: var(--muted);
}
.ef-sq {
  width: 7px;
  height: 7px;
  background: var(--ef-yellow);
  border: 1px solid rgba(20, 20, 20, 0.25);
  display: inline-block;
}
.ef-drawer-title {
  margin: 0;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--ink);
}
.ef-drawer-close {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 9px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 11px;
  cursor: pointer;
  transition: border-color var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.ef-drawer-close:hover {
  border-color: var(--border-strong);
  color: var(--ink);
}

.ef-drawer-body {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 18px 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.ef-form-sec {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}
.ef-sec-bar {
  display: flex;
  align-items: center;
  gap: 8px;
}
.ef-sec-num {
  font-size: 10.5px;
  font-weight: 700;
  padding: 1px 5px;
  background: var(--ef-block-bg);
  color: var(--ef-block-ink);
  letter-spacing: 0.04em;
}
.ef-sec-name {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--ink);
  letter-spacing: 0.02em;
}
.ef-sec-line {
  flex: 1;
  height: 1px;
  background: var(--border);
}
.ef-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 14px;
  width: 100%;
  min-width: 0;
}
.ef-cell {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}
.ef-cell :deep(.n-input),
.ef-cell :deep(.n-select) {
  width: 100%;
  min-width: 0;
}
.ef-cell.full {
  grid-column: 1 / -1;
}
.ef-lbl {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-2);
  display: flex;
  align-items: center;
}
.req-star {
  color: var(--danger);
  margin-inline-start: 3px;
}

.select-with-add {
  display: flex;
  align-items: center;
  gap: 4px;
}
.select-with-add :deep(.n-select) {
  flex: 1;
  min-width: 0;
}
.quick-dict-btn {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 15px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: border-color var(--dur-fast) var(--ease-out), background var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.quick-dict-btn:hover,
.quick-dict-btn.active {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--ink);
}
.inline-dict-panel {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 6px;
  border: 1px solid var(--accent-border);
  background: var(--bg-subtle);
}
.inline-dict-bar {
  display: flex;
  align-items: center;
  gap: 4px;
}
.inline-dict-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  max-height: 84px;
  overflow-y: auto;
}
.inline-dict-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 5px;
  font-size: 11px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--text);
}
.inline-dict-tag-del {
  border: 0;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  padding: 0 1px;
  line-height: 1;
  font-size: 12px;
}
.inline-dict-tag-del:hover {
  color: var(--danger);
}
.inline-dict-save {
  flex-shrink: 0;
  border: 0;
  padding: 3px 8px;
  font-size: 11px;
  font-weight: 700;
  background: var(--accent);
  color: var(--accent-ink);
  cursor: pointer;
}
.inline-dict-cancel {
  flex-shrink: 0;
  border: 0;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  padding: 2px 4px;
  font-size: 13px;
}
.inline-dict-cancel:hover {
  color: var(--ink);
}

.ef-drawer-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 13px 22px;
  border-top: 1px solid var(--border);
  background: var(--bg-subtle);
  flex-shrink: 0;
}
.preset-bar {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 10px 12px;
  border: 1px solid var(--accent-border);
  background: var(--bg-subtle);
}
.preset-bar-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.preset-eyebrow {
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--ink);
}
.batch-cnt {
  font-size: 10.5px;
  font-weight: 800;
  padding: 1px 6px;
  background: var(--ef-yellow);
  color: #141414;
}
.cat-scope-hint {
  font-size: 11px;
  color: var(--info);
}
.scan-mode-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-2);
  cursor: pointer;
  user-select: none;
}
.scan-mode-toggle input {
  accent-color: var(--accent);
  width: 14px;
  height: 14px;
  cursor: pointer;
}
.ef-foot-hint {
  font-size: 10px;
  letter-spacing: 0.08em;
  color: var(--muted);
}
.ef-foot-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.ef-btn-ghost {
  height: 32px;
  padding: 0 14px;
  border: 1px solid var(--border-strong);
  background: transparent;
  color: var(--text);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background var(--dur-fast) var(--ease-out);
}
.ef-btn-ghost:hover {
  background: var(--bg-hover);
}
.ef-btn-primary {
  height: 32px;
  padding: 0 18px;
  border: 1px solid var(--accent);
  background: var(--accent);
  color: var(--accent-ink);
  font-size: 12.5px;
  font-weight: 800;
  letter-spacing: 0.02em;
  cursor: pointer;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 0 100%);
  transition: opacity var(--dur-fast) var(--ease-out);
}
.ef-btn-primary:hover:not(:disabled) {
  opacity: 0.88;
}
.ef-btn-primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.picked-info {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  padding: 8px 10px;
  font-size: 11.5px;
  border: 1px solid var(--accent-border);
  background: var(--bg-subtle);
  color: var(--text-2);
}
.picked-info b {
  color: var(--ink);
}
.linked-badge {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 8px;
  font-size: 11px;
  border: 1px solid var(--accent-border);
  background: var(--accent-soft);
  color: var(--ink);
}
.linked-clear {
  border: 0;
  background: transparent;
  color: var(--ink);
  text-decoration: underline;
  font-size: 11px;
  cursor: pointer;
  padding: 0;
}

.scan-field-row {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  width: 100%;
}
.scan-field-row > :first-child {
  flex: 1;
  min-width: 0;
}

@media (max-width: 768px) {
  .asset-hub {
    --excel-shell-h: auto;
  }
  .hub-tabs {
    flex-wrap: nowrap;
    overflow-x: auto;
    scrollbar-width: none;
    -webkit-overflow-scrolling: touch;
    padding: 5px 6px;
  }
  .hub-tabs::-webkit-scrollbar {
    display: none;
  }
  .hub-tab {
    flex-shrink: 0;
    min-height: 36px;
    padding: 0 12px;
    font-size: 12.5px;
  }
  .ef-drawer-foot {
    flex-wrap: wrap;
    padding-bottom: max(12px, var(--ef-safe-bottom, 0px));
  }
}

@media (max-width: 600px) {
  .ef-form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
