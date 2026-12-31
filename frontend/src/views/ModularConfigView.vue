<template>
  <div class="mod-page">
    <!-- 1. Module Pool: Split into Sidebar Top-Level Core vs Business Ledger Sub-Modules -->
    <section class="surface-card sec-box">
      <div class="sec-head">
        <div>
          <h3 class="sec-title">台账模块池</h3>
          <p class="sec-desc">点击任意模块卡片切换下方字段与排版编辑区；按侧边栏层级分为「一级核心模块」与「业务台账子模块」</p>
        </div>
        <n-button type="primary" size="small" @click="openModModal()">+ 新增业务台账</n-button>
      </div>

      <!-- Tier 1: Top-level Sidebar Core Module -->
      <div v-if="coreModules.length" class="tier-block">
        <div class="tier-head">
          <span class="tier-num mono">01</span>
          <span class="tier-title">侧边栏一级核心模块</span>
          <span class="tier-sub">唯一内置核心 · 仅锁定 4 个核心骨架（固资号/SN 双锚点 + 状态/领用人流转引擎），其余所有属性（含部门）均可自由增删</span>
        </div>
        <div class="mod-grid">
          <div
            v-for="m in coreModules"
            :key="m.module_key"
            class="mod-card core-card spot-card"
            :class="{ active: activeScope === m.module_key }"
            @pointermove="onSpotMove"
            @click="selectScope(m.module_key)"
          >
            <div class="mod-card-top">
              <span class="mod-dot" :style="{ background: m.color || '#fffa00' }" />
              <span class="mod-name truncate">{{ m.name }}</span>
              <span class="mod-core-tag">一级核心</span>
              <span v-if="activeScope === m.module_key" class="mod-editing-tag">编辑中</span>
            </div>
            <div class="mod-desc">{{ m.description || m.module_key }}</div>
            <div class="mod-actions" @click.stop>
              <n-button size="tiny" quaternary @click="openModModal(m)">编辑名称</n-button>
            </div>
          </div>
        </div>
      </div>

      <!-- Tier 2: Sub-modules under 业务台账 -->
      <div class="tier-block">
        <div class="tier-head">
          <span class="tier-num mono">02</span>
          <span class="tier-title">「业务台账」下属子模块</span>
          <span class="tier-sub">全部支持自由新增与删除 · 新建台账自动绑定「固资号 + SN」双核心锚点，支持一键带出主资产、快速导入与实时引用列 (VLOOKUP)</span>
        </div>
        <div class="mod-grid">
          <div
            v-for="m in subLedgerModules"
            :key="m.module_key"
            class="mod-card spot-card"
            :class="{ active: activeScope === m.module_key }"
            @pointermove="onSpotMove"
            @click="selectScope(m.module_key)"
          >
            <div class="mod-card-top">
              <span class="mod-dot" :style="{ background: m.color || '#38bdf8' }" />
              <span class="mod-name truncate">{{ m.name }}</span>
              <span class="mod-sub-tag">{{ m.is_builtin ? '内置子模块' : '子模块' }}</span>
              <span v-if="activeScope === m.module_key" class="mod-editing-tag">编辑中</span>
            </div>
            <div class="mod-desc">{{ m.description || m.module_key }}</div>
            <div class="mod-actions" @click.stop>
              <n-button size="tiny" quaternary @click="openModModal(m)">编辑</n-button>
              <n-button v-if="!m.is_builtin" size="tiny" quaternary type="error" @click="deleteModule(m)">删除</n-button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 2. Field Groups & Layout Editor -->
    <section class="surface-card sec-box">
      <div class="sec-head">
        <div class="sec-head-left">
          <div>
            <h3 class="sec-title">
              字段与分组排版
              <span class="scope-pill mono">{{ currentModuleName }}</span>
              <span v-if="dirty" class="dirty-pill">未保存变更</span>
            </h3>
            <p class="sec-desc">按分组管理字段顺序、表格列显示与新增自定义字段；空字段删除后会同步物理清理数据库列</p>
          </div>
        </div>
        <div class="sec-tools">
          <n-input v-model:value="filterQ" size="small" clearable placeholder="搜索字段名 / key..." style="width: 200px" />
          <n-button v-if="activeScope !== 'asset'" size="small" type="info" secondary @click="openRefModal">+ 引用主资产列</n-button>
          <n-button size="small" secondary @click="addGroup">+ 新增分组</n-button>
          <n-button size="small" secondary @click="resetLayout">恢复默认</n-button>
          <n-button size="small" type="primary" :loading="saving" @click="saveLayout">保存排版</n-button>
        </div>
      </div>

      <n-spin :show="loading">
        <div v-if="!groupedFields.length" class="empty-hint">暂无字段配置</div>

        <div v-for="(grp, gIdx) in groupedFields" :key="grp.name" class="grp-block">
          <div class="grp-head">
            <div class="grp-head-left">
              <span class="grp-title">{{ grp.name }}</span>
              <span class="grp-count mono tnum">{{ grp.items.length }} 项</span>
            </div>
            <div class="grp-head-actions">
              <n-button size="tiny" type="primary" secondary @click="openAddField(grp.name)">+ 添加字段</n-button>
              <n-button size="tiny" secondary @click="renameGroup(grp.name)">重命名</n-button>
              <n-button size="tiny" secondary :disabled="Boolean(filterQ.trim()) || gIdx === 0" :title="filterQ.trim() ? '清空搜索后可调整分组顺序' : '上移分组'" @click="moveGroup(gIdx, -1)">↑</n-button>
              <n-button size="tiny" secondary :disabled="Boolean(filterQ.trim()) || gIdx === groupedFields.length - 1" :title="filterQ.trim() ? '清空搜索后可调整分组顺序' : '下移分组'" @click="moveGroup(gIdx, 1)">↓</n-button>
            </div>
          </div>

          <div class="field-grid">
            <div v-for="f in grp.items" :key="f.key" class="field-card" :class="{ hiddenField: f.visible === false, refCard: f.is_ref || String(f.key).startsWith('ref:') }">
              <div class="field-main">
                <div class="field-label-row">
                  <span class="field-label truncate">{{ f.label }}</span>
                  <span v-if="f.is_ref || String(f.key).startsWith('ref:')" class="ref-pill" title="实时引用自主资产台账，随主资产同步变更">实时引用</span>
                  <span v-else-if="f.locked && f.lock_role === 'anchor'" class="lock-pill anchor" title="跨表双键锚定核心字段（固资号 / SN），禁止物理删除">🔒 锚点</span>
                  <span v-else-if="f.locked" class="lock-pill" title="流转引擎字段（状态 / 领用人），禁止物理删除">🔒 流程引擎</span>
                </div>
                <div class="field-meta mono truncate">{{ typeLabel(f.field_type || f.type) }} · {{ f.key }}</div>
                <div v-if="Array.isArray(f.categories) && f.categories.length" class="field-cat-row">
                  <span class="cat-chip">仅: {{ f.categories.join(' · ') }}</span>
                </div>
              </div>
              <div class="field-right">
                <div class="field-hover-ops">
                  <button type="button" class="mini-op" title="上移" @click="moveField(f.key, -1)">↑</button>
                  <button type="button" class="mini-op" title="下移" @click="moveField(f.key, 1)">↓</button>
                  <button type="button" class="mini-op" title="编辑配置" @click="editFieldLabel(f)">改</button>
                  <button v-if="!f.locked && f.key !== 'asset_tag'" type="button" class="mini-op danger" title="删除字段" @click="removeField(f)">删</button>
                </div>
                <button
                  type="button"
                  class="vis-pill"
                  :class="{ on: f.visible !== false }"
                  @click="toggleVisible(f)"
                >
                  {{ f.visible !== false ? '显示' : '已隐藏' }}
                </button>
              </div>
            </div>
          </div>
        </div>
      </n-spin>
    </section>

    <!-- Create/Edit Business Module Modal -->
    <n-modal v-model:show="showModModal" preset="card" :title="editingMod ? '编辑业务台账' : '新增业务台账'" style="max-width: 460px">
      <n-form label-placement="left" label-width="86">
        <n-form-item label="台账名称">
          <n-input v-model:value="modForm.name" placeholder="例如：网络设备台账 / 许可证台账" />
        </n-form-item>
        <n-form-item v-if="!editingMod" label="英文标识">
          <n-input v-model:value="modForm.module_key" placeholder="留空自动生成，如 net_devices" />
        </n-form-item>
        <n-form-item label="描述说明">
          <n-input v-model:value="modForm.description" placeholder="简短描述用途" />
        </n-form-item>
        <n-form-item label="主题色">
          <n-input v-model:value="modForm.color" placeholder="#38bdf8" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showModModal = false">取消</n-button>
          <n-button type="primary" @click="submitMod">保存</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- Add Custom Field Modal -->
    <n-modal v-model:show="showFieldModal" preset="card" :title="`添加字段到「${fieldForm.group}」`" style="max-width: 500px">
      <n-form label-placement="left" label-width="92">
        <n-form-item label="字段名称">
          <n-input v-model:value="fieldForm.label" placeholder="例如：主机名 / 机柜编号 / 维保到期日" />
        </n-form-item>
        <n-form-item label="字段类型">
          <n-select v-model:value="fieldForm.field_type" :options="fieldTypeOptions" />
        </n-form-item>
        <n-form-item v-if="fieldForm.field_type === 'select'" label="下拉选项">
          <n-input v-model:value="fieldForm.optionsText" placeholder="用逗号分隔，如：是,否 或 正常,异常" />
        </n-form-item>
        <n-form-item v-if="activeScope === 'asset'" label="适用设备分类">
          <div style="width: 100%; display: flex; flex-direction: column; gap: 4px">
            <n-select
              v-model:value="fieldForm.categories"
              multiple
              filterable
              tag
              clearable
              :options="assetCategoryOptions"
              placeholder="留空 = 全部设备通用；指定后仅对应分类入库时显示"
            />
            <div class="dict-hint">借鉴 Shelf.nu：如为主机名/MAC 勾选「笔记本、台式机、服务器」，登记显示器时表单自动保持清爽</div>
          </div>
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showFieldModal = false">取消</n-button>
          <n-button type="primary" @click="submitAddField">添加</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- Edit Field & Dropdown Dictionary Modal -->
    <n-modal v-model:show="showEditFieldModal" preset="card" :title="`配置字段「${editFieldForm.label || editFieldForm.key}」`" style="max-width: 520px">
      <n-form label-placement="left" label-width="92">
        <n-form-item label="显示名称">
          <n-input v-model:value="editFieldForm.label" placeholder="输入字段显示名" />
        </n-form-item>
        <n-form-item label="所属分组">
          <n-input v-model:value="editFieldForm.group" placeholder="例如：基础信息 / 归属与位置" />
        </n-form-item>
        <n-form-item v-if="!editFieldForm.isRef" label="输入方式">
          <n-select v-model:value="editFieldForm.field_type" :options="fieldTypeOptions" />
        </n-form-item>
        <n-form-item v-if="!editFieldForm.isRef && editFieldForm.field_type === 'select'" label="下拉选项字典">
          <div style="width: 100%; display: flex; flex-direction: column; gap: 6px">
            <n-input
              v-model:value="editFieldForm.optionsText"
              type="textarea"
              :autosize="{ minRows: 3, maxRows: 6 }"
              placeholder="每行一个或用逗号分隔，例如：&#10;Lenovo, Dell, HP, Apple, 华为, 华硕"
            />
            <div class="dict-hint">新增资产或行内编辑时可直接下拉选择，也支持临时手输新值</div>
          </div>
        </n-form-item>
        <n-form-item v-if="activeScope === 'asset' && !editFieldForm.locked && editFieldForm.key !== 'category'" label="适用设备分类">
          <div style="width: 100%; display: flex; flex-direction: column; gap: 4px">
            <n-select
              v-model:value="editFieldForm.categories"
              multiple
              filterable
              tag
              clearable
              :options="assetCategoryOptions"
              placeholder="留空 = 全部设备通用；指定后仅对应分类入库时显示"
            />
            <div class="dict-hint">仅对新增入库表单按分类动态显示生效，不影响表格历史数据</div>
          </div>
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showEditFieldModal = false">取消</n-button>
          <n-button type="primary" :loading="saving" @click="submitEditField">保存并生效</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- Live VLOOKUP Reference Columns Picker Modal -->
    <n-modal v-model:show="showRefModal" preset="card" :title="`为「${currentModuleName}」挂载主资产实时引用列 (VLOOKUP)`" style="max-width: 560px">
      <div class="ref-modal-tip">
        勾选要从<strong>资产台账</strong>实时同步显示的列（含自定义字段）。子台账无需重复录入，只要固资号或 SN 码锚定成功，主资产一改这里自动秒级同步，导出 Excel 也会自动带出。
      </div>
      <div v-if="!masterAssetFields.length" class="empty-hint">正在加载主资产字段...</div>
      <div v-else class="ref-pick-grid">
        <label
          v-for="mf in masterAssetFields"
          :key="mf.key"
          class="ref-pick-item"
          :class="{ checked: selectedRefKeys.includes(mf.key) }"
        >
          <input
            type="checkbox"
            :checked="selectedRefKeys.includes(mf.key)"
            @change="toggleRefKey(mf.key)"
          />
          <div class="ref-pick-info">
            <span class="ref-pick-lbl">{{ mf.label }}</span>
            <span class="ref-pick-meta mono">{{ mf.group }} · {{ mf.key }}</span>
          </div>
        </label>
      </div>
      <template #footer>
        <n-space justify="space-between" align="center" style="width: 100%">
          <span class="dict-hint mono">已选 {{ selectedRefKeys.length }} 个实时引用列</span>
          <n-space>
            <n-button @click="showRefModal = false">取消</n-button>
            <n-button type="primary" :loading="saving" @click="applyRefColumns">保存引用列</n-button>
          </n-space>
        </n-space>
      </template>
    </n-modal>

    <!-- Group Add / Rename Modal (Replaces window.prompt) -->
    <n-modal v-model:show="showGroupModal" preset="card" :title="groupModalMode === 'add' ? '新增字段分组' : '重命名字段分组'" style="width: min(420px, 94vw)">
      <n-form label-placement="top" @submit.prevent="submitGroupModal">
        <n-form-item :label="groupModalMode === 'add' ? '新分组名称' : `将分组「${groupModalOldName}」重命名为`">
          <n-input
            v-model:value="groupModalValue"
            placeholder="例如：网络与安全 / 维保与财务"
            @keyup.enter="submitGroupModal"
          />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showGroupModal = false">取消</n-button>
          <n-button type="primary" @click="submitGroupModal">确认</n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import {
  NButton, NForm, NFormItem, NInput, NModal, NSelect, NSpace, NSpin,
  useDialog, useMessage,
} from 'naive-ui'
import { api, apiDelete, jsonPost, jsonPut, type LedgerModule } from '@/api/client'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const msg = useMessage()
const dialog = useDialog()

