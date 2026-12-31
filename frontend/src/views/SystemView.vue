<template>
  <div class="surface-card sys-wrap">
    <!-- 1. Employees -->
    <div v-if="section === 'employees'">
      <div class="sys-head">
        <div>
          <h3 class="sys-title">员工档案</h3>
          <p class="sys-desc">关联资产领用与借用记录的员工名录</p>
        </div>
        <n-space class="sys-actions">
          <n-input v-model:value="empQ" size="small" clearable placeholder="搜索姓名 / 工号 / 部门..." class="sys-search-inp" @keyup.enter="load" />
          <n-button size="small" secondary @click="load">查询</n-button>
          <n-button v-if="store.canWrite" size="small" type="primary" @click="showEmpModal = true">+ 新增员工</n-button>
        </n-space>
      </div>
      <n-data-table :columns="empCols" :data="rows" size="small" :bordered="false" :loading="loading" :scroll-x="680" />

      <n-modal v-model:show="showEmpModal" preset="card" title="新增员工" style="width: min(440px, 94vw)">
        <n-form label-placement="left" label-width="76">
          <n-form-item label="工号"><n-input v-model:value="empForm.employee_no" /></n-form-item>
          <n-form-item label="姓名"><n-input v-model:value="empForm.name" /></n-form-item>
          <n-form-item label="部门"><n-input v-model:value="empForm.department" /></n-form-item>
          <n-form-item label="邮箱"><n-input v-model:value="empForm.email" /></n-form-item>
          <n-form-item label="电话"><n-input v-model:value="empForm.phone" /></n-form-item>
        </n-form>
        <template #footer>
          <n-space justify="end">
            <n-button @click="showEmpModal = false">取消</n-button>
            <n-button type="primary" @click="createEmp">保存</n-button>
          </n-space>
        </template>
      </n-modal>
    </div>

    <!-- 2. Audit Logs -->
    <div v-else-if="section === 'logs'">
      <div class="sys-head">
        <div>
          <h3 class="sys-title">字段级变更审计</h3>
          <p class="sys-desc">不可篡改的操作与字段差异记录（共 {{ logTotal }} 条，每页 {{ logPageSize }} 条）</p>
        </div>
        <n-space class="sys-actions">
          <n-input
            v-model:value="logQ"
            size="small"
            clearable
            placeholder="搜索资产号 / 操作人 / 详情..."
            class="sys-search-inp"
            @keyup.enter="() => { logPage = 1; load() }"
            @clear="() => { logPage = 1; load() }"
          />
          <n-button size="small" secondary @click="() => { logPage = 1; load() }">查询</n-button>
          <n-button size="small" secondary @click="load">刷新</n-button>
        </n-space>
      </div>
      <n-data-table :columns="logCols" :data="rows" size="small" :bordered="false" :loading="loading" :scroll-x="720" />
      <div v-if="logTotal > logPageSize" class="sys-pager">
        <n-pagination
          v-model:page="logPage"
          v-model:page-size="logPageSize"
          :item-count="logTotal"
          :page-sizes="[50, 100, 200]"
          show-size-picker
          size="small"
          @update:page="load"
          @update:page-size="() => { logPage = 1; load() }"
        />
      </div>
    </div>

    <!-- 3. Imports & Reports -->
    <div v-else-if="section === 'reports'">
      <div class="sys-head">
        <div>
          <h3 class="sys-title">导入与报表中心</h3>
          <p class="sys-desc">按目标台账下载导入模板、上传 Excel 批量导入，或一键生成周报/月报/全量报表</p>
        </div>
        <n-space>
          <n-button size="small" type="primary" @click="exportRep('full_ledger')">导出全量资产</n-button>
          <n-button size="small" secondary @click="exportRep('weekly_report')">近 7 天周报</n-button>
          <n-button size="small" secondary @click="exportRep('monthly_report')">本月月报</n-button>
          <n-button size="small" secondary @click="exportRep('annual_report')">年度报表</n-button>
        </n-space>
      </div>

      <div class="import-bar">
        <span class="import-lbl">目标台账：</span>
        <n-select v-model:value="importTarget" size="small" :options="importTargetOptions" class="sys-select-inp" />
        <n-button size="small" secondary tag="a" :href="templateUrl">下载 Excel 模板</n-button>
        <input ref="importFileRef" type="file" accept=".xlsx,.xls,.csv" style="display: none" @change="doImportFile" />
        <n-button v-if="store.canWrite" size="small" secondary :loading="importing" @click="importFileRef?.click()">
          上传并导入 Excel
        </n-button>
      </div>

      <n-data-table :columns="repCols" :data="rows" size="small" :bordered="false" :loading="loading" :scroll-x="680" />
    </div>

    <!-- 4. Full Settings Suite (5 Sub-tabs, 100% Native Vue 3) -->
    <div v-else>
      <n-tabs type="line" v-model:value="settingTab" @update:value="onSettingTab">
        <!-- Tab 1: Accounts & RBAC -->
        <n-tab-pane v-if="store.isAdmin" name="users" tab="账号与权限">
          <div class="sub-head">
            <span class="sub-hint">管理系统账号与角色权限（admin 管理员 / operator 现场操作员 / auditor 只读审计）</span>
            <n-button size="small" type="primary" @click="showUserModal = true">+ 新增账号</n-button>
          </div>
          <n-data-table :columns="userCols" :data="adminUsers" size="small" :bordered="false" :scroll-x="640" />

          <n-modal v-model:show="showUserModal" preset="card" title="新增系统账号" style="width: min(420px, 94vw)">
            <n-form label-placement="left" label-width="80">
              <n-form-item label="用户名"><n-input v-model:value="userForm.username" /></n-form-item>
              <n-form-item label="显示名称"><n-input v-model:value="userForm.display_name" /></n-form-item>
              <n-form-item label="初始密码"><n-input v-model:value="userForm.password" type="password" /></n-form-item>
              <n-form-item label="角色">
                <n-select v-model:value="userForm.role" :options="roleOptions" />
              </n-form-item>
            </n-form>
            <template #footer>
              <n-space justify="end">
                <n-button @click="showUserModal = false">取消</n-button>
                <n-button type="primary" @click="createUser">创建</n-button>
              </n-space>
            </template>
          </n-modal>

          <n-modal v-model:show="showResetPwdModal" preset="card" :title="`重置「${resetPwdTarget?.username || ''}」密码`" style="width: min(420px, 94vw)">
            <n-form label-placement="top" @submit.prevent="submitResetPwd">
              <n-form-item label="新密码（至少 6 位）">
                <n-input
                  v-model:value="resetPwdValue"
                  type="password"
                  show-password-on="click"
                  placeholder="输入新密码（至少 6 位）"
                  @keyup.enter="submitResetPwd"
                />
              </n-form-item>
            </n-form>
            <template #footer>
              <n-space justify="end">
                <n-button @click="showResetPwdModal = false">取消</n-button>
                <n-button type="primary" :loading="resetPwdSaving" @click="submitResetPwd">确认重置</n-button>
              </n-space>
            </template>
          </n-modal>
        </n-tab-pane>

        <!-- Tab 2: Change Password -->
        <n-tab-pane name="password" tab="修改密码">
          <div class="form-narrow">
            <n-form label-placement="top">
              <n-form-item label="当前密码">
                <n-input v-model:value="pwdForm.old_password" type="password" show-password-on="click" />
              </n-form-item>
              <n-form-item label="新密码（至少 6 位）">
                <n-input v-model:value="pwdForm.new_password" type="password" show-password-on="click" />
              </n-form-item>
              <n-button type="primary" @click="changePwd">更新密码</n-button>
            </n-form>
          </div>
        </n-tab-pane>

        <!-- Tab 3: Custom Branding -->
        <n-tab-pane v-if="store.isAdmin" name="brand" tab="自定义品牌">
          <div class="form-narrow">
            <n-form label-placement="top">
              <n-form-item label="站点名称">
                <n-input v-model:value="brandForm.site_name" placeholder="local-it" />
              </n-form-item>
              <n-form-item label="站点副标题">
                <n-input v-model:value="brandForm.site_subtitle" placeholder="例如：企业级现场 IT 资产与业务台账工作台" />
              </n-form-item>
              <n-form-item label="页脚文字">
                <n-input v-model:value="brandForm.footer_text" placeholder="例如：© 2026 企业现场 IT 运维工作台" />
              </n-form-item>
              <n-form-item label="企业 Logo">
                <n-space align="center">
                  <input ref="logoFileRef" type="file" accept="image/png,image/jpeg,image/webp" style="display: none" @change="uploadLogo" />
                  <n-button size="small" secondary @click="logoFileRef?.click()">上传 Logo</n-button>
                  <n-button v-if="store.brand.logo_url" size="small" quaternary type="error" @click="deleteLogo">移除 Logo</n-button>
                </n-space>
              </n-form-item>
              <n-button type="primary" @click="saveBrand">保存品牌设置</n-button>
            </n-form>
          </div>
        </n-tab-pane>

        <!-- Tab 4: AD / LDAP -->
        <n-tab-pane v-if="store.isAdmin" name="ldap" tab="AD 域控 / LDAP">
          <div class="form-wide">
            <n-form label-placement="left" label-width="150">
              <n-form-item label="启用 AD / LDAP 登录">
                <n-switch v-model:value="ldapForm.enabled" />
              </n-form-item>
              <n-form-item label="LDAP 服务器地址">
                <n-input v-model:value="ldapForm.server_url" placeholder="ldap://192.168.1.10:389 或 ldaps://..." />
              </n-form-item>
              <n-form-item label="域名 (UPN/NetBIOS)">
                <n-input v-model:value="ldapForm.domain" placeholder="corp.example.com" />
              </n-form-item>
              <n-form-item label="Base DN">
                <n-input v-model:value="ldapForm.base_dn" placeholder="DC=corp,DC=example,DC=com" />
              </n-form-item>
              <n-form-item label="服务账号 Bind DN">
                <n-input v-model:value="ldapForm.bind_dn" placeholder="CN=svc_itam,OU=Service,DC=corp,DC=example,DC=com" />
              </n-form-item>
              <n-form-item label="服务账号密码">
                <n-input v-model:value="ldapForm.bind_password" type="password" show-password-on="click" placeholder="留空表示不修改已存密码" />
              </n-form-item>
              <n-form-item label="Onsite 操作员组 DN">
                <n-input v-model:value="ldapForm.operator_group_dn" placeholder="CN=IT-Onsite,OU=Groups,DC=corp,DC=example,DC=com" />
              </n-form-item>
              <n-form-item label="非组内默认角色">
                <n-select v-model:value="ldapForm.default_role" :options="ldapDefaultRoleOptions" style="width: 240px" />
              </n-form-item>
              <n-space>
                <n-button type="primary" @click="saveLdap">保存 LDAP 配置</n-button>
                <n-button secondary @click="testLdap">测试域控连接</n-button>
                <n-button secondary @click="syncLdap">同步域控员工名录</n-button>
              </n-space>
            </n-form>
          </div>
        </n-tab-pane>

        <!-- Tab 5: AI Assistant Config -->
        <n-tab-pane v-if="store.isAdmin" name="ai" tab="AI 助手配置">
          <div class="form-wide">
            <n-form label-placement="left" label-width="150">
              <n-form-item label="API Base URL">
                <n-input v-model:value="aiForm.llm_base_url" placeholder="https://api.openai.com/v1 或本地 Ollama / vLLM 地址" />
              </n-form-item>
              <n-form-item label="API Key">
                <n-input v-model:value="aiForm.llm_api_key" type="password" show-password-on="click" placeholder="留空表示不修改已存 Key" />
              </n-form-item>
              <n-form-item label="模型名称">
                <n-input v-model:value="aiForm.llm_model" placeholder="如 gpt-4o-mini / qwen2.5:14b" />
              </n-form-item>
              <n-form-item label="写操作人工确认">
                <n-space align="center">
                  <n-switch v-model:value="aiForm.require_confirm_for_writes" />
                  <span class="sub-hint">开启后，AI 执行新增/修改/领用/删除前需人工点击确认</span>
                </n-space>
              </n-form-item>
              <n-form-item label="系统提示词">
                <n-input v-model:value="aiForm.system_prompt" type="textarea" :rows="3" />
              </n-form-item>
              <n-space>
                <n-button type="primary" @click="saveAiCfg">保存 AI 配置</n-button>
                <n-button secondary @click="testAiCfg">测试模型连通性</n-button>
              </n-space>
            </n-form>
          </div>
        </n-tab-pane>

        <!-- Tab 6: Asset Option Dictionary (GLPI / Snipe-IT style) -->
        <n-tab-pane v-if="store.canWrite" name="dicts" tab="选项字典">
          <OptionDictPanel scope="asset" />
        </n-tab-pane>
      </n-tabs>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, h, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  NButton, NDataTable, NForm, NFormItem, NInput, NModal, NPagination, NSelect,
  NSpace, NSwitch, NTabPane, NTabs, useDialog, useMessage,
} from 'naive-ui'
import { api, apiDelete, jsonPost, jsonPut } from '@/api/client'
import OptionDictPanel from '@/components/OptionDictPanel.vue'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const store = useAppStore()
const msg = useMessage()
const dialog = useDialog()

