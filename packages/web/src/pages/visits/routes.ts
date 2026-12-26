import './visits.css'
import type { RouteRecordRaw } from 'vue-router'
const meta = { visitAuth: true }
const hall = () => import('./Hall.vue')
const routes: RouteRecordRaw[] = [
  {
    path: '/visits',
    component: hall,
    beforeEnter: (to) => {
      if (to.query.scope === 'posted' || to.query.scope === 'taken')
        return { path: '/me/visits', query: to.query, replace: true }
    },
  },
  { path: '/me/visits', meta, component: hall },
  { path: '/visits/new', meta, component: () => import('./Publish.vue') },
  { path: '/visits/wallet', meta, component: () => import('./Wallet.vue') },
  { path: '/visits/:id/report', meta, component: () => import('./Report.vue') },
  { path: '/visits/:id', component: () => import('./Detail.vue') },
  { path: '/admin/visits', meta, component: () => import('./Cases.vue') },
  { path: '/admin/visits/:id', meta, component: () => import('./Detail.vue') },
]
export default routes
