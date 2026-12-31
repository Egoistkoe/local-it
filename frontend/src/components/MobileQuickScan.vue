<template>
  <AssetAnchorDrawer
    :show="showAnchor"
    :asset="matchedAsset"
    @update:show="showAnchor = $event"
  />
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useDialog, useMessage } from 'naive-ui'
import { api } from '@/api/client'
import AssetAnchorDrawer from '@/components/AssetAnchorDrawer.vue'
import { requestScan } from '@/composables/useScanner'
import { useAppStore } from '@/stores/app'

const router = useRouter()
const msg = useMessage()
const dialog = useDialog()
const store = useAppStore()

const showAnchor = ref(false)
const matchedAsset = ref<Record<string, any> | null>(null)

async function runQuickScan() {
  const code = await requestScan({
    title: '现场扫码查资产',
    placeholder: '扫入或输入固资号 / SN 序列号...',
    hint: '若已登记将立即展示主资产详情；若为新设备可一键跳转入库。',
  })
  if (!code) return
  try {
    const res = await api(`/api/assets/lookup?q=${encodeURIComponent(code)}`)
    if (res?.found && res.asset) {
      matchedAsset.value = res.asset
      showAnchor.value = true
      return
    }
    if (store.canWrite) {
      dialog.info({
        title: '未在主资产库找到该编号',
        content: `编号「${code}」尚未登记，是否立即带入该编号并前往「资产台账」新增入库？`,
        positiveText: '立即入库',
        negativeText: '搜索列表',
        onPositiveClick: () => {
          router.push({ path: '/assets', query: { new_tag: code } })
        },
        onNegativeClick: () => {
          router.push({ path: '/assets', query: { q: code } })
        },
      })
    } else {
      msg.warning(`未找到编号「${code}」，已为你跳转搜索`)
      router.push({ path: '/assets', query: { q: code } })
    }
  } catch (e: any) {
    msg.error(e?.message || '扫码查询失败')
  }
}

onMounted(() => window.addEventListener('local-it:quick-scan', runQuickScan))
onBeforeUnmount(() => window.removeEventListener('local-it:quick-scan', runQuickScan))
</script>
