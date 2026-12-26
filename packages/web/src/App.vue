<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Compass,
  MapPin,
  Trees,
  Users,
  SquarePen,
  Heart,
  UserRound,
  Bell,
  LogIn,
  Plus,
  ShieldCheck,
  ChevronLeft,
  CheckCircle2,
  CircleAlert,
  Bookmark,
  Store,
} from 'lucide-vue-next'
import { useApp } from './store'
import Avatar from './components/Avatar.vue'
import Modal from './components/Modal.vue'
import CaptureRuntime from './pages/records/CaptureRuntime.vue'
const app = useApp()
const view = useRoute(),
  router = useRouter()
const items = [
  { path: '/home/discover', name: '发现', icon: Compass },
  { path: '/home/friends', name: '亲友', icon: Heart },
  { path: '/mates', name: '找搭子', icon: Users },
  { path: '/record', name: '记足迹', icon: SquarePen },
  { path: '/inbox', name: '消息', icon: Bell },
  { path: '/me', name: '我的', icon: UserRound },
]
const navigation = computed(() =>
  items.flatMap((n) => {
    if (n.path === '/record')
      return app.config.visits_enabled ? [{ path: '/visits', name: '探店', icon: Store }] : []
    return [n]
  }),
)
const homeActive = computed(() => view.path.startsWith('/home/') || view.path === '/visits')
const navByPath = (path: string) => items.find((item) => item.path === path)!
const bottom = computed(() => [
  navByPath(view.path === '/home/friends' ? '/home/friends' : '/home/discover'),
  ...['/mates', '/record', '/inbox', '/me'].map(navByPath),
])
const selected = (path: string) => view.path === path || view.path.startsWith(path + '/')
const pageKey = computed(
  () => (app.me?.id || 'guest') + ':' + view.path + (view.path === '/record' ? view.fullPath : ''),
)
// A session can end in a different tab without triggering the navigation guard.
const loginRequired = computed(() => !app.me && view.meta.requiresAccount)
watch(
  loginRequired,
  (required) => {
    if (required) router.replace({ path: '/login', query: { redirect: view.fullPath } })
  },
  { flush: 'post' },
)
let timer = 0
const refreshing = ref(false)
async function refresh() {
  if (refreshing.value || document.hidden || (!app.me && !document.cookie.includes('trace_logged_in=1')))
    return
  refreshing.value = true
  try {
    await app.refresh()
  } finally {
    refreshing.value = false
  }
}
function back() {
  history.state?.back ? router.back() : router.replace('/')
}
onMounted(() => {
  window.addEventListener('focus', refresh)
  timer = window.setInterval(refresh, 25000)
})
onBeforeUnmount(() => {
  window.removeEventListener('focus', refresh)
  clearInterval(timer)
})
</script>
<template>
  <div class="app-frame">
    <CaptureRuntime />
    <aside class="side-nav">
      <RouterLink class="brand" to="/"><img class="logo" src="/trace.svg" alt="" />Trace</RouterLink>
      <nav aria-label="主导航">
        <RouterLink
          v-for="nav in navigation"
          :key="nav.path"
          :to="nav.path"
          class="nav-item"
          :class="{ selected: selected(nav.path) }"
        >
          <component :is="nav.icon" :size="22" />{{ nav.name }}
          <b v-if="nav.name === '消息' && app.unread" class="count">{{ app.unread }}</b>
        </RouterLink>
        <RouterLink class="write" to="/record"><Plus :size="22" />记足迹</RouterLink>
      </nav>
      <div class="nav-bottom">
        <div class="nav-landscape" aria-hidden="true">
          <Trees class="nav-forest" :size="29" fill="#bcf0c7" />
          <div class="nav-pin">
            <MapPin :size="44" fill="currentColor" />
            <Heart :size="16" fill="currentColor" />
          </div>
        </div>
        <span v-if="app.config.sample" class="sample-label small muted">展示环境 · 含虚构样例</span>
        <template v-if="app.me">
          <RouterLink v-if="app.me.role === 'admin'" class="minor" to="/admin"
            ><ShieldCheck :size="17" />管理中心</RouterLink
          >
          <RouterLink class="minor" to="/me/favorites"><Bookmark :size="17" />我的收藏</RouterLink>
          <RouterLink class="account" to="/me"
            ><Avatar :user="app.me" /><span
              ><b>{{ app.me.display_name }}</b
              ><small>@{{ app.me.handle }}</small></span
            ></RouterLink
          >
        </template>
        <template v-else>
          <RouterLink class="btn login-link" to="/login"><LogIn :size="17" />登录 / 注册</RouterLink>
        </template>
      </div>
    </aside>
    <header v-if="!view.path.startsWith('/users/') && view.path !== '/me/atlas'" class="mobile-head">
      <RouterLink v-if="homeActive" class="brand" to="/"
        ><img class="logo" src="/trace.svg" alt="" />Trace</RouterLink
      >
      <button v-else class="icon-btn" aria-label="返回" @click="back"><ChevronLeft /></button>
      <div v-if="homeActive" class="mobile-switch">
        <RouterLink to="/home/discover" :class="{ 'router-link-active': view.path === '/visits' }"
          >发现</RouterLink
        >
        <RouterLink to="/home/friends">亲友</RouterLink>
      </div>
      <div v-else-if="view.path === '/me/life' || view.path === '/me/recap'" class="mobile-switch">
        <RouterLink to="/me/life">人生地图</RouterLink>
        <RouterLink to="/me/recap">足迹回忆</RouterLink>
      </div>
      <span v-else class="mobile-label" :class="{ 'detail-title': view.path.startsWith('/records/') }">{{
        view.meta.title || (view.path.startsWith('/records/') ? '帖子详情' : 'Trace')
      }}</span>
      <RouterLink v-if="app.me" to="/me" aria-label="我的"><Avatar :user="app.me" :size="32" /></RouterLink>
      <RouterLink v-else-if="view.path !== '/login'" to="/login" class="mobile-sign">登录</RouterLink>
    </header>
    <main class="app-main">
      <RouterView v-if="!loginRequired" v-slot="{ Component }"
        ><component :is="Component" :key="pageKey"
      /></RouterView>
    </main>
    <nav class="bottom-nav" aria-label="移动导航">
      <RouterLink
        v-for="nav in bottom"
        :key="nav.path"
        :to="nav.path"
        :class="{
          selected: selected(nav.path) || (nav.path.startsWith('/home/') && view.path.startsWith('/visits')),
          newpost: nav.path === '/record',
        }"
      >
        <span
          ><component
            :is="nav.path === '/record' ? Plus : nav.icon"
            :size="nav.path === '/record' ? 27 : 23"
          /><b v-if="nav.name === '消息' && app.unread" class="count">{{ app.unread }}</b></span
        >
        {{ nav.path.startsWith('/home/') ? '首页' : nav.name }}
      </RouterLink>
    </nav>
    <div v-if="app.message" role="status" class="notice" :class="{ warning: app.warning }">
      <component :is="app.warning ? CircleAlert : CheckCircle2" :size="18" />{{ app.message }}
    </div>
    <Modal :model-value="!!app.promptText" title="请确认" @update:model-value="app.decide(false)">
      {{ app.promptText }}
      <template #footer
        ><div class="row" style="justify-content: flex-end">
          <button class="btn" @click="app.decide(false)">取消</button
          ><button class="btn primary" @click="app.decide(true)">确定</button>
        </div></template
      >
    </Modal>
  </div>
</template>