const activeScope = ref('asset')
const layoutItems = ref<any[]>([])
const customFields = ref<any[]>([])
const loading = ref(false)
const saving = ref(false)
const dirty = ref(false)
const filterQ = ref('')

const showModModal = ref(false)
const editingMod = ref<LedgerModule | null>(null)
const modForm = reactive({ name: '', module_key: '', description: '', color: '#38bdf8' })

const showFieldModal = ref(false)
const fieldForm = reactive({ label: '', field_type: 'text', optionsText: '', group: '基础信息', categories: [] as string[] })

const showEditFieldModal = ref(false)
const editFieldTarget = ref<any>(null)
const editFieldForm = reactive({
  key: '', label: '', group: '基础信息', field_type: 'text', optionsText: '',
  categories: [] as string[], locked: false, isRef: false,
})

const showRefModal = ref(false)
const masterAssetFields = ref<any[]>([])
const selectedRefKeys = ref<string[]>([])

const showGroupModal = ref(false)
const groupModalMode = ref<'add' | 'rename'>('add')
const groupModalOldName = ref('')
const groupModalValue = ref('')

const assetCategoryOptions = computed(() => {
  const catItem = layoutItems.value.find((x) => x.key === 'category')
  const raw: string[] = Array.isArray(catItem?.options) && catItem.options.length
    ? catItem.options
    : ['笔记本', '台式机', '显示器', '外设', '网络设备', '服务器', '其他']
  return raw.map((c) => ({ label: c, value: c }))
})

