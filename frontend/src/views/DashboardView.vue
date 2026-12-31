<template>
  <div class="dash-wrap">
    <EndfieldSectionTitle
      :title="hasGmp ? '现场 IT 资产与合规总览' : '现场 IT 资产与业务台账总览'"
      slug="OVERVIEW"
      code="01 // TERMINAL"
      :subtitle="hasGmp ? '实时同步全部资产、运维流转与 GMP 安全基线' : '实时同步全部资产、运维流转与模块化业务台账'"
    >
      <template #right>
        <div class="ef-clock-pill mono tnum">
          <span class="status-dot pulse-dot" aria-hidden="true" />
          <span>ONLINE</span>
          <span class="sep">|</span>
          <span>{{ clock }}</span>
        </div>
      </template>
    </EndfieldSectionTitle>

    <!-- Endfield Dark Architectural Asset Telemetry Stage (Inspired by #lore + #gameplay) -->
    <section
      ref="deckRef"
      class="ef-telemetry-deck ef-chamfer"
      :class="{ 'motion-paused': motionPaused || !deckVisible }"
      aria-label="实时资产态势舱"
      @mouseenter="deckHovered = true"
      @mouseleave="deckHovered = false; activeSliceIdx = -1"
    >
      <div class="deck-yellow-spine" aria-hidden="true" />
      <div class="deck-grid-bg" aria-hidden="true" />
      <div class="deck-watermark mono" aria-hidden="true">// ENDFIELD TELEMETRY</div>

      <!-- Deck Header Bar -->
      <header class="deck-header">
        <div class="deck-title-group">
          <div class="deck-eyebrow mono">
            <span class="eyebrow-sq" aria-hidden="true" />
            <span>0{{ activeDeckIdx + 1 }} // {{ currentDeck.en }}</span>
            <span class="ef-prism-bar" aria-hidden="true" />
            <span class="ef-dot-matrix" aria-hidden="true">
              <i v-for="n in 12" :key="n" />
            </span>
          </div>
          <h3 class="deck-heading">
            <span class="bracket mono">[</span>
            <span>{{ currentDeck.label }}</span>
            <span class="bracket mono">]</span>
            <span class="deck-heading-sub">{{ currentDeck.desc }}</span>
          </h3>
        </div>

        <div class="deck-controls">
          <div class="deck-pill-nav ef-stripes-dark">
            <button
              type="button"
              class="deck-circle-btn"
              aria-label="上一态势维度"
              @click="stepDeck(-1)"
            >
              ‹
            </button>
            <span class="deck-counter mono tnum">
              <strong>{{ activeDeckIdx + 1 }}</strong> / {{ deckModes.length }}
            </span>
            <button
              type="button"
              class="deck-circle-btn"
              aria-label="下一态势维度"
              @click="stepDeck(1)"
            >
              ›
            </button>
          </div>

          <button
            type="button"
            class="deck-pause-btn mono"
            :title="motionPaused ? '恢复动效与轮播' : '暂停动效与轮播'"
            @click="motionPaused = !motionPaused"
          >
            <span class="pause-dot" :class="{ paused: motionPaused }" aria-hidden="true" />
            <span>{{ motionPaused ? 'PLAY' : 'PAUSE' }}</span>
          </button>
        </div>
      </header>

      <!-- Endfield Dynamic Segment Progress & Mode Selector Bar -->
      <div
        class="deck-segments"
        role="tablist"
        aria-label="态势维度切换"
        :style="{ gridTemplateColumns: `repeat(${deckModes.length}, minmax(0, 1fr))` }"
      >
        <button
          v-for="(m, i) in deckModes"
          :key="m.key"
          type="button"
          role="tab"
          class="seg-btn"
          :class="{ active: activeDeckIdx === i }"
          :aria-selected="activeDeckIdx === i"
          @click="selectDeck(i)"
        >
          <span class="seg-bar" aria-hidden="true">
            <span class="seg-bar-fill" />
          </span>
          <span class="seg-label mono">0{{ i + 1 }} {{ m.short }}</span>
        </button>
      </div>

      <!-- 2-Column Telemetry Visualizer: Orbital Radar Ring + Directional Wipe Breakdown -->
      <div class="deck-body">
        <!-- Left: Interactive SVG Orbital Radar & Distribution Donut -->
        <div class="radar-stage">
          <div class="radar-frame">
            <svg class="radar-svg" viewBox="0 0 240 240" aria-hidden="true">
              <!-- Subtle outer engineering crosshair & orbit rings -->
              <circle cx="120" cy="120" r="110" stroke="rgba(255,255,255,0.08)" stroke-width="1" fill="none" />
              <circle cx="120" cy="120" r="98" stroke="rgba(255,255,255,0.14)" stroke-width="1" stroke-dasharray="2 6" fill="none" class="radar-orbit-cw" />
              <circle cx="120" cy="120" r="64" stroke="rgba(255,255,255,0.09)" stroke-width="1" stroke-dasharray="14 8" fill="none" class="radar-orbit-ccw" />
              <!-- Cardinal tick marks -->
              <path d="M120 4v9M120 227v9M4 120h9M227 120h9" stroke="rgba(255,250,0,0.45)" stroke-width="1.5" />
              <!-- Base donut track -->
              <circle cx="120" cy="120" r="80" stroke="rgba(255,255,255,0.08)" stroke-width="14" fill="none" />

              <!-- Dynamic Distribution Segments -->
              <g transform="rotate(-90 120 120)">
                <circle
                  v-for="(seg, sIdx) in radarSegments"
                  :key="`${currentDeck.key}-${seg.name}`"
                  cx="120"
                  cy="120"
                  r="80"
                  fill="none"
                  :stroke="seg.color"
                  :stroke-width="activeSliceIdx === sIdx ? 18 : 13"
                  :stroke-dasharray="`${seg.arcLen} ${RADAR_CIRC}`"
                  :stroke-dashoffset="-seg.offset"
                  :opacity="activeSliceIdx === -1 || activeSliceIdx === sIdx ? 0.96 : 0.34"
                  class="radar-arc"
                  @mouseenter="activeSliceIdx = sIdx"
                  @mouseleave="activeSliceIdx = -1"
                  @click="jumpFromSlice(seg)"
                />
              </g>
            </svg>

            <!-- Center Telemetry Readout -->
            <div class="radar-center">
              <div class="radar-kicker mono">{{ radarReadout.kicker }}</div>
              <div class="radar-value mono tnum">{{ radarReadout.value }}</div>
              <div class="radar-label truncate">{{ radarReadout.label }}</div>
              <div class="radar-pct mono tnum">{{ radarReadout.sub }}</div>
            </div>
          </div>

          <!-- Compact Legend Footer under Radar -->
          <div class="radar-meta-strip mono tnum">
            <span>TOTAL {{ totalAssets }}</span>
            <span class="meta-div">/</span>
            <span>ACTIVE {{ activeRate }}%</span>
            <span class="meta-div">/</span>
            <span v-if="hasGmp">GMP {{ gmpTotal }}</span>
            <span v-else>LEDGERS {{ ledgerSummary.length }}</span>
          </div>
        </div>

        <!-- Right: Endfield Directional Clip-Path Wipe Ranked Breakdown -->
        <div class="deck-breakdown">
          <Transition name="ef-deck-wipe" mode="out-in">
            <div :key="currentDeck.key" class="breakdown-list">
              <div v-if="!currentRows.length" class="breakdown-empty mono">
                NO TELEMETRY DATA // 暂无资产统计数据
              </div>

              <button
                v-for="(row, rIdx) in currentRows"
                :key="row.name"
                type="button"
                class="bd-row"
                :class="{ active: activeSliceIdx === rIdx, clickable: canJumpRow }"
                @mouseenter="activeSliceIdx = rIdx"
                @mouseleave="activeSliceIdx = -1"
                @focus="activeSliceIdx = rIdx"
                @blur="activeSliceIdx = -1"
                @click="jumpFromSlice(row)"
              >
                <div class="bd-head">
                  <div class="bd-left">
                    <span class="bd-idx mono tnum">0{{ rIdx + 1 }}</span>
                    <span class="bd-swatch" :style="{ backgroundColor: row.color }" aria-hidden="true" />
                    <span class="bd-name truncate">{{ row.name }}</span>
                  </div>
                  <div class="bd-right mono tnum">
                    <span v-if="row.costText" class="bd-cost">{{ row.costText }}</span>
                    <span class="bd-cnt">{{ row.cnt }}</span>
                    <span class="bd-pct">{{ row.pct }}%</span>
                  </div>
                </div>
                <div class="bd-track" aria-hidden="true">
                  <div
                    class="bd-fill"
                    :style="{
                      backgroundColor: row.color,
                      transform: `scaleX(${Math.max(0.02, row.ratio)})`,
                    }"
                  />
                </div>
              </button>
            </div>
          </Transition>

          <div class="deck-foot-hint mono">
            <span>{{ canJumpRow ? 'CLICK ROW TO FILTER ASSETS →' : 'HOVER TO LOCK RADAR TELEMETRY' }}</span>
            <button type="button" class="deck-link-btn mono" @click="router.push('/assets')">
              OPEN ASSETS ↗
            </button>
          </div>
        </div>
      </div>
    </section>

    <!-- Disciplined Endfield Architectural Divider Strip (Dark Charcoal + Surgical Yellow Accent) -->
    <div class="ef-arch-band mono">
      <div class="arch-left">
        <span class="arch-sq" aria-hidden="true" />
        <span>ENDFIELD // CORE METRICS</span>
        <span class="ef-prism-bar" aria-hidden="true" />
      </div>
      <span class="tnum arch-right">01 — 06 // LIVE SYNC</span>
    </div>

    <!-- 3x2 Sharp Chamfered Industrial KPI Grid with Animated Counters -->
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

    <!-- 2-Column Operational Split: Live Audit Timeline + GMP Security Baseline -->
    <section class="dash-grid-2">
      <!-- Left: Endfield Live Change Stream -->
      <div class="surface-card panel-box feed-panel">
        <div class="panel-head">
          <div>
            <div class="panel-code mono">LOG // LIVE ACTIVITY STREAM</div>
            <h3 class="panel-title">最近变更动态</h3>
          </div>
          <div class="panel-head-right">
            <button
              type="button"
              class="mini-action-btn mono"
              :disabled="refreshing"
              @click="refreshDashboard"
            >
              {{ refreshing ? 'SYNCING...' : '刷新' }}
            </button>
            <n-button size="small" quaternary @click="router.push('/system/logs')">全部审计 →</n-button>
          </div>
        </div>

        <!-- Quick Action Type Filter Tabs -->
        <div class="feed-filters" role="tablist" aria-label="变更类型筛选">
          <button
            v-for="f in logFilters"
            :key="f.key"
            type="button"
            role="tab"
            class="filter-chip"
            :class="{ active: logFilter === f.key }"
            :aria-selected="logFilter === f.key"
            @click="logFilter = f.key"
          >
            <span>{{ f.label }}</span>
            <span class="filter-cnt mono tnum">{{ f.count }}</span>
          </button>
        </div>

        <div class="feed-stream">
          <div v-if="!filteredLogs.length" class="feed-empty mono">
            NO MATCHING DIFFS // 暂无对应变更记录
          </div>

          <TransitionGroup name="ef-log-list" tag="div" class="feed-list">
            <div
              v-for="(lg, lIdx) in filteredLogs"
              :key="lg.id || `${lg.created_at}-${lIdx}`"
              class="feed-item"
              :style="{ '--li': lIdx }"
            >
              <div class="feed-rail" aria-hidden="true">
                <span class="feed-node" :class="actionTone(lg.action)" />
              </div>
              <div class="feed-main">
                <div class="feed-top-row">
                  <span class="feed-action mono" :class="actionTone(lg.action)">{{ lg.action || '变更' }}</span>
                  <button
                    v-if="lg.asset_tag"
                    type="button"
                    class="feed-tag mono"
                    title="跳转到资产台账定位此资产"
                    @click="router.push({ path: '/assets', query: { q: lg.asset_tag } })"
                  >
                    {{ lg.asset_tag }}
                  </button>
                  <span v-if="lg.changes_count > 0" class="feed-diff-badge mono tnum">
                    {{ lg.changes_count }} 项变更
                  </span>
                  <span class="feed-time mono tnum">{{ formatTime(lg.created_at) }}</span>
                </div>
                <div class="feed-meta-row">
                  <span class="feed-op">操作人：<strong>{{ lg.operator || 'system' }}</strong></span>
                  <span v-if="lg.target_employee" class="feed-target">· 涉及：{{ lg.target_employee }}</span>
                  <span v-if="lg.note" class="feed-note truncate">· {{ lg.note }}</span>
                </div>
              </div>
            </div>
          </TransitionGroup>
        </div>
      </div>

      <!-- Right: GMP Compliance Baseline (when GMP module enabled) OR Business Ledgers Overview -->
      <div v-if="hasGmp" class="surface-card panel-box">
        <div class="panel-head">
          <div>
            <div class="panel-code mono">AUDIT // GMP BASELINE</div>
            <h3 class="panel-title">GMP 安全合规核查</h3>
          </div>
          <n-button size="small" quaternary @click="router.push('/gmp')">进入台账 →</n-button>
        </div>

        <div class="gmp-score-banner">
          <div>
            <div class="gmp-score-kicker mono">ANTI-DELETE COVERAGE</div>
            <div class="gmp-score-desc">受控终端防删除保护覆盖率</div>
          </div>
          <div class="gmp-score-num mono tnum">{{ gmpProtectionPct }}%</div>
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
              <div
                class="comp-fill"
                :class="item.tone"
                :style="{ transform: `scaleX(${barsMounted ? item.bar / 100 : 0})` }"
              />
            </div>
          </div>
        </div>
      </div>

      <div v-else class="surface-card panel-box">
        <div class="panel-head">
          <div>
            <div class="panel-code mono">MOD // BUSINESS LEDGERS</div>
            <h3 class="panel-title">自定义业务台账</h3>
          </div>
          <n-button size="small" quaternary @click="router.push('/modules')">模块化配置 →</n-button>
        </div>

        <div v-if="!ledgerSummary.length" class="ledger-empty-box">
          <div class="ledger-empty-hint">暂未创建自定义业务台账</div>
          <div class="ledger-empty-sub">新建业务台账将自动绑定「固资号 + SN」双核心锚点，随时联动主资产。</div>
          <n-button size="small" type="primary" @click="router.push('/modules')">+ 新增业务台账</n-button>
        </div>

        <div v-else class="ledger-sum-list">
          <button
            v-for="m in ledgerSummary"
            :key="m.module_key"
            type="button"
            class="ledger-sum-row"
            @click="router.push(m.route)"
          >
            <span class="ledger-sum-dot" :style="{ background: m.color || 'var(--ef-yellow)' }" aria-hidden="true" />
            <span class="ledger-sum-name truncate">{{ m.name }}</span>
            <span class="ledger-sum-cnt mono tnum">{{ m.count }} 条</span>
            <span class="ledger-sum-go mono">→</span>
          </button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NButton } from 'naive-ui'
