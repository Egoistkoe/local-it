<template>
  <div class="surface-card ops-wrap">
    <n-tabs type="line" v-model:value="tab" @update:value="load">
      <n-tab-pane name="maintenance" tab="维修记录">
        <n-data-table :columns="mtCols" :data="mtRows" size="small" :bordered="false" :loading="loading" />
      </n-tab-pane>
      <n-tab-pane name="loans" tab="借用管理">
        <n-data-table :columns="loanCols" :data="loanRows" size="small" :bordered="false" :loading="loading" />
      </n-tab-pane>
      <n-tab-pane name="recycle" tab="待回收池">
        <n-data-table :columns="recCols" :data="recRows" size="small" :bordered="false" :loading="loading" />
      </n-tab-pane>
    </n-tabs>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { NDataTable, NTabPane, NTabs } from 'naive-ui'
import { api } from '@/api/client'

const tab = ref('maintenance')
const loading = ref(false)
const mtRows = ref<any[]>([])
const loanRows = ref<any[]>([])
const recRows = ref<any[]>([])

const mtCols = [
  { title: '资产编号', key: 'asset_tag', width: 140 },
  { title: '故障描述', key: 'issue_desc' },
  { title: '服务商', key: 'vendor', width: 120 },
  { title: '费用', key: 'cost', width: 90 },
  { title: '状态', key: 'status', width: 95 },
  { title: '登记人', key: 'reported_by', width: 100 },
]
const loanCols = [
  { title: '资产编号', key: 'asset_tag', width: 140 },
  { title: '借用人', key: 'borrower', width: 110 },
  { title: '部门', key: 'department', width: 130 },
  { title: '预计归还', key: 'expected_return_date', width: 120 },
  { title: '状态', key: 'status', width: 95 },
  { title: '备注', key: 'note' },
]
const recCols = [
  { title: '固资号', key: 'asset_tag', width: 140 },
  { title: '名称', key: 'name', width: 150 },
  { title: '原领用人', key: 'employee_name', width: 110 },
  { title: '部门', key: 'department', width: 130 },
  { title: '位置', key: 'location', width: 130 },
  { title: '状态', key: 'status', width: 95 },
]

async function load() {
  loading.value = true
  try {
    if (tab.value === 'maintenance') mtRows.value = (await api('/api/maintenance')).items || []
    else if (tab.value === 'loans') loanRows.value = (await api('/api/loans')).items || []
    else recRows.value = (await api('/api/recycle')).items || []
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.ops-wrap {
  padding: 12px 18px 18px;
}
</style>