const section = computed(() => String(route.params.section || 'settings'))
const rows = ref<any[]>([])
const loading = ref(false)
const empQ = ref('')
const logQ = ref('')
const logPage = ref(1)
const logPageSize = ref(100)
const logTotal = ref(0)
const showEmpModal = ref(false)
const empForm = reactive({ employee_no: '', name: '', department: '', email: '', phone: '' })

/* Reports & Imports */
const importTarget = ref('assets')
const importing = ref(false)
const importFileRef = ref<HTMLInputElement | null>(null)
const importTargetOptions = computed(() => {
  const mods = store.modules || []
  const list = [{ label: '资产台账 (核心资产)', value: 'assets' }]
  for (const m of mods) {
    if (m.module_key === 'asset') continue
    list.push({
      label: `业务台账：${m.name}`,
      value: m.module_key,
    })
  }
  return list
})
const templateUrl = computed(() => {
  if (importTarget.value === 'assets') return '/api/import/template'
  if (importTarget.value === 'gmp') return '/api/gmp/import/template'
  return `/api/ledgers/${importTarget.value}/template`
})

/* Settings Sub-tabs */
const settingTab = ref(store.isAdmin ? 'users' : 'password')
const adminUsers = ref<any[]>([])
const showUserModal = ref(false)
const showResetPwdModal = ref(false)
const resetPwdTarget = ref<any>(null)
const resetPwdValue = ref('')
const resetPwdSaving = ref(false)
const userForm = reactive({ username: '', display_name: '', password: '', role: 'operator' })
const pwdForm = reactive({ old_password: '', new_password: '' })
const brandForm = reactive({ site_name: '', site_subtitle: '', footer_text: '' })
const logoFileRef = ref<HTMLInputElement | null>(null)
const ldapForm = reactive({
  enabled: false, server_url: '', domain: '', base_dn: '', bind_dn: '',
  bind_password: '', operator_group_dn: '', default_role: 'none',
})
const aiForm = reactive({
  llm_base_url: '', llm_api_key: '', llm_model: '', system_prompt: '',
  require_confirm_for_writes: true,
})