const fieldTypeOptions = [
  { label: '单行文本 (text)', value: 'text' },
  { label: '数字 (number)', value: 'number' },
  { label: '日期 (date)', value: 'date' },
  { label: '下拉选择 (select)', value: 'select' },
  { label: '多行备注 (textarea)', value: 'textarea' },
]

const businessModules = computed(() => store.modules || [])
const coreModules = computed(() => (store.modules || []).filter((m) => m.module_key === 'asset'))
const subLedgerModules = computed(() => (store.modules || []).filter((m) => m.module_key !== 'asset'))

const currentModuleName = computed(() => {
  const m = businessModules.value.find((x) => x.module_key === activeScope.value)
  return m ? m.name : activeScope.value
})

const groupedFields = computed(() => {
  const q = filterQ.value.trim().toLowerCase()
  const groups: Array<{ name: string; items: any[] }> = []
  const map = new Map<string, any[]>()
  for (const item of layoutItems.value) {
    if (q && !String(item.label || '').toLowerCase().includes(q) && !String(item.key || '').toLowerCase().includes(q)) {
      continue
    }
    const g = item.group || '默认分组'
    if (!map.has(g)) {
      map.set(g, [])
      groups.push({ name: g, items: map.get(g)! })
    }
    map.get(g)!.push(item)
  }
  return groups
})