import EndfieldSectionTitle from '@/components/EndfieldSectionTitle.vue'
import { api } from '@/api/client'

interface BreakdownRow {
  name: string
  cnt: number
  pct: number
  ratio: number
  color: string
  costText?: string
}

const RADAR_RADIUS = 80
const RADAR_CIRC = 2 * Math.PI * RADAR_RADIUS

const PALETTE = ['#fffa00', '#48d2a0', '#00e5ff', '#f5a623', '#f96f68', '#9ba3b4']
const STATUS_COLOR_MAP: Record<string, string> = {
  '已领用': '#fffa00',
  '在库': '#48d2a0',
  '借用中': '#00e5ff',
  '维修中': '#f5a623',
  '待回收': '#f5a623',
  '已报废': '#f96f68',
}

const ALL_DECK_MODES = [
  { key: 'status', en: 'STATUS MATRIX', label: '资产状态态势', short: '状态', desc: '实时领用、在库与维保流转分布' },
  { key: 'category', en: 'CATEGORY SPEC', label: '设备分类占比', short: '分类', desc: '按硬件品类与采购原值汇总' },
  { key: 'department', en: 'DEPT ALLOCATION', label: '部门持有分布', short: '部门', desc: 'Top 部门终端资产配置规模' },
  { key: 'location', en: 'SITE TOPOLOGY', label: '园区位置分布', short: '位置', desc: '现场办公区与库房设备分布' },
] as const