const roleOptions = [
  { label: '管理员 (admin)', value: 'admin' },
  { label: '现场操作员 (operator)', value: 'operator' },
  { label: '只读审计员 (auditor)', value: 'auditor' },
]

const ldapDefaultRoleOptions = [
  { label: '拒绝访问 (none · 推荐)', value: 'none' },
  { label: '只读审计员 (auditor)', value: 'auditor' },
  { label: '现场操作员 (operator)', value: 'operator' },
]

const empCols = computed(() => {
  const cols: any[] = [
    { title: '工号', key: 'employee_no', width: 110 },
    { title: '姓名', key: 'name', width: 110 },
    { title: '部门', key: 'department', width: 140 },
    { title: '电话', key: 'phone', width: 130, render: (r: any) => r.phone || '—' },
    { title: '邮箱', key: 'email', ellipsis: { tooltip: true } },
    { title: '状态', key: 'status', width: 80 },
  ]
  if (store.canWrite) {
    cols.push({
      title: '操作',
      key: 'ops',
      width: 90,
      align: 'center' as const,
      render: (r: any) =>
        h(NButton, { size: 'tiny', type: 'error', secondary: true, onClick: () => deleteEmp(r) }, () => '删除'),
    })
  }
  return cols
})
const logCols = [
  { title: '时间', key: 'created_at', width: 160, render: (r: any) => String(r.created_at || '').replace('T', ' ').slice(0, 16) },
  { title: '操作人', key: 'operator', width: 100 },
  { title: '模块', key: 'scope', width: 90 },
  { title: '动作', key: 'action', width: 110 },
  { title: '目标', key: 'asset_tag', width: 140 },
  { title: '详情', key: 'note', ellipsis: { tooltip: true } },
]
const repCols = [
  { title: '文件名', key: 'filename', ellipsis: { tooltip: true } },
  {
    title: '大小 (KB)',
    key: 'size_kb',
    width: 110,
    align: 'right' as const,
    render: (r: any) => h('span', { class: 'mono tnum' }, `${Number(r.size_kb || 0).toFixed(1)}`),
  },
  {
    title: '生成时间',
    key: 'created_at',
    width: 182,
    render: (r: any) => h('span', { class: 'mono tnum' }, String(r.created_at || r.mtime || '—')),
  },
  {
    title: '操作',
    key: 'url',
    width: 108,
    align: 'center' as const,
    render: (r: any) =>
      h(
        'a',
        {
          href: r.url,
          class: 'rep-dl-btn',
        },
        '下载 ↓'
      ),
  },
]
const userCols = [
  { title: '用户名', key: 'username', width: 140 },
  { title: '显示名', key: 'display_name', width: 140 },
  { title: '角色', key: 'role', width: 110 },
  {
    title: '操作',
    key: 'ops',
    width: 240,
    render: (r: any) =>
      h(NSpace, { size: 'small' }, () => [
        h(NButton, { size: 'tiny', secondary: true, onClick: () => resetUserPwd(r) }, () => '重置密码'),
        h(NButton, { size: 'tiny', secondary: true, onClick: () => toggleUserRole(r) }, () => '切换角色'),
        r.username !== 'admin'
          ? h(NButton, { size: 'tiny', type: 'error', secondary: true, onClick: () => deleteUser(r) }, () => '删除')
          : null,
      ]),
  },
]

