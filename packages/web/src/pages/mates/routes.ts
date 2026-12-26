import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  { path: '/mates', component: () => import('./MatesPage.vue') },
  { path: '/mates/new', component: () => import('./MateEditor.vue'), meta: { title: '发起饭约' } },
  { path: '/mates/:id/edit', component: () => import('./MateEditor.vue'), meta: { title: '编辑' } },
  { path: '/mates/:id', component: () => import('./MateDetail.vue'), meta: { title: '详情' } },
  { path: '/me/mates', component: () => import('./MatesPage.vue') },
  { path: '/admin/topics', component: () => import('./TopicAdmin.vue') },
]

export default routes
