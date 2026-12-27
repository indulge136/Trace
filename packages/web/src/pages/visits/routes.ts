import './visits.css'
import type { RouteRecordRaw } from 'vue-router'
const meta = { visitAuth: true }
const hall = () => import('./Hall.vue')
const routes: RouteRecordRaw[] = [
  {
    path: '/visits',
    meta: { title: '帮我看看' },
    component: hall,
    beforeEnter: (to) => {
      if (to.query.scope === 'posted' || to.query.scope === 'taken')
        return { path: '/me/visits', query: to.query, replace: true }
    },
  },
  { path: '/me/visits', meta: { ...meta, title: '我的互助' }, component: hall },
  {
    path: '/visits/new',
    meta: { focused: true, ...meta, title: '发起求助' },
    component: () => import('./Publish.vue'),
  },
  { path: '/visits/wallet', meta: { ...meta, title: '模拟积分' }, component: () => import('./Wallet.vue') },
  {
    path: '/visits/:id/report',
    meta: { focused: true, ...meta, title: '现场报告' },
    component: () => import('./Report.vue'),
  },
  { path: '/visits/:id', component: () => import('./Detail.vue'), meta: { title: '互助详情' } },
  { path: '/admin/visits', meta: { ...meta, title: '争议队列' }, component: () => import('./Cases.vue') },
  {
    path: '/admin/visits/:id',
    meta: { ...meta, title: '互助争议' },
    component: () => import('./Detail.vue'),
  },
]
export default routes