const router = useRouter()
const deckRef = ref<HTMLElement | null>(null)
const stats = ref<any>(null)
const hasGmp = computed(() => Boolean(stats.value?.gmp_enabled))
const hasDepartment = computed(() => stats.value?.has_department !== false)
const ledgerSummary = computed<Array<{ module_key: string; name: string; color: string; count: number; route: string }>>(
  () => Array.isArray(stats.value?.ledger_summary) ? stats.value.ledger_summary : []
)
const ledgerTotalRecords = computed(() => ledgerSummary.value.reduce((acc, m) => acc + Number(m.count || 0), 0))
const deckModes = computed(() =>
  hasDepartment.value ? [...ALL_DECK_MODES] : ALL_DECK_MODES.filter((m) => m.key !== 'department')
)
const recentLogs = ref<any[]>([])
const clock = ref('--:--:--')
const refreshing = ref(false)
const barsMounted = ref(false)

const activeDeckIdx = ref(0)
const activeSliceIdx = ref(-1)
const motionPaused = ref(false)
const deckHovered = ref(false)
const deckVisible = ref(true)
const logFilter = ref<'all' | 'flow' | 'ops' | 'edit'>('all')

const animNums = reactive({
  total: 0,
  checkedOut: 0,
  loaned: 0,
  inStock: 0,
  repairing: 0,
  gmpTotal: 0,
  totalCost: 0,
})

