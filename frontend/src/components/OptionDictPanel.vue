<template>
  <div class="dict-wrap">
    <div class="dict-head">
      <div>
        <h4 class="dict-title">资产选项字典</h4>
        <p class="dict-desc">集中维护品牌、分类、存放位置、所属部门等下拉候选项；修改后立即同步到新增表单与表格行内编辑</p>
      </div>
      <div v-if="enableableFields.length" class="dict-promote">
        <n-select
          v-model:value="promoteKey"
          size="small"
          clearable
          placeholder="+ 把其他字段也设为下拉字典..."
          :options="enableableFields.map((f) => ({ label: `${f.label} (${f.key})`, value: f.key }))"
          style="width: 230px"
          @update:value="promoteField"
        />
      </div>
    </div>

    <n-spin :show="loading">
      <div class="dict-grid">
        <section v-for="f in selectFields" :key="f.key" class="dict-card">
          <div class="dict-card-head">
            <div class="dict-card-title-row">
              <span class="dict-card-title">{{ f.label }}</span>
              <span class="dict-key mono">{{ f.key }}</span>
            </div>
            <div class="dict-card-ops">
              <span class="dict-cnt mono tnum">{{ (f.options || []).length }} 项</span>
              <button
                v-if="f.key !== 'status'"
                type="button"
                class="dict-disable-btn"
                title="移除此字段的下拉字典，还原为自由文本输入"
                @click="disableDict(f)"
              >
                移除字典
              </button>
            </div>
          </div>

          <div class="dict-tags">
            <span v-if="!(f.options && f.options.length)" class="dict-empty">暂无预设项，在下方输入回车添加</span>
            <span v-for="opt in (f.options || [])" :key="opt" class="dict-tag">
              <span class="dict-tag-text">{{ opt }}</span>
              <button
                type="button"
                class="dict-tag-del"
                :aria-label="`删除 ${opt}`"
                title="移除此项"
                @click="removeOption(f, opt)"
              >
                ×
              </button>
            </span>
          </div>

          <div class="dict-add-row">
            <n-input
              v-model:value="drafts[f.key]"
              size="small"
              :placeholder="`新${f.label}，回车或逗号添加`"
              @keydown.enter="(e: KeyboardEvent) => onEnterAdd(e, f)"
            />
            <n-button size="small" type="primary" secondary :loading="savingKey === f.key" @click="addOptions(f)">
              + 添加
            </n-button>
          </div>
        </section>
      </div>
    </n-spin>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { NButton, NInput, NSelect, NSpin, useDialog, useMessage } from 'naive-ui'
import { api, jsonPost } from '@/api/client'

const props = withDefaults(defineProps<{ scope?: string }>(), { scope: 'asset' })
const emit = defineEmits<{ (e: 'updated'): void }>()

const msg = useMessage()
const dialog = useDialog()
const loading = ref(false)
const savingKey = ref('')
const items = ref<any[]>([])
const drafts = reactive<Record<string, string>>({})
const promoteKey = ref<string | null>(null)

const PRIORITY_KEYS = ['brand', 'category', 'location', 'department', 'status']

const selectFields = computed(() => {
  const list = items.value.filter((f) => f.field_type === 'select')
  return list.sort((a, b) => {
    const ia = PRIORITY_KEYS.indexOf(a.key)
    const ib = PRIORITY_KEYS.indexOf(b.key)
    if (ia >= 0 && ib >= 0) return ia - ib
    if (ia >= 0) return -1
    if (ib >= 0) return 1
    return 0
  })
})

const enableableFields = computed(() =>
  items.value.filter((f) => f.field_type === 'text' && f.key !== 'asset_tag' && f.key !== 'serial_number')
)

async function load() {
  loading.value = true
  try {
    const lay = await api(`/api/layouts/${props.scope}`)
    items.value = Array.isArray(lay) ? lay : []
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    loading.value = false
  }
}

function onEnterAdd(e: KeyboardEvent, f: any) {
  if (e.isComposing) return
  e.preventDefault()
  addOptions(f)
}

