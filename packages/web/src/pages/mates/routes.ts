import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  { path: '/mates', component: () => import('./MatesPage.vue') },
  { path: '/mates/new', component: () => import('./MateEditor.vue') },
  { path: '/mates/:id/edit', component: () => import('./MateEditor.vue') },
  { path: '/mates/:id', component: () => import('./MateDetail.vue') },
  { path: '/me/mates', component: () => import('./MatesPage.vue') },
  { path: '/admin/topics', component: () => import('./TopicAdmin.vue') },
]

export default routes