async function load() {
  loading.value = true
  try {
    if (section.value === 'employees') {
      rows.value = await api(`/api/employees?q=${encodeURIComponent(empQ.value)}`)
    } else if (section.value === 'logs') {
      const res = await api(`/api/logs?page=${logPage.value}&page_size=${logPageSize.value}&q=${encodeURIComponent(logQ.value)}`)
      rows.value = res.items || []
      logTotal.value = Number(res.total || rows.value.length)
    } else if (section.value === 'reports') {
      rows.value = await api('/api/reports/history')
    } else {
      await loadSettingsData()
    }
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    loading.value = false
  }
}

async function loadSettingsData() {
  if (!store.isAdmin) {
    const allowed = store.canWrite ? ['password', 'dicts'] : ['password']
    if (!allowed.includes(settingTab.value)) {
      settingTab.value = 'password'
    }
    return
  }
  if (settingTab.value === 'users') {
    adminUsers.value = await api('/api/users').catch(() => [])
  } else if (settingTab.value === 'brand') {
    const b = await api('/api/brand').catch(() => ({}))
    Object.assign(brandForm, { site_name: b.site_name || '', site_subtitle: b.site_subtitle || '', footer_text: b.footer_text || '' })
  } else if (settingTab.value === 'ldap') {
    const l = await api('/api/ldap/config').catch(() => ({}))
    Object.assign(ldapForm, {
      enabled: !!l.enabled, server_url: l.server_url || '', domain: l.domain || '',
      base_dn: l.base_dn || '', bind_dn: l.bind_dn || '', bind_password: '',
      operator_group_dn: l.operator_group_dn || '',
      default_role: ['none', 'auditor', 'operator'].includes(l.default_role) ? l.default_role : 'none',
    })
  } else if (settingTab.value === 'ai') {
    const a = await api('/api/ai/config').catch(() => ({}))
    Object.assign(aiForm, {
      llm_base_url: a.llm_base_url || '', llm_api_key: '', llm_model: a.llm_model || '',
      system_prompt: a.system_prompt || '', require_confirm_for_writes: a.require_confirm_for_writes !== false,
    })
  }
}

