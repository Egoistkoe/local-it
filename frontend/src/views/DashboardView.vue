<template>
  <div class="dash-wrap">
    <EndfieldSectionTitle
      title="现场 IT 资产与合规总览"
      slug="OVERVIEW"
      code="01 // TERMINAL"
      subtitle="实时同步全部资产、运维流转与 GMP 安全基线"
    >
      <template #right>
        <div class="ef-clock-pill mono tnum">
          <span class="status-dot" aria-hidden="true" />
          <span>ONLINE</span>
          <span class="sep">|</span>
          <span>{{ clock }}</span>
        </div>
      </template>
    </EndfieldSectionTitle>

    <!-- Signature Endfield #FFFA00 Slim Industrial Telemetry Band -->
    <div class="ef-yellow-band mono">
      <span>ENDFIELD // ASSET TELEMETRY</span>
      <span class="tnum">01 — 06 // LIVE METRICS</span>
    </div>

    <!-- 3x2 Sharp Chamfered Industrial KPI Grid -->
    <section class="kpi-grid" aria-label="核心指标">
      <button
        v-for="(k, idx) in kpiCards"
        :key="k.label"
        type="button"
        class="kpi-card surface-card ef-chamfer"
        :style="{ '--i': idx }"
        @click="router.push(k.to)"
      >
        <div class="kpi-top">
          <span class="kpi-idx mono">0{{ idx + 1 }} // {{ k.badge }}</span>
          <span class="kpi-plus mono" aria-hidden="true">+</span>
        </div>
        <div class="kpi-val mono tnum">{{ k.value }}</div>
        <div class="kpi-lbl">{{ k.label }}</div>
        <div class="kpi-sub tnum">{{ k.sub }}</div>
      </button>
    </section>

    <!-- 2-Column Operational Split -->
    <section class="dash-grid-2">
      <div class="surface-card panel-box">
        <div class="panel-head">
          <div>
            <div class="panel-code mono">LOG // RECENT DIFFS</div>
            <h3 class="panel-title">最近变更动态</h3>
          </div>
          <n-button size="small" quaternary @click="router.push('/system/logs')">查看全部审计 →</n-button>
        </div>
        <n-data-table
          :columns="logCols"
          :data="recentLogs"
          :bordered="false"
          size="small"
          :max-height="360"
        />
      </div>

      <div class="surface-card panel-box">
        <div class="panel-head">
          <div>
            <div class="panel-code mono">AUDIT // GMP BASELINE</div>
            <h3 class="panel-title">GMP 安全合规核查</h3>
          </div>
          <n-button size="small" quaternary @click="router.push('/gmp')">进入台账 →</n-button>
        </div>

        <div class="compliance-list">
          <div
            v-for="item in gmpMetrics"
            :key="item.label"
            class="comp-row"
            :class="{ 'ef-stripes risk-row': item.tone === 'danger' && item.count > 0 }"
          >
            <div class="comp-meta">
              <span class="comp-label">{{ item.label }}</span>
              <span class="comp-val mono tnum" :class="item.tone">
                {{ item.count }}
                <span v-if="item.pct !== null" class="comp-pct">({{ item.pct }}%)</span>
              </span>
            </div>
            <div class="comp-track" aria-hidden="true">
              <div class="comp-fill" :class="item.tone" :style="{ width: `${item.bar}%` }" />
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NDataTable } from 'naive-ui'
import EndfieldSectionTitle from '@/components/EndfieldSectionTitle.vue'
import { api } from '@/api/client'

const router = useRouter()
const stats = ref<any>(null)
const recentLogs = ref<any[]>([])
const clock = ref('--:--:--')
let timer = 0

