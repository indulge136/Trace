import './visits.css'
const meta = { visitAuth: true }
export default [
  { path: '/visits', component: () => import('./Hall.vue') },
  { path: '/visits/new', meta, component: () => import('./Publish.vue') },
  { path: '/visits/wallet', meta, component: () => import('./Wallet.vue') },
  { path: '/visits/:id/report', meta, component: () => import('./Report.vue') },
  { path: '/visits/:id', component: () => import('./Detail.vue') },
  { path: '/admin/visits', meta, component: () => import('./Cases.vue') },
  { path: '/admin/visits/:id', meta, component: () => import('./Detail.vue') },
]
