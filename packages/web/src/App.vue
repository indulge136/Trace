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
  MessageCircleMore,
  Soup,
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
import { useAction } from './pages/social/common'
import Avatar from './components/Avatar.vue'
import Modal from './components/Modal.vue'
import CaptureRuntime from './pages/records/CaptureRuntime.vue'
const app = useApp()
const view = useRoute(),
  router = useRouter()
const items = [
  { path: '/home/discover', name: '发现', icon: Compass },
  { path: '/mates', name: '饭搭子', icon: Soup },
  { path: '/record', name: '记足迹', icon: SquarePen },
  { path: '/home/friends', name: '好友', icon: Users },
  { path: '/me', name: '我的', icon: UserRound },
]
const navigation = computed(() =>
  items.flatMap((n) => {
    if (n.path === '/record')
      return app.config.visits_enabled ? [{ path: '/visits', name: '帮我看看', icon: Store }] : []
    return [n]
  }),
)
const homeActive = computed(() => view.path === '/home/discover' || view.path === '/visits')
const showDemo = computed(
  () => app.config.demo_enabled && !app.me && !['/login', '/register'].includes(view.path),
)
const { busy: enteringDemo, run: runLogin } = useAction()
const demoLabel = computed(() => (enteringDemo.value ? '正在登录…' : '登录展示账号'))
const unreadLabel = computed(() => (app.unread > 99 ? '99+' : app.unread))
const showHeader = computed(
  () =>
    !view.path.startsWith('/users/') && !['/me', '/me/atlas', '/mates', '/home/friends'].includes(view.path),
)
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
  if (history.state?.back) return router.back()
  if (view.path.startsWith('/visits/')) return router.replace('/visits')
  if (view.path.startsWith('/mates/')) return router.replace('/mates')
  if (view.path.startsWith('/conversations/')) return router.replace('/inbox?tab=chats')
  if (view.path.startsWith('/me/')) return router.replace('/me')
  router.replace('/')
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
  <div class="app-frame" :class="{ focused: view.meta.focused }">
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
        <span v-if="app.config.demo_enabled" class="sample-label small muted">展示环境 · 含虚构样例</span>
        <template v-if="app.me">
          <RouterLink class="minor mailbox" to="/inbox" aria-label="消息"
            ><MessageCircleMore :size="18" />消息<b v-if="app.unread" class="count">{{
              unreadLabel
            }}</b></RouterLink
          >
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
          <button
            v-if="showDemo"
            type="button"
            class="btn primary demo-entry"
            :disabled="enteringDemo"
            @click="runLogin(app.loginDemo)"
          >
            <UserRound :size="17" />{{ demoLabel }}
          </button>
          <RouterLink class="btn login-link" to="/login"><LogIn :size="17" />登录 / 注册</RouterLink>
        </template>
      </div>
    </aside>
    <header v-if="showHeader" class="mobile-head" :class="{ 'home-head': homeActive }">
      <RouterLink v-if="homeActive" class="brand" to="/"
        ><img class="logo" src="/trace.svg" alt="" />Trace</RouterLink
      >
      <button v-else class="icon-btn" aria-label="返回" @click="back"><ChevronLeft /></button>
      <div v-if="homeActive" id="discovery-actions"></div>
      <button
        v-if="homeActive && showDemo"
        type="button"
        class="only-mobile demo-entry"
        :disabled="enteringDemo"
        @click="runLogin(app.loginDemo)"
      >
        <span>{{ demoLabel }}</span>
      </button>
      <RouterLink v-if="homeActive" to="/inbox" class="messages-link" aria-label="消息" title="消息">
        <MessageCircleMore :size="25" />
        <b v-if="app.unread" class="count" aria-live="polite">{{ unreadLabel }}</b>
      </RouterLink>
      <div v-else-if="view.path === '/me/life' || view.path === '/me/recap'" class="mobile-switch">
        <RouterLink to="/me/life">人生地图</RouterLink>
        <RouterLink to="/me/recap">足迹回忆</RouterLink>
      </div>
      <span v-else class="mobile-label">{{ view.meta.title || 'Trace' }}</span>
      <RouterLink
        v-if="!homeActive && !app.me && !['/login', '/register'].includes(view.path)"
        to="/login"
        class="mobile-sign"
        >登录</RouterLink
      >
    </header>
    <main class="app-main">
      <RouterView v-if="!loginRequired" v-slot="{ Component }"
        ><component :is="Component" :key="pageKey"
      /></RouterView>
    </main>
    <nav v-if="!view.meta.focused" class="bottom-nav" aria-label="移动导航">
      <RouterLink
        v-for="nav in items"
        :key="nav.path"
        :to="nav.path"
        :class="{
          selected: selected(nav.path) || (nav.path === '/home/discover' && homeActive),
          newpost: nav.path === '/record',
        }"
      >
        <span
          ><component :is="nav.path === '/record' ? Plus : nav.icon" :size="nav.path === '/record' ? 27 : 23"
        /></span>
        {{ nav.path === '/home/discover' ? '首页' : nav.name }}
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