let clockTimer = 0
let cycleTimer = 0
let countRaf = 0
let observer: IntersectionObserver | null = null

function updateClock() {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  clock.value = `${d.getFullYear()}.${p(d.getMonth() + 1)}.${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function animateKpiNumbers(target: typeof animNums) {
  cancelAnimationFrame(countRaf)
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  if (reduce) {
    Object.assign(animNums, target)
    return
  }
  const from = { ...animNums }
  const start = performance.now()
  const dur = 520
  const tick = (now: number) => {
    const t = Math.min(1, (now - start) / dur)
    const ease = 1 - Math.pow(1 - t, 3)
    animNums.total = Math.round(from.total + (target.total - from.total) * ease)
    animNums.checkedOut = Math.round(from.checkedOut + (target.checkedOut - from.checkedOut) * ease)
    animNums.loaned = Math.round(from.loaned + (target.loaned - from.loaned) * ease)
    animNums.inStock = Math.round(from.inStock + (target.inStock - from.inStock) * ease)
    animNums.repairing = Math.round(from.repairing + (target.repairing - from.repairing) * ease)
    animNums.gmpTotal = Math.round(from.gmpTotal + (target.gmpTotal - from.gmpTotal) * ease)
    animNums.totalCost = Math.round(from.totalCost + (target.totalCost - from.totalCost) * ease)
    if (t < 1) {
      countRaf = requestAnimationFrame(tick)
    } else {
      countRaf = 0
      Object.assign(animNums, target)
    }
  }
  countRaf = requestAnimationFrame(tick)
}

const currentDeck = computed(() => deckModes.value[activeDeckIdx.value] || deckModes.value[0])
const canJumpRow = computed(() => true)

const totalAssets = computed(() => Number(stats.value?.total_assets || 0))
const gmpTotal = computed(() => Number(stats.value?.gmp?.total || 0))

const statusCountMap = computed(() => {
  const m = new Map<string, number>()
  for (const r of (stats.value?.by_status || [])) {
    m.set(String(r.name || ''), Number(r.cnt || 0))
  }
  return m
})

const activeRate = computed(() => {
  const total = totalAssets.value
  if (!total) return 0
  const used = (statusCountMap.value.get('已领用') || 0) + (statusCountMap.value.get('借用中') || 0)
  return Math.round((used / total) * 100)
})

const currentRows = computed<BreakdownRow[]>(() => {
  const s = stats.value || {}
  const key = currentDeck.value.key
  const raw: any[] =
    key === 'status' ? (s.by_status || []) :
    key === 'category' ? (s.by_category || []) :
    key === 'department' ? (s.by_department || []) :
    (s.by_location || [])

  const sliced = raw.slice(0, 6)
  const sum = sliced.reduce((acc, r) => acc + Number(r.cnt || 0), 0) || totalAssets.value || 1
  const maxVal = Math.max(1, ...sliced.map((r) => Number(r.cnt || 0)))

  return sliced.map((r, idx) => {
    const cnt = Number(r.cnt || 0)
    const name = String(r.name || '未设定')
    const color = key === 'status' && STATUS_COLOR_MAP[name]
      ? STATUS_COLOR_MAP[name]
      : PALETTE[idx % PALETTE.length]
    const costVal = Number(r.cost || 0)
    return {
      name,
      cnt,
      pct: Math.round((cnt / sum) * 100),
      ratio: cnt / maxVal,
      color,
      costText: key === 'category' && costVal > 0 ? `¥${Math.round(costVal).toLocaleString()}` : undefined,
    }
  })
})

const radarSegments = computed(() => {
  const rows = currentRows.value
  const total = rows.reduce((acc, r) => acc + r.cnt, 0)
  if (!total) return []
  const gap = rows.length > 1 ? 3.5 : 0
  let accOffset = 0
  return rows.map((r) => {
    const rawLen = (r.cnt / total) * RADAR_CIRC
    const arcLen = Math.max(2, rawLen - gap)
    const seg = { ...r, arcLen, offset: accOffset }
    accOffset += rawLen
    return seg
  })
})

const radarReadout = computed(() => {
  const idx = activeSliceIdx.value
  if (idx >= 0 && currentRows.value[idx]) {
    const row = currentRows.value[idx]
    return {
      kicker: `LOCK // 0${idx + 1}`,
      value: row.cnt.toLocaleString(),
      label: row.name,
      sub: row.costText ? `${row.pct}% · ${row.costText}` : `${row.pct}% OF TOTAL`,
    }
  }
  if (currentDeck.value.key === 'status') {
    return {
      kicker: 'ACTIVE RATE',
      value: `${activeRate.value}%`,
      label: '设备在用率',
      sub: `${totalAssets.value} UNITS TRACKED`,
    }
  }
  const top = currentRows.value[0]
  return {
    kicker: `TOP // ${currentDeck.value.short}`,
    value: top ? top.cnt.toLocaleString() : '0',
    label: top ? top.name : '暂无数据',
    sub: top ? `${top.pct}% SHARE` : 'WAITING DATA',
  }
})

function stepDeck(delta: number) {
  activeSliceIdx.value = -1
  const len = deckModes.value.length || 1
  activeDeckIdx.value = (activeDeckIdx.value + delta + len) % len
}

function selectDeck(idx: number) {
  activeSliceIdx.value = -1
  activeDeckIdx.value = idx
}

function jumpFromSlice(row: BreakdownRow) {
  if (currentDeck.value.key === 'status' && row.name !== '未设定') {
    router.push({ path: '/assets', query: { status: row.name } })
  } else if (!/^未(设定|分类|分配部门|填写位置)$/.test(row.name)) {
    router.push({ path: '/assets', query: { q: row.name } })
  } else {
    router.push('/assets')
  }
}