function onSettingTab() {
  loadSettingsData()
}

async function createEmp() {
  if (!empForm.name.trim()) return msg.warning('姓名不能为空')
  try {
    await jsonPost('/api/employees', { ...empForm })
    showEmpModal.value = false
    Object.assign(empForm, { employee_no: '', name: '', department: '', email: '', phone: '' })
    msg.success('员工已添加')
    load()
  } catch (e: any) { msg.error(e.message) }
}

function deleteEmp(emp: any) {
  dialog.warning({
    title: '删除员工档案',
    content: `确认删除员工「${emp.name}」${emp.employee_no ? ` (${emp.employee_no})` : ''}？此操作会记录审计日志。`,
    positiveText: '确认删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await apiDelete(`/api/employees/${emp.id}`)
        msg.success(`已删除员工「${emp.name}」`)
        load()
      } catch (e: any) { msg.error(e.message) }
    },
  })
}

async function exportRep(report_type: string) {
  try {
    const r = await jsonPost('/api/reports/export', { report_type })
    msg.success(`报表已生成：${r.filename}`)
    await load()
    if (r.url) {
      const a = document.createElement('a')
      a.href = r.url
      a.download = r.filename || ''
      document.body.appendChild(a)
      a.click()
      a.remove()
    }
  } catch (e: any) { msg.error(e.message) }
}