function onSpotMove(e: PointerEvent) {
  const el = e.currentTarget as HTMLElement | null
  if (!el) return
  const r = el.getBoundingClientRect()
  el.style.setProperty('--mx', `${e.clientX - r.left}px`)
  el.style.setProperty('--my', `${e.clientY - r.top}px`)
}

function typeLabel(t?: string) {
  const m: Record<string, string> = { text: '文本', number: '数字', date: '日期', select: '下拉', textarea: '多行', boolean: '开关', ref: '实时引用' }
  return m[t || 'text'] || t || '文本'
}

async function selectScope(scope: string) {
  activeScope.value = scope
  await loadScope()
}

async function loadScope() {
  loading.value = true
  try {
    const [lay, cfs] = await Promise.all([
      api(`/api/layouts/${activeScope.value}`),
      api(`/api/custom-fields?scope=${encodeURIComponent(activeScope.value)}`),
    ])
    layoutItems.value = Array.isArray(lay) ? lay : []
    customFields.value = Array.isArray(cfs) ? cfs : []
    dirty.value = false
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    loading.value = false
  }
}

function toggleVisible(f: any) {
  f.visible = f.visible === false ? true : false
  dirty.value = true
}

function moveField(key: string, delta: number) {
  const idx = layoutItems.value.findIndex((x) => x.key === key)
  if (idx < 0) return
  const groupName = layoutItems.value[idx].group || '默认分组'
  // Swap only with adjacent field inside the same group
  const sameGroupIndices: number[] = []
  layoutItems.value.forEach((x, i) => {
    if ((x.group || '默认分组') === groupName) sameGroupIndices.push(i)
  })
  const posInGroup = sameGroupIndices.indexOf(idx)
  const targetPos = posInGroup + delta
  if (posInGroup < 0 || targetPos < 0 || targetPos >= sameGroupIndices.length) return
  const swapIdx = sameGroupIndices[targetPos]
  const tmp = layoutItems.value[idx]
  layoutItems.value[idx] = layoutItems.value[swapIdx]
  layoutItems.value[swapIdx] = tmp
  dirty.value = true
}

