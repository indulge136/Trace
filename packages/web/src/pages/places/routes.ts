import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  { path: '/home/discover', component: () => import('./DiscoverPage.vue'), meta: { title: '发现' } },
  { path: '/search', component: () => import('./SearchPage.vue'), meta: { title: '搜索' } },
  { path: '/places/:id', component: () => import('./PlacePage.vue'), meta: { title: '地点详情' } },
  {
    path: '/questions/new',
    component: () => import('./NewQuestionPage.vue'),
    meta: { focused: true, title: '提个问题' },
  },
  { path: '/questions/:id', component: () => import('./QuestionPage.vue'), meta: { title: '地点问答' } },
  { path: '/me/questions', component: () => import('./QuestionsPage.vue'), meta: { title: '我的问答' } },
  { path: '/me/places', component: () => import('./PrivatePlaces.vue'), meta: { title: '私人地点簿' } },
  { path: '/admin/places', component: () => import('./PlacesAdmin.vue'), meta: { title: '地点管理' } },
]

export default routes