async function doImportFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  importing.value = true
  try {
    const fd = new FormData()
    fd.append('file', file)
    const url = importTarget.value === 'assets'
      ? '/api/import/assets'
      : importTarget.value === 'gmp'
        ? '/api/gmp/import'
        : `/api/ledgers/${importTarget.value}/import`
    const r = await api(url, { method: 'POST', body: fd })
    const summary = r.message || `导入完成：新增 ${r.created || 0} 条，更新 ${r.updated || 0} 条`
    if (Number(r.error_count || 0) > 0) {
      const errs = Array.isArray(r.errors) ? r.errors : []
      dialog.warning({
        title: `导入部分失败（失败 ${r.error_count} 条）`,
        content: () =>
          h('div', { style: 'display:flex;flex-direction:column;gap:8px;max-height:320px;overflow:auto;' }, [
            h('div', { style: 'font-weight:600;' }, `${summary}，失败 ${r.error_count} 条`),
            h(
              'ul',
              { style: 'margin:0;padding-left:18px;font-size:12px;line-height:1.6;' },
              errs.map((errLine: string) => h('li', errLine))
            ),
          ]),
        positiveText: '我知道了',
      })
    } else {
      msg.success(summary)
    }
  } catch (e: any) {
    msg.error('导入失败：' + e.message)
  } finally {
    importing.value = false
    input.value = ''
  }
}

async function createUser() {
  if (!userForm.username.trim() || !userForm.password) return msg.warning('请填写用户名和初始密码')
  try {
    await jsonPost('/api/users', { ...userForm })
    showUserModal.value = false
    Object.assign(userForm, { username: '', display_name: '', password: '', role: 'operator' })
    msg.success('账号已创建')
    loadSettingsData()
  } catch (e: any) { msg.error(e.message) }
}

function resetUserPwd(u: any) {
  resetPwdTarget.value = u
  resetPwdValue.value = ''
  showResetPwdModal.value = true
}

async function submitResetPwd() {
  const u = resetPwdTarget.value
  if (!u) return
  if (resetPwdValue.value.length < 6) {
    msg.warning('新密码至少需要 6 位')
    return
  }
  resetPwdSaving.value = true
  try {
    await jsonPost(`/api/users/${u.id}/password`, { new_password: resetPwdValue.value })
    showResetPwdModal.value = false
    resetPwdValue.value = ''
    msg.success(`已重置「${u.username}」的密码`)
  } catch (e: any) {
    msg.error(e.message)
  } finally {
    resetPwdSaving.value = false
  }
}

async function toggleUserRole(u: any) {
  const order = ['operator', 'auditor', 'admin']
  const next = order[(order.indexOf(u.role) + 1) % order.length]
  try {
    await jsonPut(`/api/users/${u.id}`, { display_name: u.display_name || u.username, role: next })
    msg.success(`角色已切换为 ${next}`)
    loadSettingsData()
  } catch (e: any) { msg.error(e.message) }
}

