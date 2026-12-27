import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import './style.css'
import App from './App.vue'
import { useApp } from './store'
import mates from './pages/mates/routes'
import social from './pages/social/routes'
import places from './pages/places/routes'
import visits from './pages/visits/routes'

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, from, saved) {
    if (
      to.path === from.path &&
      to.query.date !== from.query.date &&
      (to.path === '/me' || to.path.startsWith('/users/'))
    )
      return false
    return saved || { top: 0 }
  },
  routes: [
    { path: '/', redirect: '/home/discover' },
    ...places,
    ...visits,
    ...mates,
    ...social,
    {
      path: '/me/capsules',
      component: () => import('./pages/records/Capsules.vue'),
      meta: { title: '地点时光胶囊' },
    },
    {
      path: '/me/atlas',
      component: () => import('./pages/atlas/Atlas.vue'),
      meta: { title: '我们的地图册' },
    },
    { path: '/status', component: () => import('./pages/StatusPage.vue'), meta: { title: '服务状态' } },
    {
      path: '/record',
      component: () => import('./pages/records/Editor.vue'),
      meta: { focused: true, title: '记足迹' },
    },
    {
      path: '/relays/:id',
      component: () => import('./pages/records/StreetRelay.vue'),
      meta: { title: '街角接力', focused: true },
    },
    {
      path: '/records/:id',
      component: () => import('./pages/records/Detail.vue'),
      meta: { title: '帖子详情' },
    },
    {
      path: '/home/friends',
      component: () => import('./pages/records/Timeline.vue'),
      meta: { title: '好友动态' },
    },
    {
      path: '/day/:userId',
      component: () => import('./pages/records/Timeline.vue'),
      meta: { title: '每日足迹' },
    },
    {
      path: '/me/records',
      component: () => import('./pages/records/Timeline.vue'),
      meta: { title: '我的足迹' },
    },
    {
      path: '/me/day',
      component: () => import('./pages/records/DayReplay.vue'),
      meta: { title: '日记回放' },
    },
    {
      path: '/me/pair/:id',
      component: () => import('./pages/records/PairDay.vue'),
      meta: { title: '两人回看', focused: true },
    },
    { path: '/me/life', component: () => import('./pages/life/LifeMap.vue'), meta: { title: '人生地图' } },
    { path: '/me/recap', component: () => import('./pages/life/Recap.vue'), meta: { title: '足迹回忆' } },
    {
      path: '/me/journey',
      component: () => import('./pages/records/Journey.vue'),
      meta: { title: '记录方式' },
    },
    { path: '/me/drafts', component: () => import('./pages/records/Drafts.vue'), meta: { title: '草稿箱' } },
    { path: '/:pathMatch(.*)*', redirect: '/home/discover' },
  ],
})
const pinia = createPinia()
const app = createApp(App).use(pinia).use(router)
const state = app.runWithContext(() => useApp(pinia))
const initialized = state.init()
router.beforeEach(async (to) => {
  await initialized
  if (to.path === '/me/capsules') to.meta.focused = !!(to.query.write || to.query.to || to.query.compose)
  to.meta.requiresAccount =
    !!to.meta.visitAuth ||
    /^\/(?:record(?:$|\/)|inbox|admin|me(?:$|\/)|day\/|conversations\/|home\/friends|questions\/new|mates\/new|mates\/[^/]+\/edit)/.test(
      to.path,
    )
  if (!state.me && to.meta.requiresAccount) return { path: '/login', query: { redirect: to.fullPath } }
})
router.afterEach((to, _from, failure) => {
  if (!failure) document.title = to.meta.title ? String(to.meta.title) + ' · Trace' : 'Trace · 发现身边的生活'
})
Promise.all([initialized, router.isReady()]).then(() => app.mount('#app'))
if (import.meta.env.PROD && 'serviceWorker' in navigator && window.isSecureContext) {
  navigator.serviceWorker.register('/photo-share.js').catch(() => {
    // System share targets are optional. The regular file picker works without one.
  })
}
