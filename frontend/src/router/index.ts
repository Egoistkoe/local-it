import { createRouter, createWebHashHistory } from 'vue-router'
import LoginView from '@/views/LoginView.vue'
import DashboardView from '@/views/DashboardView.vue'
import AssetsView from '@/views/AssetsView.vue'
import GmpView from '@/views/GmpView.vue'
import DynamicLedgerView from '@/views/DynamicLedgerView.vue'
import OpsView from '@/views/OpsView.vue'
import ModularConfigView from '@/views/ModularConfigView.vue'
import SystemView from '@/views/SystemView.vue'

export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', component: LoginView, meta: { public: true, title: '登录' } },
    { path: '/', redirect: '/dashboard' },
    { path: '/dashboard', component: DashboardView, meta: { title: '总览仪表盘' } },
    { path: '/assets', component: AssetsView, meta: { title: '资产台账' } },
    { path: '/gmp', component: GmpView, meta: { title: 'GMP 合规台账' } },
    { path: '/ledger/:key', component: DynamicLedgerView, meta: { title: '业务台账' } },
    { path: '/ops', redirect: '/assets?tab=maintenance' },
    { path: '/modules', component: ModularConfigView, meta: { title: '模块化配置' } },
    { path: '/system/:section', component: SystemView, meta: { title: '审计与系统设置' } },
  ],
})