function editFieldLabel(f: any) {
  editFieldTarget.value = f
  editFieldForm.key = f.key
  editFieldForm.label = f.label || f.key
  editFieldForm.group = f.group || '基础信息'
  editFieldForm.field_type = f.field_type || f.type || 'text'
  editFieldForm.optionsText = Array.isArray(f.options) ? f.options.join('\n') : ''
  editFieldForm.categories = Array.isArray(f.categories) ? [...f.categories] : []
  editFieldForm.locked = !!f.locked
  editFieldForm.isRef = !!(f.is_ref || String(f.key).startsWith('ref:'))
  showEditFieldModal.value = true
}

async function submitEditField() {
  const f = editFieldTarget.value
  if (!f) return
  const nextLabel = editFieldForm.label.trim()
  if (!nextLabel) return msg.warning('显示名称不能为空')
  f.label = nextLabel
  f.group = editFieldForm.group.trim() || '基础信息'
  if (!editFieldForm.isRef) {
    f.field_type = editFieldForm.field_type || 'text'
    if (f.field_type === 'select') {
      const seen = new Set<string>()
      f.options = editFieldForm.optionsText
        .split(/[\n,，、;；]+/)
        .map((s) => s.trim())
        .filter((s) => {
          if (!s || seen.has(s)) return false
          seen.add(s)
          return true
        })
    } else {
      f.options = []
    }
    if (activeScope.value === 'asset' && !f.locked && f.key !== 'category') {
      f.categories = [...editFieldForm.categories]
    }
  }
  dirty.value = true
  showEditFieldModal.value = false
  await saveLayout()
}

async function openRefModal() {
  showRefModal.value = true
  selectedRefKeys.value = layoutItems.value
    .filter((x) => x.is_ref || String(x.key).startsWith('ref:'))
    .map((x) => x.ref_key || String(x.key).replace(/^ref:/, ''))
  try {
    const lay = await api('/api/layouts/asset')
    masterAssetFields.value = (Array.isArray(lay) ? lay : []).filter((x: any) => x.key !== 'asset_tag')
  } catch (e: any) {
    msg.error(e.message)
  }
}

function toggleRefKey(k: string) {
  const idx = selectedRefKeys.value.indexOf(k)
  if (idx >= 0) selectedRefKeys.value.splice(idx, 1)
  else selectedRefKeys.value.push(k)
}

async function applyRefColumns() {
  const keepNonRef = layoutItems.value.filter((x) => !(x.is_ref || String(x.key).startsWith('ref:')))
  const existingRefMap = new Map<string, any>()
  for (const x of layoutItems.value) {
    if (x.is_ref || String(x.key).startsWith('ref:')) {
      existingRefMap.set(x.ref_key || String(x.key).replace(/^ref:/, ''), x)
    }
  }
  const masterMap = new Map<string, any>()
  for (const m of masterAssetFields.value) masterMap.set(m.key, m)

  const newRefs = selectedRefKeys.value.map((rk) => {
    if (existingRefMap.has(rk)) return existingRefMap.get(rk)
    const mf = masterMap.get(rk)
    return {
      key: `ref:${rk}`,
      ref_key: rk,
      is_ref: true,
      label: mf ? `${mf.label}` : rk,
      group: '主资产实时引用',
      visible: true,
      locked: false,
      field_type: 'ref',
    }
  })

  layoutItems.value = [...keepNonRef, ...newRefs]
  showRefModal.value = false
  await saveLayout()
  await loadScope()
}

