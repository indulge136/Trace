import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  { path: '/mates', component: () => import('./MatesPage.vue'), meta: { title: '饭搭子' } },
  {
    path: '/mates/new',
    component: () => import('./MateEditor.vue'),
    meta: { focused: true, title: '发起饭约' },
  },
  {
    path: '/mates/:id/edit',
    component: () => import('./MateEditor.vue'),
    meta: { focused: true, title: '编辑饭约' },
  },
  { path: '/mates/:id', component: () => import('./MateDetail.vue'), meta: { title: '饭约详情' } },
  { path: '/me/mates', component: () => import('./MatesPage.vue'), meta: { title: '我的饭约' } },
  { path: '/admin/topics', component: () => import('./TopicAdmin.vue'), meta: { title: '主题管理' } },
]

export default routes