function deleteUser(u: any) {
  dialog.warning({
    title: '删除账号',
    content: `确认删除账号「${u.username}」？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await apiDelete(`/api/users/${u.id}`)
        msg.success('账号已删除')
        loadSettingsData()
      } catch (e: any) { msg.error(e.message) }
    },
  })
}

async function changePwd() {
  if (!pwdForm.old_password || pwdForm.new_password.length < 6) return msg.warning('请输入旧密码与至少 6 位新密码')
  try {
    await jsonPost('/api/auth/password', { ...pwdForm })
    Object.assign(pwdForm, { old_password: '', new_password: '' })
    msg.success('密码已修改')
  } catch (e: any) { msg.error(e.message) }
}

async function saveBrand() {
  try {
    await jsonPost('/api/brand', { ...brandForm })
    await store.loadBrand()
    msg.success('品牌设置已保存')
  } catch (e: any) { msg.error(e.message) }
}

async function uploadLogo(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const fd = new FormData()
  fd.append('file', file)
  try {
    await api('/api/brand/logo', { method: 'POST', body: fd })
    await store.loadBrand()
    msg.success('Logo 已上传')
  } catch (e: any) { msg.error(e.message) }
  finally { input.value = '' }
}

async function deleteLogo() {
  try {
    await apiDelete('/api/brand/logo')
    await store.loadBrand()
    msg.success('Logo 已移除')
  } catch (e: any) { msg.error(e.message) }
}

async function saveLdap() {
  try {
    const body: any = { ...ldapForm }
    if (!body.bind_password) delete body.bind_password
    await jsonPost('/api/ldap/config', body)
    msg.success('AD / LDAP 配置已保存')
  } catch (e: any) { msg.error(e.message) }
}

async function testLdap() {
  try {
    const r = await jsonPost('/api/ldap/test', {})
    msg.success(r.message || '域控连接测试成功')
  } catch (e: any) { msg.error(e.message) }
}

async function syncLdap() {
  try {
    const r = await jsonPost('/api/ldap/sync-employees', {})
    msg.success(r.message || '域控员工同步完成')
  } catch (e: any) { msg.error(e.message) }
}

async function saveAiCfg() {
  try {
    const body: any = { ...aiForm }
    if (!body.llm_api_key) delete body.llm_api_key
    await jsonPost('/api/ai/config', body)
    msg.success('AI 助手配置已保存')
  } catch (e: any) { msg.error(e.message) }
}

async function testAiCfg() {
  try {
    const r = await jsonPost('/api/ai/test', {})
    msg.success(r.message || 'AI 接口连通性正常')
  } catch (e: any) { msg.error(e.message) }
}

watch(section, load)
onMounted(load)
</script>

<style scoped>
.sys-wrap {
  width: 100%;
  padding: 18px 22px;
}
.sys-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}
.sys-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
}
.sys-desc {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--muted);
}
.import-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 12px 14px;
  margin-bottom: 16px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--bg-subtle);
}
.import-lbl {
  font-size: 12.5px;
  color: var(--text-2);
}
.sub-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 4px 0 14px;
}
.sys-pager {
  display: flex;
  justify-content: flex-end;
  padding-top: 12px;
}
.sub-hint {
  font-size: 12px;
  color: var(--muted);
}
.form-narrow {
  max-width: 460px;
  padding-top: 8px;
}
.form-wide {
  max-width: 680px;
  padding-top: 8px;
}
:deep(.rep-dl-btn) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 24px;
  padding: 0 10px;
  border: 1px solid var(--border-strong);
  background: var(--bg-subtle);
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
  transition: background-color var(--dur-fast) var(--ease-out), border-color var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}
.sys-search-inp,
.sys-select-inp {
  width: 220px;
}
:deep(.rep-dl-btn:hover) {
  background: var(--ef-yellow);
  border-color: var(--ef-yellow);
  color: #141414;
}
@media (max-width: 768px) {
  .sys-wrap {
    padding: 14px 12px;
  }
  .sys-search-inp,
  .sys-select-inp {
    width: 100%;
    min-width: 160px;
  }
  .sub-head {
    flex-wrap: wrap;
  }
}
</style>