const kpiCards = computed(() => {
  const s = stats.value || {}
  const fifthCard = hasGmp.value
    ? { label: 'GMP 台账', value: animNums.gmpTotal.toLocaleString(), sub: `供应商电脑 ${s.gmp?.vendor_count || 0} 台`, badge: 'GMP', to: '/gmp' }
    : {
        label: '业务台账',
        value: `${ledgerSummary.value.length} 模块`,
        sub: `累计 ${ledgerTotalRecords.value.toLocaleString()} 条业务记录`,
        badge: 'MOD',
        to: ledgerSummary.value[0]?.route || '/modules',
      }
  return [
    { label: '资产总数', value: animNums.total.toLocaleString(), sub: `本月新增 ${s.month_new_assets || 0} 台`, badge: 'ALL', to: '/assets' },
    { label: '已领用 / 借用', value: `${animNums.checkedOut} / ${animNums.loaned}`, sub: `在用占比 ${activeRate.value}%`, badge: `${activeRate.value}%`, to: '/assets?status=已领用' },
    { label: '在库可用', value: animNums.inStock.toLocaleString(), sub: '可随时领用或借出', badge: 'READY', to: '/assets?status=在库' },
    { label: '维修中', value: `${animNums.repairing}`, sub: '点击查看维修记录', badge: 'OPS', to: '/assets?tab=maintenance' },
    fifthCard,
    { label: '资产总原值', value: `¥${animNums.totalCost.toLocaleString()}`, sub: `在职员工 ${s.employee_active || s.employee_total || 0} 人`, badge: 'VALUE', to: '/system/reports' },
  ]
})

function classifyLog(action: string): 'flow' | 'ops' | 'edit' {
  const a = String(action || '')
  if (/领用|归还|借用|借出|回收/.test(a)) return 'flow'
  if (/维修|报修|报废|维保|完修/.test(a)) return 'ops'
  return 'edit'
}

function actionTone(action: string) {
  const a = String(action || '')
  if (/报废|删除|高风险/.test(a)) return 'danger'
  if (/维修|报修/.test(a)) return 'warn'
  if (/领用|借用|借出/.test(a)) return 'accent'
  if (/归还|完修|新增|导入/.test(a)) return 'success'
  return 'neutral'
}

function formatTime(raw: string) {
  const s = String(raw || '').replace('T', ' ')
  return s.length >= 16 ? s.slice(5, 16) : s
}

const logFilters = computed(() => {
  const all = recentLogs.value
  return [
    { key: 'all' as const, label: '全部', count: all.length },
    { key: 'flow' as const, label: '领用借用', count: all.filter((x) => classifyLog(x.action) === 'flow').length },
    { key: 'ops' as const, label: '维修运维', count: all.filter((x) => classifyLog(x.action) === 'ops').length },
    { key: 'edit' as const, label: '录入变更', count: all.filter((x) => classifyLog(x.action) === 'edit').length },
  ]
})

const filteredLogs = computed(() => {
  const list = logFilter.value === 'all'
    ? recentLogs.value
    : recentLogs.value.filter((x) => classifyLog(x.action) === logFilter.value)
  return list.slice(0, 10)
})

const gmpProtectionPct = computed(() => {
  const g = stats.value?.gmp || {}
  const total = Number(g.total || 0)
  return total > 0 ? Math.round((Number(g.anti_delete_count || 0) / total) * 100) : 0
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

async function fetchDashboardData() {
  const [st, lg] = await Promise.all([
    api('/api/stats').catch(() => null),
    api('/api/logs?page=1&page_size=20').catch(() => ({ items: [] })),
  ])
  stats.value = st
  recentLogs.value = lg?.items || lg || []

  const sMap = new Map<string, number>()
  for (const row of (st?.by_status || [])) {
    sMap.set(String(row.name || ''), Number(row.cnt || 0))
  }
  animateKpiNumbers({
    total: Number(st?.total_assets || 0),
    checkedOut: sMap.get('已领用') || 0,
    loaned: sMap.get('借用中') || 0,
    inStock: sMap.get('在库') || 0,
    repairing: sMap.get('维修中') || 0,
    gmpTotal: Number(st?.gmp?.total || 0),
    totalCost: Math.round(Number(st?.total_cost || 0)),
  })
  requestAnimationFrame(() => {
    barsMounted.value = true
  })
}

async function refreshDashboard() {
  if (refreshing.value) return
  refreshing.value = true
  try {
    await fetchDashboardData()
  } finally {
    refreshing.value = false
  }
}

onMounted(async () => {
  updateClock()
  clockTimer = window.setInterval(updateClock, 1000)

  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    motionPaused.value = true
  }

  if (deckRef.value && 'IntersectionObserver' in window) {
    observer = new IntersectionObserver(
      (entries) => {
        deckVisible.value = Boolean(entries[0]?.isIntersecting)
      },
      { threshold: 0.1 }
    )
    observer.observe(deckRef.value)
  }

  cycleTimer = window.setInterval(() => {
    if (motionPaused.value || deckHovered.value || !deckVisible.value || document.hidden) return
    stepDeck(1)
  }, 6500)

  await fetchDashboardData()
})

onBeforeUnmount(() => {
  clearInterval(clockTimer)
  clearInterval(cycleTimer)
  cancelAnimationFrame(countRaf)
  observer?.disconnect()
})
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
  white-space: nowrap;
}
.ef-clock-pill .sep { opacity: 0.35; }
@media (prefers-reduced-motion: no-preference) {
  .pulse-dot {
    animation: efPulseDot 2.2s ease-in-out infinite;
  }
}
@keyframes efPulseDot {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
}

/* ==========================================================================
   Endfield Dark Architectural Telemetry Deck (Light-Dark Band Contrast Rhythm)
   ========================================================================== */