function updateClock() {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  clock.value = `${d.getFullYear()}.${p(d.getMonth() + 1)}.${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

const logCols = [
  {
    title: '时间',
    key: 'created_at',
    width: 148,
    render: (r: any) => String(r.created_at || '').replace('T', ' ').slice(0, 16),
  },
  { title: '操作人', key: 'operator', width: 88 },
  { title: '动作', key: 'action', width: 138, ellipsis: { tooltip: true } },
  { title: '资产号', key: 'asset_tag', width: 126 },
  {
    title: '摘要',
    key: 'note',
    ellipsis: { tooltip: true },
    render: (r: any) => String(r.note || '').trim() || '—',
  },
]

const kpiCards = computed(() => {
  const s = stats.value || {}
  const statusMap = new Map<string, number>()
  for (const row of (s.by_status || [])) {
    statusMap.set(String(row.name || ''), Number(row.cnt || 0))
  }
  const total = Number(s.total_assets || 0)
  const inStock = statusMap.get('在库') || 0
  const checkedOut = statusMap.get('已领用') || 0
  const loaned = statusMap.get('借用中') || 0
  const repairing = statusMap.get('维修中') || 0
  const activeUse = checkedOut + loaned
  const rate = total ? Math.round((activeUse / total) * 100) : 0
  return [
    { label: '资产总数', value: total.toLocaleString(), sub: `本月新增 ${s.month_new_assets || 0} 台`, badge: 'ALL', to: '/assets' },
    { label: '已领用 / 借用', value: `${checkedOut} / ${loaned}`, sub: `在用占比 ${rate}%`, badge: `${rate}%`, to: '/assets?status=已领用' },
    { label: '在库可用', value: inStock.toLocaleString(), sub: '可随时领用或借出', badge: 'READY', to: '/assets?status=在库' },
    { label: '维修中', value: `${repairing}`, sub: '点击查看维修记录', badge: 'OPS', to: '/assets?tab=maintenance' },
    { label: 'GMP 台账', value: Number(s.gmp?.total || 0).toLocaleString(), sub: `供应商电脑 ${s.gmp?.vendor_count || 0} 台`, badge: 'GMP', to: '/gmp' },
    { label: '资产总原值', value: `¥${Number(s.total_cost || 0).toLocaleString()}`, sub: `在职员工 ${s.employee_active || s.employee_total || 0} 人`, badge: 'VALUE', to: '/system/reports' },
  ]
})

const gmpMetrics = computed(() => {
  const g = stats.value?.gmp || {}
  const total = Number(g.total || 0)
  const pct = (n: number) => (total > 0 ? Math.round((n / total) * 100) : 0)
  return [
    { label: 'GMP 受控设备总数', count: total, pct: null as number | null, bar: total > 0 ? 100 : 0, tone: 'neutral' },
    { label: '已开启防删除保护', count: Number(g.anti_delete_count || 0), pct: pct(Number(g.anti_delete_count || 0)), bar: pct(Number(g.anti_delete_count || 0)), tone: 'success' },
    { label: '供应商电脑', count: Number(g.vendor_count || 0), pct: pct(Number(g.vendor_count || 0)), bar: pct(Number(g.vendor_count || 0)), tone: 'neutral' },
    { label: 'USB 权限开放（需关注）', count: Number(g.usb_enabled_count || 0), pct: pct(Number(g.usb_enabled_count || 0)), bar: pct(Number(g.usb_enabled_count || 0)), tone: 'warn' },
    { label: '具备本地管理员（高风险）', count: Number(g.has_local_admin_count || 0), pct: pct(Number(g.has_local_admin_count || 0)), bar: pct(Number(g.has_local_admin_count || 0)), tone: 'danger' },
  ]
})

onMounted(async () => {
  updateClock()
  timer = window.setInterval(updateClock, 1000)
  const [st, lg] = await Promise.all([
    api('/api/stats').catch(() => null),
    api('/api/logs?page=1&page_size=12').catch(() => ({ items: [] })),
  ])
  stats.value = st
  recentLogs.value = lg?.items || lg || []
})

onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.dash-wrap { width: 100%; }

.ef-clock-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px;
  border: 1px solid var(--border);
  background: var(--panel);
  font-size: 11px;
  letter-spacing: 0.08em;
  color: var(--text-2);
}
.ef-clock-pill .sep { opacity: 0.35; }

/* Signature #FFFA00 Slim Industrial Telemetry Band */
.ef-yellow-band {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 5px 14px;
  margin-bottom: 14px;
  background: var(--ef-yellow);
  color: #141414;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 18px;
}
@media (max-width: 960px) { .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 600px) { .kpi-grid { grid-template-columns: 1fr; } }

.kpi-card {
  text-align: left;
  padding: 16px 18px;
  cursor: pointer;
  border-top: 2px solid transparent;
  animation: efEnter 240ms var(--ease-out) backwards;
  animation-delay: calc(var(--i, 0) * 42ms);
  transition: transform var(--dur-fast) var(--ease-out), border-color var(--dur-fast) var(--ease-out);
}
.kpi-card::after {
  content: "";
  position: absolute;
  left: 0;
  top: -2px;
  width: 100%;
  height: 2px;
  background: var(--ef-yellow);
  transform: scaleX(0);
  transform-origin: left;
  transition: transform 180ms var(--ease-out);
}
.kpi-card:hover {
  transform: translateY(-2px);
  border-color: var(--border-strong);
}
.kpi-card:hover::after {
  transform: scaleX(1);
}

.kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.kpi-idx {
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--muted);
}
.kpi-plus {
  font-size: 13px;
  color: var(--muted);
}
.kpi-card:hover .kpi-plus {
  color: var(--ink);
}

.kpi-val {
  font-size: 30px;
  font-weight: 800;
  letter-spacing: -0.03em;
  color: var(--ink);
  line-height: 1.1;
}
.kpi-lbl {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
  margin-top: 6px;
}
.kpi-sub {
  font-size: 11.5px;
  color: var(--muted);
  margin-top: 3px;
}

.dash-grid-2 {
  display: grid;
  grid-template-columns: 1.45fr 1fr;
  gap: 16px;
}
@media (max-width: 1024px) { .dash-grid-2 { grid-template-columns: 1fr; } }

.panel-box { padding: 16px 18px; }
.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--border);
}
.panel-code {
  font-size: 10px;
  letter-spacing: 0.14em;
  color: var(--muted);
  margin-bottom: 2px;
}
.panel-title { margin: 0; font-size: 15px; font-weight: 700; }

.compliance-list { display: flex; flex-direction: column; gap: 14px; }
.comp-row { display: flex; flex-direction: column; gap: 6px; }
.comp-row.risk-row {
  padding: 8px 10px;
  border-left: 3px solid var(--danger);
}
.comp-meta { display: flex; justify-content: space-between; align-items: baseline; font-size: 13px; }
.comp-val { font-weight: 700; color: var(--ink); }
.comp-val.success { color: var(--success); }
.comp-val.warn { color: var(--warn); }
.comp-val.danger { color: var(--danger); }
.comp-pct { font-weight: 500; font-size: 11.5px; color: var(--text-2); margin-left: 3px; }
.comp-track { height: 5px; background: var(--bg-subtle); overflow: hidden; }
.comp-fill { height: 100%; background: var(--ink); }
.comp-fill.success { background: var(--success); }
.comp-fill.warn { background: var(--ef-yellow); }
.comp-fill.danger { background: var(--danger); }
</style>
