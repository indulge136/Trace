import type { RouteRecordRaw } from 'vue-router'
import './social.css'

const routes: RouteRecordRaw[] = [
  { path: '/login', component: () => import('./Auth.vue') },
  { path: '/register', component: () => import('./Auth.vue') },
  { path: '/invite', component: () => import('./Invite.vue') },
  { path: '/users/:id', component: () => import('./Profile.vue') },
  { path: '/me', component: () => import('./Me.vue') },
  { path: '/me/settings', component: () => import('./Settings.vue') },
  { path: '/me/friends', component: () => import('./People.vue') },
  { path: '/me/favorites', component: () => import('./Favorites.vue') },
  { path: '/inbox', component: () => import('./Inbox.vue') },
  { path: '/conversations/:id', component: () => import('./Chat.vue') },
  { path: '/admin', component: () => import('./Moderation.vue') },
]
export default routes