.ef-telemetry-deck {
  position: relative;
  background: #131418;
  color: #e8eaef;
  border: 1px solid rgba(255, 255, 255, 0.14);
  padding: 18px 22px 18px 26px;
  margin-bottom: 16px;
  overflow: hidden;
  box-shadow: 0 14px 36px rgba(0, 0, 0, 0.16);
}
.deck-yellow-spine {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 4px;
  background: #fffa00;
}
.deck-grid-bg {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background-image:
    linear-gradient(to right, rgba(255, 255, 255, 0.04) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255, 255, 255, 0.04) 1px, transparent 1px);
  background-size: 48px 48px;
  mask-image: radial-gradient(circle at 22% 50%, rgba(0, 0, 0, 0.9), transparent 80%);
  -webkit-mask-image: radial-gradient(circle at 22% 50%, rgba(0, 0, 0, 0.9), transparent 80%);
}
.deck-watermark {
  position: absolute;
  right: 18px;
  bottom: 6px;
  font-size: 36px;
  font-weight: 800;
  letter-spacing: 0.1em;
  color: rgba(255, 255, 255, 0.032);
  pointer-events: none;
  user-select: none;
  white-space: nowrap;
}

.deck-header {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 14px;
}
.deck-eyebrow {
  display: flex;
  align-items: center;
  gap: 9px;
  font-size: 10.5px;
  letter-spacing: 0.14em;
  color: #9ba3b4;
  margin-bottom: 5px;
}
.eyebrow-sq {
  width: 7px;
  height: 7px;
  background: #fffa00;
  flex-shrink: 0;
}
.deck-heading {
  margin: 0;
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 18px;
  font-weight: 800;
  color: #ffffff;
  line-height: 1.25;
}
.deck-heading .bracket {
  color: #fffa00;
  font-weight: 700;
}
.deck-heading-sub {
  font-size: 12px;
  font-weight: 400;
  color: #8f97a6;
  margin-left: 6px;
}

.deck-controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.ef-stripes-dark {
  background-image: repeating-linear-gradient(
    -45deg,
    rgba(255, 255, 255, 0.06),
    rgba(255, 255, 255, 0.06) 4px,
    transparent 4px,
    transparent 8px
  );
}
.deck-pill-nav {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 3px 5px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  background-color: #1c1e24;
}
.deck-circle-btn {
  width: 24px;
  height: 24px;
  border: none;
  border-radius: 50%;
  background: #ffffff;
  color: #141414;
  font-size: 15px;
  font-weight: 700;
  line-height: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color 140ms var(--ease-out), transform 140ms var(--ease-out);
}
.deck-circle-btn:hover {
  background: #fffa00;
  transform: scale(1.06);
}
.deck-counter {
  font-size: 11.5px;
  letter-spacing: 0.08em;
  color: #9ba3b4;
  min-width: 38px;
  text-align: center;
}
.deck-counter strong {
  color: #fffa00;
}

.deck-pause-btn {
  height: 32px;
  padding: 0 10px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  background: #1c1e24;
  color: #d6dae2;
  font-size: 10.5px;
  letter-spacing: 0.1em;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  transition: border-color 140ms var(--ease-out), color 140ms var(--ease-out);
}
.deck-pause-btn:hover {
  border-color: #fffa00;
  color: #ffffff;
}
.pause-dot {
  width: 6px;
  height: 6px;
  background: #48d2a0;
}
.pause-dot.paused {
  background: #8a919e;
}

/* 4-Segment Horizontal Progress & Mode Switcher (Endfield #lore style) */
.deck-segments {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 18px;
}
.seg-btn {
  padding: 0;
  border: none;
  background: transparent;
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.seg-bar {
  height: 3px;
  width: 100%;
  background: rgba(255, 255, 255, 0.14);
  overflow: hidden;
  display: block;
}
.seg-bar-fill {
  display: block;
  height: 100%;
  width: 100%;
  background: #fffa00;
  transform: scaleX(0);
  transform-origin: left;
  transition: transform 240ms var(--ease-out);
}
.seg-btn.active .seg-bar-fill {
  transform: scaleX(1);
}
.seg-label {
  font-size: 10.5px;
  letter-spacing: 0.08em;
  color: #7c8494;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  transition: color 140ms var(--ease-out);
}
.seg-btn:hover .seg-label { color: #d6dae2; }
.seg-btn.active .seg-label { color: #fffa00; font-weight: 700; }

/* 2-Column Telemetry Visualizer Body */
.deck-body {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: 248px minmax(0, 1fr);
  gap: 24px;
  align-items: center;
}
@media (max-width: 820px) {
  .deck-body {
    grid-template-columns: 1fr;
    gap: 16px;
  }
}

.radar-stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.radar-frame {
  position: relative;
  width: 224px;
  height: 224px;
}
.radar-svg {
  width: 100%;
  height: 100%;
  display: block;
}
.radar-orbit-cw,
.radar-orbit-ccw {
  transform-origin: 120px 120px;
}
@media (prefers-reduced-motion: no-preference) {
  .radar-orbit-cw {
    animation: efOrbitCw 36s linear infinite;
  }
  .radar-orbit-ccw {
    animation: efOrbitCcw 26s linear infinite;
  }
}
.ef-telemetry-deck.motion-paused .radar-orbit-cw,
.ef-telemetry-deck.motion-paused .radar-orbit-ccw {
  animation-play-state: paused;
}
@keyframes efOrbitCw {
  to { transform: rotate(360deg); }
}
@keyframes efOrbitCcw {
  to { transform: rotate(-360deg); }
}

.radar-arc {
  cursor: pointer;
  transition: stroke-width 180ms var(--ease-out), opacity 180ms var(--ease-out), stroke-dasharray 340ms var(--ease-out), stroke-dashoffset 340ms var(--ease-out);
}
.radar-center {
  position: absolute;
  inset: 38px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  pointer-events: none;
}
.radar-kicker {
  font-size: 9.5px;
  letter-spacing: 0.14em;
  color: #fffa00;
  margin-bottom: 2px;
}
.radar-value {
  font-size: 32px;
  font-weight: 800;
  color: #ffffff;
  line-height: 1.05;
  letter-spacing: -0.03em;
}
.radar-label {
  max-width: 132px;
  font-size: 12px;
  font-weight: 600;
  color: #d6dae2;
  margin-top: 3px;
}
.radar-pct {
  font-size: 10px;
  letter-spacing: 0.08em;
  color: #8a919e;
  margin-top: 2px;
}

.radar-meta-strip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 10px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.1);
  font-size: 10px;
  letter-spacing: 0.1em;
  color: #a5acb8;
}
.meta-div { opacity: 0.35; }

/* Right Ranked Breakdown + Endfield Polygon Wipe Transition */
.deck-breakdown {
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 12px;
}
.breakdown-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
  min-height: 204px;
}
.breakdown-empty {
  margin: auto 0;
  padding: 32px 12px;
  text-align: center;
  font-size: 12px;
  color: #8a919e;
  border: 1px dashed rgba(255, 255, 255, 0.14);
}