function addGroup() {
  groupModalMode.value = 'add'
  groupModalOldName.value = ''
  groupModalValue.value = ''
  showGroupModal.value = true
}

function renameGroup(oldName: string) {
  groupModalMode.value = 'rename'
  groupModalOldName.value = oldName
  groupModalValue.value = oldName
  showGroupModal.value = true
}

function submitGroupModal() {
  const next = groupModalValue.value.trim()
  if (!next) {
    msg.warning('分组名称不能为空')
    return
  }
  showGroupModal.value = false
  if (groupModalMode.value === 'add') {
    openAddField(next)
  } else if (next !== groupModalOldName.value) {
    for (const item of layoutItems.value) {
      if ((item.group || '默认分组') === groupModalOldName.value) item.group = next
    }
    dirty.value = true
  }
}

function moveGroup(gIdx: number, delta: number) {
  if (filterQ.value.trim()) {
    msg.info('请先清空搜索词后再调整分组顺序')
    return
  }
  // Always operate on the full unfiltered group order to guarantee zero dropped fields
  const allNames: string[] = []
  for (const x of layoutItems.value) {
    const g = x.group || '默认分组'
    if (!allNames.includes(g)) allNames.push(g)
  }
  const target = gIdx + delta
  if (target < 0 || target >= allNames.length) return
  const [nm] = allNames.splice(gIdx, 1)
  allNames.splice(target, 0, nm)
  const reordered: any[] = []
  for (const n of allNames) {
    reordered.push(...layoutItems.value.filter((x) => (x.group || '默认分组') === n))
  }
  layoutItems.value = reordered
  dirty.value = true
}

async function saveLayout() {
  saving.value = true
  try {
    await jsonPost(`/api/layouts/${activeScope.value}`, { items: layoutItems.value })
    dirty.value = false
    msg.success('排版与字段显示配置已保存')
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    saving.value = false
  }
}

function resetLayout() {
  dialog.warning({
    title: '恢复默认排版',
    content: `确认将「${currentModuleName.value}」的字段顺序与分组恢复为默认设置？`,
    positiveText: '确认恢复',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await apiDelete(`/api/layouts/${activeScope.value}`)
        msg.success('已恢复默认排版')
        await loadScope()
      } catch (e: any) { msg.error(e.message) }
    },
  })
}

function openAddField(groupName: string) {
  Object.assign(fieldForm, { label: '', field_type: 'text', optionsText: '', group: groupName, categories: [] })
  showFieldModal.value = true
}

async function submitAddField() {
  if (!fieldForm.label.trim()) return msg.warning('请输入字段名称')
  const options = fieldForm.field_type === 'select'
    ? fieldForm.optionsText.split(/[,，]/).map((s) => s.trim()).filter(Boolean)
    : []
  try {
    const created = await jsonPost('/api/custom-fields', {
      scope: activeScope.value,
      label: fieldForm.label.trim(),
      field_type: fieldForm.field_type,
      options,
      categories: activeScope.value === 'asset' ? [...fieldForm.categories] : [],
    })
    // Place newly created field in target group
    await loadScope()
    const added = layoutItems.value.find(
      (x) => x.key === `cf:${created.field_key}` || x.key === created.field_key
    )
    if (added) {
      added.group = fieldForm.group
      if (activeScope.value === 'asset') added.categories = [...fieldForm.categories]
      await jsonPost(`/api/layouts/${activeScope.value}`, { items: layoutItems.value })
    }
    showFieldModal.value = false
    msg.success(`字段「${fieldForm.label.trim()}」已添加`)
    await loadScope()
  } catch (e: any) {
    msg.error(e.message)
  }
}

