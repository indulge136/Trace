import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  { path: '/home/discover', component: () => import('./DiscoverPage.vue') },
  { path: '/search', component: () => import('./SearchPage.vue') },
  { path: '/places/:id', component: () => import('./PlacePage.vue') },
  { path: '/questions/new', component: () => import('./NewQuestionPage.vue') },
  { path: '/questions/:id', component: () => import('./QuestionPage.vue') },
  { path: '/me/questions', component: () => import('./QuestionsPage.vue') },
  { path: '/me/places', component: () => import('./PrivatePlaces.vue') },
  { path: '/admin/places', component: () => import('./PlacesAdmin.vue') },
]

export default routes