.bd-row {
  width: 100%;
  padding: 7px 10px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.025);
  color: #e8eaef;
  text-align: left;
  cursor: default;
  display: flex;
  flex-direction: column;
  gap: 6px;
  transition: background-color 140ms var(--ease-out), border-color 140ms var(--ease-out), transform 140ms var(--ease-out);
}
.bd-row.clickable { cursor: pointer; }
.bd-row:hover,
.bd-row.active {
  background: rgba(255, 255, 255, 0.07);
  border-color: rgba(255, 250, 0, 0.52);
  transform: translateX(3px);
}
.bd-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 12.5px;
}
.bd-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.bd-idx {
  font-size: 10px;
  color: #7c8494;
  flex-shrink: 0;
}
.bd-swatch {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
}
.bd-name {
  font-weight: 600;
  color: #ffffff;
}
.bd-right {
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-shrink: 0;
  font-size: 12px;
}
.bd-cost {
  font-size: 11px;
  color: #8f97a6;
}
.bd-cnt {
  font-weight: 700;
  color: #ffffff;
}
.bd-pct {
  font-size: 11px;
  color: #fffa00;
  min-width: 32px;
  text-align: right;
}

.bd-track {
  height: 4px;
  width: 100%;
  background: rgba(255, 255, 255, 0.08);
  overflow: hidden;
}
.bd-fill {
  height: 100%;
  width: 100%;
  transform-origin: left;
  transition: transform 340ms var(--ease-out);
}

.deck-foot-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
  font-size: 10px;
  letter-spacing: 0.1em;
  color: #7c8494;
}
.deck-link-btn {
  padding: 4px 10px;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-left: 3px solid #fffa00;
  background: #24262c;
  color: #ffffff;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
  cursor: pointer;
  transition: background-color 140ms var(--ease-out), color 140ms var(--ease-out);
}
.deck-link-btn:hover {
  background: #fffa00;
  color: #141414;
}

/* Endfield Directional Polygon Wipe Transition (#gameplay/#aic inspired) */
.ef-deck-wipe-enter-active {
  transition:
    clip-path 240ms cubic-bezier(0.22, 1, 0.36, 1),
    transform 240ms cubic-bezier(0.22, 1, 0.36, 1),
    opacity 180ms ease-out;
}
.ef-deck-wipe-leave-active {
  transition: opacity 120ms ease-in, transform 120ms ease-in;
}
.ef-deck-wipe-enter-from {
  opacity: 0;
  transform: translateX(12px);
  clip-path: polygon(0 0, 0 0, 0 100%, 0 100%);
}
.ef-deck-wipe-enter-to {
  opacity: 1;
  transform: translateX(0);
  clip-path: polygon(0 0, 100% 0, 100% 100%, 0 100%);
}
.ef-deck-wipe-leave-to {
  opacity: 0;
  transform: translateX(-8px);
}
@media (prefers-reduced-motion: reduce) {
  .ef-deck-wipe-enter-active,
  .ef-deck-wipe-leave-active {
    transition: opacity 100ms linear;
  }
  .ef-deck-wipe-enter-from,
  .ef-deck-wipe-leave-to {
    transform: none;
    clip-path: none;
  }
}

/* ==========================================================================
   Disciplined Endfield Architectural Divider Strip (Replaces Loud Yellow Bar)
   ========================================================================== */
.ef-arch-band {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 6px 14px;
  margin-bottom: 12px;
  background: #191a1f;
  color: #e8eaef;
  border-left: 4px solid #fffa00;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.14em;
}
.arch-left {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}
.arch-sq {
  width: 6px;
  height: 6px;
  background: #fffa00;
}
.arch-right {
  color: #9ba3b4;
}

/* 3x2 Sharp Chamfered Industrial KPI Grid */
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 18px;
}
@media (max-width: 960px) { .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 540px) {
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
  .kpi-card {
    padding: 12px 12px;
  }
  .kpi-val {
    font-size: 22px;
  }
  .kpi-lbl {
    font-size: 12px;
  }
  .kpi-sub {
    font-size: 11px;
  }
  .deck-segments {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 10px;
  }
  .radar-frame {
    width: 192px;
    height: 192px;
  }
  .radar-value {
    font-size: 26px;
  }
  .panel-box {
    padding: 12px 13px;
  }
}
@media (max-width: 340px) {
  .kpi-grid {
    grid-template-columns: 1fr;
  }
}

.kpi-card {
  text-align: left;
  padding: 16px 18px;
  cursor: pointer;
  border-top: 2px solid transparent;
  transition: transform var(--dur-fast) var(--ease-out), border-color var(--dur-fast) var(--ease-out);
}
@media (prefers-reduced-motion: no-preference) {
  .kpi-card {
    animation: efEnter 240ms var(--ease-out) backwards;
    animation-delay: calc(var(--i, 0) * 38ms);
  }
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
  transition: transform 160ms var(--ease-out), color 160ms var(--ease-out);
}
.kpi-card:hover .kpi-plus {
  color: var(--ink);
  transform: rotate(90deg);
}

