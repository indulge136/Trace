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
  scrollBehavior(_to, _from, saved) {
    return saved || { top: 0 }
  },
  routes: [
    { path: '/', redirect: '/home/discover' },
    ...places,
    ...visits,
    ...mates,
    ...social,
    { path: '/me/capsules', component: () => import('./pages/records/Capsules.vue') },
    { path: '/me/atlas', component: () => import('./pages/atlas/Atlas.vue') },
    { path: '/status', component: () => import('./pages/StatusPage.vue') },
    { path: '/record', component: () => import('./pages/records/Editor.vue') },
    { path: '/records/:id', component: () => import('./pages/records/Detail.vue') },
    { path: '/home/friends', component: () => import('./pages/records/Timeline.vue') },
    { path: '/day/:userId', component: () => import('./pages/records/Timeline.vue') },
    { path: '/me/records', component: () => import('./pages/records/Timeline.vue') },
    { path: '/me/journey', component: () => import('./pages/records/Journey.vue') },
    { path: '/me/drafts', component: () => import('./pages/records/Drafts.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/home/discover' },
  ],
})
const pinia = createPinia()
const app = createApp(App).use(pinia).use(router)
const state = app.runWithContext(() => useApp(pinia))
const initialized = state.init()
router.beforeEach(async (to) => {
  await initialized
  if (!state.me && to.meta.visitAuth) return { path: '/login', query: { redirect: to.fullPath } }
  if (
    !state.me &&
    /^\/(?:record(?:$|\/)|inbox|admin|me(?:$|\/)|day\/|conversations\/|home\/friends|questions\/new|mates\/new|mates\/[^/]+\/edit)/.test(
      to.path,
    )
  )
    return { path: '/login', query: { redirect: to.fullPath } }
})
Promise.all([initialized, router.isReady()]).then(() => app.mount('#app'))