async function removeField(f: any) {
  if (f.is_ref || String(f.key).startsWith('ref:')) {
    layoutItems.value = layoutItems.value.filter((x) => x.key !== f.key)
    await saveLayout()
    msg.success(`已移除主资产引用列「${f.label}」`)
    return
  }
  try {
    const usage = await api(`/api/fields/check-usage?scope=${encodeURIComponent(activeScope.value)}&key=${encodeURIComponent(f.key)}`)
    if (usage.count > 0) {
      msg.warning(`该字段在台账中已有 ${usage.count} 条非空数据，请先清空对应数据再删除字段`)
      return
    }
  } catch (_) {}

  dialog.warning({
    title: '永久删除字段',
    content: `确认删除字段「${f.label}」(${f.key})？删除后会同步清理数据库对应列，不可恢复。`,
    positiveText: '确认删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const cf = customFields.value.find(
          (c) => c.id === f.cf_id || `cf:${c.field_key}` === f.key || c.field_key === f.key
        )
        if (cf) {
          await apiDelete(`/api/custom-fields/${cf.id}`)
        } else {
          await jsonPost('/api/fields/drop', { scope: activeScope.value, key: f.key })
        }
        msg.success(`字段「${f.label}」已删除`)
        await loadScope()
      } catch (e: any) { msg.error(e.message) }
    },
  })
}

function openModModal(m?: LedgerModule) {
  editingMod.value = m || null
  if (m) {
    Object.assign(modForm, { name: m.name, module_key: m.module_key, description: m.description || '', color: m.color || '#38bdf8' })
  } else {
    Object.assign(modForm, { name: '', module_key: '', description: '', color: '#38bdf8' })
  }
  showModModal.value = true
}

async function submitMod() {
  if (!modForm.name.trim()) return msg.warning('请输入台账名称')
  try {
    if (editingMod.value) {
      await jsonPut(`/api/modules/${editingMod.value.module_key}`, {
        name: modForm.name.trim(),
        description: modForm.description.trim(),
        color: modForm.color || '#38bdf8',
        visible: true,
      })
      msg.success('已更新台账信息')
    } else {
      const created = await jsonPost('/api/modules', {
        name: modForm.name.trim(),
        module_key: modForm.module_key.trim(),
        description: modForm.description.trim(),
        color: modForm.color || '#38bdf8',
      })
      msg.success(`业务台账「${modForm.name.trim()}」已创建`)
      if (created?.module_key) activeScope.value = created.module_key
    }
    showModModal.value = false
    await store.loadModules()
    await loadScope()
  } catch (e: any) {
    msg.error(e.message)
  }
}

function deleteModule(m: LedgerModule) {
  dialog.warning({
    title: '删除业务台账',
    content: `确认删除台账「${m.name}」？若台账内仍有记录，系统将自动拦截；空台账删除后会同步删除数据表。`,
    positiveText: '确认删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await apiDelete(`/api/modules/${m.module_key}`)
        msg.success(`已删除「${m.name}」`)
        await store.loadModules()
        if (activeScope.value === m.module_key) {
          activeScope.value = businessModules.value[0]?.module_key || 'asset'
        }
        await loadScope()
      } catch (e: any) { msg.error(e.message) }
    },
  })
}

onMounted(async () => {
  await store.loadModules()
  if (subLedgerModules.value.length) {
    activeScope.value = subLedgerModules.value[0].module_key
  } else if (!businessModules.value.some((m) => m.module_key === activeScope.value) && businessModules.value.length) {
    activeScope.value = businessModules.value[0].module_key
  }
  await loadScope()
})
</script>

<style scoped>
.mod-page {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.sec-box {
  padding: 18px 20px;
}
.sec-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}
.sec-title {
  margin: 0;
  font-size: 15.5px;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 8px;
}
.sec-desc {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--muted);
}
.sec-tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.scope-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 2px;
  background: var(--ef-yellow);
  color: #141414;
}
.dirty-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 2px;
  background: var(--warn-bg);
  color: var(--warn);
  border: 1px solid var(--accent-border);
}

