import type { RouteRecordRaw } from 'vue-router'
import './social.css'

const routes: RouteRecordRaw[] = [
  { path: '/login', component: () => import('./Auth.vue'), meta: { title: '登录' } },
  { path: '/register', component: () => import('./Auth.vue'), meta: { title: '注册' } },
  { path: '/invite', component: () => import('./Invite.vue'), meta: { title: '好友邀请' } },
  { path: '/users/:id', component: () => import('./Profile.vue'), meta: { title: '个人主页' } },
  { path: '/me', component: () => import('./Me.vue'), meta: { title: '我的' } },
  { path: '/me/settings', component: () => import('./Settings.vue'), meta: { title: '账号与隐私' } },
  { path: '/me/friends', component: () => import('./People.vue'), meta: { title: '好友与分组' } },
  { path: '/me/favorites', component: () => import('./Favorites.vue'), meta: { title: '收藏与关注' } },
  { path: '/inbox', component: () => import('./Inbox.vue'), meta: { title: '消息' } },
  {
    path: '/conversations/:id',
    component: () => import('./Chat.vue'),
    meta: { focused: true, title: '私信' },
  },
  { path: '/admin', component: () => import('./Moderation.vue'), meta: { title: '管理中心' } },
]
export default routes