async function persistOptions(f: any, nextOptions: string[]) {
  savingKey.value = f.key
  try {
    const res = await jsonPost(`/api/layouts/${props.scope}/options`, {
      key: f.key,
      options: nextOptions,
      enable_select: true,
    })
    f.field_type = 'select'
    f.options = res.options || nextOptions
    emit('updated')
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    savingKey.value = ''
  }
}

async function addOptions(f: any) {
  const raw = String(drafts[f.key] || '').trim()
  if (!raw) return
  const parts = raw.split(/[\n,，、;；]+/).map((s) => s.trim()).filter(Boolean)
  if (!parts.length) return
  const cur: string[] = Array.isArray(f.options) ? [...f.options] : []
  const seen = new Set(cur)
  let added = 0
  for (const p of parts) {
    if (!seen.has(p)) {
      seen.add(p)
      cur.push(p)
      added++
    }
  }
  drafts[f.key] = ''
  if (!added) {
    msg.info('选项已存在，无需重复添加')
    return
  }
  await persistOptions(f, cur)
  msg.success(`已为「${f.label}」添加 ${added} 个选项`)
}

async function removeOption(f: any, opt: string) {
  const next = (f.options || []).filter((x: string) => x !== opt)
  await persistOptions(f, next)
  msg.success(`已移除「${opt}」`)
}

function disableDict(f: any) {
  dialog.warning({
    title: `移除「${f.label}」下拉字典`,
    content: `确认移除「${f.label}」的预设下拉选项并还原为普通文本输入？已有资产数据不受影响，随时可重新启用。`,
    positiveText: '确认移除',
    negativeText: '取消',
    onPositiveClick: async () => {
      savingKey.value = f.key
      try {
        await jsonPost(`/api/layouts/${props.scope}/options`, {
          key: f.key,
          options: [],
          enable_select: false,
        })
        f.field_type = 'text'
        f.options = []
        emit('updated')
        msg.success(`已移除「${f.label}」下拉字典`)
      } catch (e: any) {
        msg.error(e.message)
      } finally {
        savingKey.value = ''
      }
    },
  })
}

async function promoteField(key: string | null) {
  if (!key) return
  const f = items.value.find((x) => x.key === key)
  promoteKey.value = null
  if (!f) return
  await persistOptions(f, Array.isArray(f.options) ? f.options : [])
  msg.success(`已将「${f.label}」启用为下拉选项字典`)
}

defineExpose({ load })
onMounted(load)
</script>

<style scoped>
.dict-wrap {
  display: flex;
  flex-direction: column;
  gap: 14px;
  width: 100%;
  min-width: 0;
  overflow-x: hidden;
}
.dict-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  min-width: 0;
}
.dict-title {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--ink);
}
.dict-desc {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--muted);
}
.dict-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 12px;
  width: 100%;
  min-width: 0;
}
.dict-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  min-width: 0;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  background: var(--bg-subtle);
}
.dict-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.dict-card-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.dict-card-title {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ink);
}
.dict-key {
  font-size: 11px;
  color: var(--muted);
}
.dict-card-ops {
  display: flex;
  align-items: center;
  gap: 8px;
}
.dict-cnt {
  font-size: 11px;
  color: var(--muted);
}
.dict-disable-btn {
  border: 1px solid var(--border);
  background: transparent;
  color: var(--muted);
  font-size: 11px;
  padding: 1px 6px;
  cursor: pointer;
  transition: border-color var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.dict-disable-btn:hover {
  border-color: var(--danger);
  color: var(--danger);
}
.dict-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  min-height: 28px;
  align-items: center;
}
.dict-empty {
  font-size: 11.5px;
  color: var(--muted);
}
.dict-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 7px;
  border-radius: 3px;
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  font-size: 12px;
  color: var(--ink);
}
.dict-tag-del {
  border: 0;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  padding: 0 2px;
  line-height: 1;
  font-size: 13px;
}
.dict-tag-del:hover {
  color: var(--danger);
}
.dict-add-row {
  display: flex;
  gap: 6px;
  min-width: 0;
}
.dict-add-row :deep(.n-input) {
  flex: 1;
  min-width: 0;
}
</style>