.kpi-val {
  font-size: 28px;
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

/* 2-Column Operational Split */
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
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--border);
}
.panel-head-right {
  display: flex;
  align-items: center;
  gap: 6px;
}
.mini-action-btn {
  height: 26px;
  padding: 0 9px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 11px;
  cursor: pointer;
  transition: border-color 140ms var(--ease-out), color 140ms var(--ease-out);
}
.mini-action-btn:hover { border-color: var(--border-strong); color: var(--ink); }
.mini-action-btn:disabled { opacity: 0.55; cursor: wait; }

.panel-code {
  font-size: 10px;
  letter-spacing: 0.14em;
  color: var(--muted);
  margin-bottom: 2px;
}
.panel-title { margin: 0; font-size: 15px; font-weight: 700; }

/* Live Audit Timeline Stream */
.feed-filters {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 12px;
}
.filter-chip {
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-2);
  font-size: 11.5px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  transition: background-color 140ms var(--ease-out), border-color 140ms var(--ease-out), color 140ms var(--ease-out);
}
.filter-chip:hover { border-color: var(--border-strong); color: var(--ink); }
.filter-chip.active {
  background: #141414;
  border-color: #141414;
  border-left: 3px solid #fffa00;
  color: #ffffff;
  font-weight: 600;
}
.filter-cnt {
  font-size: 10.5px;
  opacity: 0.72;
}

.feed-stream {
  max-height: 360px;
  overflow-y: auto;
  padding-right: 4px;
}
.feed-empty {
  padding: 36px 12px;
  text-align: center;
  font-size: 12px;
  color: var(--muted);
  border: 1px dashed var(--border);
}
.feed-list {
  display: flex;
  flex-direction: column;
}
.feed-item {
  display: grid;
  grid-template-columns: 16px minmax(0, 1fr);
  gap: 10px;
  padding: 9px 6px;
  border-bottom: 1px solid var(--border);
  transition: background-color 140ms var(--ease-out);
}
.feed-item:last-child { border-bottom: none; }
.feed-item:hover { background: var(--bg-subtle); }

.feed-rail {
  position: relative;
  display: flex;
  justify-content: center;
  padding-top: 5px;
}
.feed-rail::before {
  content: "";
  position: absolute;
  top: 16px;
  bottom: -14px;
  width: 1px;
  background: var(--border);
}
.feed-item:last-child .feed-rail::before { display: none; }
.feed-node {
  width: 7px;
  height: 7px;
  background: var(--muted);
  flex-shrink: 0;
}
.feed-node.accent { background: #fffa00; box-shadow: 0 0 0 1px rgba(20, 20, 20, 0.38); }
.feed-node.success { background: var(--success); }
.feed-node.warn { background: var(--warn); }
.feed-node.danger { background: var(--danger); }

.feed-main { min-width: 0; }
.feed-top-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 3px;
}
.feed-action {
  font-size: 10.5px;
  font-weight: 700;
  padding: 1px 6px;
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  color: var(--ink);
}
.feed-action.accent { background: #191a1f; color: #fffa00; border-color: rgba(255, 250, 0, 0.45); }
.feed-action.success { background: var(--success-bg); color: var(--success); border-color: transparent; }
.feed-action.warn { background: var(--warn-bg); color: var(--warn); border-color: transparent; }
.feed-action.danger { background: var(--danger-bg); color: var(--danger); border-color: transparent; }

.feed-tag {
  border: 1px solid var(--border);
  background: transparent;
  color: var(--ink);
  font-size: 11px;
  font-weight: 700;
  padding: 1px 6px;
  cursor: pointer;
}
.feed-tag:hover { border-color: var(--border-strong); background: var(--bg-hover); }

.feed-diff-badge {
  font-size: 10px;
  color: var(--muted);
  padding: 1px 5px;
  background: var(--bg-subtle);
}
.feed-time {
  margin-left: auto;
  font-size: 11px;
  color: var(--muted);
}
.feed-meta-row {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: var(--text-2);
  min-width: 0;
}
.feed-op { flex-shrink: 0; }
.feed-op strong { color: var(--ink); font-weight: 600; }
.feed-target { flex-shrink: 0; }
.feed-note { color: var(--muted); min-width: 0; }

.ef-log-list-enter-active {
  transition: opacity 180ms var(--ease-out), transform 180ms var(--ease-out);
}
.ef-log-list-enter-from {
  opacity: 0;
  transform: translateY(5px);
}
@media (prefers-reduced-motion: reduce) {
  .ef-log-list-enter-from { transform: none; }
}

/* GMP Compliance Baseline */
.gmp-score-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  margin-bottom: 14px;
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-left: 3px solid var(--success);
}
.gmp-score-kicker {
  font-size: 10px;
  letter-spacing: 0.12em;
  color: var(--muted);
}
.gmp-score-desc {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink);
  margin-top: 2px;
}
.gmp-score-num {
  font-size: 24px;
  font-weight: 800;
  color: var(--success);
  line-height: 1;
}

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
.comp-fill {
  height: 100%;
  width: 100%;
  background: var(--ink);
  transform-origin: left;
  transition: transform 420ms var(--ease-out);
}
.comp-fill.success { background: var(--success); }
.comp-fill.warn { background: var(--warn); }
.comp-fill.danger { background: var(--danger); }

.ledger-empty-box {
  padding: 28px 16px;
  text-align: center;
  border: 1px dashed var(--border);
  background: var(--bg-subtle);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.ledger-empty-hint {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ink);
}
.ledger-empty-sub {
  font-size: 12px;
  color: var(--muted);
  margin-bottom: 4px;
}
.ledger-sum-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ledger-sum-row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--ink);
  cursor: pointer;
  text-align: left;
  transition: border-color var(--dur-fast) var(--ease-out), background-color var(--dur-fast) var(--ease-out);
}
.ledger-sum-row:hover {
  border-color: var(--border-strong);
  background: var(--bg-hover);
}
.ledger-sum-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.ledger-sum-name {
  flex: 1;
  font-size: 13px;
  font-weight: 600;
}
.ledger-sum-cnt {
  font-size: 12px;
  color: var(--text-2);
}
.ledger-sum-go {
  font-size: 12px;
  color: var(--muted);
}
</style>