.tier-block {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.tier-block + .tier-block {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px dashed var(--border);
}
.tier-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.tier-num {
  font-size: 10.5px;
  font-weight: 700;
  padding: 1px 6px;
  background: var(--ef-block-bg);
  color: var(--ef-block-ink);
}
.tier-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--ink);
}
.tier-sub {
  font-size: 11.5px;
  color: var(--muted);
}
.mod-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 260px), 1fr));
  gap: 12px;
}
.mod-card {
  position: relative;
  padding: 14px 16px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  cursor: pointer;
  transition: border-color var(--dur-fast) var(--ease-out), transform var(--dur-fast) var(--ease-out), background-color var(--dur-fast) var(--ease-out);
}
.mod-card::after {
  content: "";
  position: absolute;
  top: -1px;
  left: 0;
  width: 100%;
  height: 2px;
  background: var(--ef-yellow);
  transform: scaleX(0);
  transform-origin: left;
  transition: transform 170ms var(--ease-out);
}
.mod-card:hover {
  border-color: var(--border-strong);
  background: var(--bg-hover);
  transform: translateY(-2px);
}
.mod-card:hover::after {
  transform: scaleX(1);
}
.mod-card.active {
  border-color: var(--ink);
  background: var(--panel);
  box-shadow: inset 3px 0 0 var(--ef-yellow);
}
.mod-card.active::after {
  transform: scaleX(1);
}
.mod-card-top {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 5px;
}
.mod-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex-shrink: 0;
}
.mod-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
  flex: 1;
}
.mod-core-tag {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 2px;
  border: 1px solid var(--accent-border);
  background: var(--accent-soft);
  color: var(--ink);
  white-space: nowrap;
}
.mod-sub-tag {
  font-size: 10px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 2px;
  border: 1px solid var(--border);
  background: var(--bg-elevated);
  color: var(--muted);
  white-space: nowrap;
}
.mod-editing-tag {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 2px;
  background: var(--ef-yellow);
  color: #141414;
  font-weight: 800;
  white-space: nowrap;
}
.field-label-row {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.lock-pill {
  font-size: 10px;
  font-weight: 600;
  padding: 0 5px;
  line-height: 17px;
  border-radius: 2px;
  border: 1px solid var(--border-strong);
  color: var(--text-2);
  background: var(--bg-subtle);
  flex-shrink: 0;
}
.lock-pill.anchor {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--ink);
  font-weight: 700;
}
.ref-pill {
  font-size: 10px;
  font-weight: 700;
  padding: 0 6px;
  line-height: 17px;
  border-radius: 2px;
  border: 1px solid var(--info);
  color: var(--info);
  background: var(--panel);
  flex-shrink: 0;
}
.field-card.refCard {
  border-style: dashed;
  border-color: color-mix(in srgb, var(--info) 45%, var(--border));
}
.field-cat-row {
  margin-top: 4px;
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.cat-chip {
  font-size: 10.5px;
  padding: 1px 6px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--text-2);
}
.ref-modal-tip {
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--text-2);
  padding: 10px 12px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  margin-bottom: 14px;
}
.ref-pick-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 8px;
  max-height: 360px;
  overflow-y: auto;
}
.ref-pick-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  cursor: pointer;
}
.ref-pick-item.checked {
  border-color: var(--info);
  background: var(--panel);
  box-shadow: inset 3px 0 0 var(--info);
}
.ref-pick-info {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.ref-pick-lbl {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink);
}
.ref-pick-meta {
  font-size: 10.5px;
  color: var(--muted);
}
.dict-hint {
  font-size: 11.5px;
  color: var(--muted);
}
.mod-desc {
  font-size: 12px;
  line-height: 1.45;
  color: var(--text-2);
  margin-bottom: 10px;
}
.mod-actions {
  display: flex;
  gap: 6px;
}

.grp-block {
  border-top: 1px solid var(--border);
  padding: 14px 0 18px;
}
.grp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.grp-head-left {
  display: flex;
  align-items: center;
  gap: 8px;
}
.grp-title {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--ink);
}
.grp-count {
  font-size: 11px;
  color: var(--muted);
}
.grp-head-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.field-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 292px), 1fr));
  gap: 10px;
}
.field-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  transition: border-color var(--dur-fast) var(--ease-out);
}
.field-card:hover {
  border-color: var(--border-strong);
}
.field-card.hiddenField {
  opacity: 0.56;
}
.field-main {
  min-width: 0;
  flex: 1;
}
.field-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
}
.field-meta {
  font-size: 11px;
  color: var(--muted);
  margin-top: 2px;
}
.field-right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.field-hover-ops {
  display: flex;
  gap: 3px;
  opacity: 0;
  transition: opacity 120ms var(--ease-out);
}
.field-card:hover .field-hover-ops {
  opacity: 1;
}
@media (hover: none), (pointer: coarse), (max-width: 768px) {
  .field-hover-ops {
    opacity: 1;
  }
  .mini-op {
    min-height: 28px;
    padding: 0 7px;
  }
}
.mini-op {
  height: 22px;
  padding: 0 5px;
  border-radius: 4px;
  border: 1px solid var(--border);
  background: transparent;
  color: var(--text-2);
  font-size: 11px;
  cursor: pointer;
}
.mini-op:hover { color: var(--ink); border-color: var(--border-strong); }
.mini-op.danger:hover { color: var(--danger); border-color: var(--danger); }

.vis-pill {
  height: 24px;
  padding: 0 8px;
  border-radius: 2px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--muted);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}
.vis-pill.on {
  border-color: var(--ef-yellow);
  background: var(--ef-yellow);
  color: #141414;
  font-weight: 700;
}
.empty-hint {
  padding: 30px 0;
  text-align: center;
  color: var(--muted);
}
</style>
