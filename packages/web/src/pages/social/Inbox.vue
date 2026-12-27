<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Bell, CheckCheck, MessagesSquare, Settings, UserRoundPlus } from 'lucide-vue-next'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import type { User } from '@/types'
import Avatar from '@/components/Avatar.vue'
import Panel from './Panel.vue'
import NoticeFeed, { type Notice } from './NoticeFeed.vue'
import { allRows, change, dateTime, notificationKinds, useAction, type Chat } from './common'

type Offer = {
  id: string
  user: User
  note: string
  post_id?: string
  incoming: boolean
  created_at: string
  version: number
}
const app = useApp()
const route = useRoute()
const router = useRouter()
const { busy, error, run } = useAction()
const tabs = {
  alerts: { title: '通知', icon: Bell },
  requests: { title: '申请', icon: UserRoundPlus },
  chats: { title: '私信', icon: MessagesSquare },
}
const tab = computed(() =>
  Object.hasOwn(tabs, String(route.query.tab)) ? String(route.query.tab) : 'alerts',
)
const category = computed(() =>
  Object.hasOwn(notificationKinds, String(route.query.kind)) ? String(route.query.kind) : '',
)
const onlyUnread = computed(() => route.query.unread === '1')
function filter(kind: string, unread: boolean) {
  router.replace({ path: '/inbox', query: { kind: kind || undefined, unread: unread ? '1' : undefined } })
}
const loading = ref(false)
const notices = ref<Notice[]>([])
const chats = ref<Chat[]>([])
const requests = ref<(Offer & { kind: string })[]>([])
const cursor = ref<string | null>(null)
const unread = ref(0)
let seq = 0
async function load(more = false) {
  if (!app.me) return
  const request = ++seq
  loading.value = true
  try {
    if (tab.value === 'alerts') {
      const query = new URLSearchParams()
      if (category.value) query.set('kind', category.value)
      if (onlyUnread.value) query.set('only_unread', 'true')
      if (more && cursor.value) query.set('cursor', cursor.value)
      const result = await api('/notifications?' + query)
      if (request !== seq) return
      notices.value = more ? [...notices.value, ...result.items] : result.items
      cursor.value = result.next_cursor
      unread.value = result.unread_count
      if (!category.value) app.unread = result.unread_count
    } else if (tab.value === 'chats') {
      const list = await allRows<Chat>('/conversations')
      if (request !== seq) return
      chats.value = list
    } else {
      const [contacts, friends] = await Promise.all([
        allRows<Offer>('/contact-requests'),
        allRows<Offer>('/friend-requests'),
      ])
      if (request !== seq) return
      requests.value = [
        ...contacts.map((r) => ({ ...r, kind: 'contact' })),
        ...friends.map((r) => ({ ...r, kind: 'friend' })),
      ].sort((a, b) => Number(b.incoming) - Number(a.incoming) || b.created_at.localeCompare(a.created_at))
    }
    error.value = ''
  } catch (e) {
    if (request === seq) error.value = (e as Error).message
  } finally {
    if (request === seq) loading.value = false
  }
}
watch(
  [tab, category, onlyUnread, () => app.me?.id],
  () => {
    notices.value = []
    requests.value = []
    chats.value = []
    cursor.value = null
    unread.value = 0
    error.value = ''
    seq++
    load()
  },
  { immediate: true },
)
function mark(rows?: Notice[]) {
  run(async () => {
    const previous = route.fullPath
    const ids = rows?.filter((n) => !n.read_at).map((n) => n.id)
    if (!ids || ids.length) {
      const result = await post('/notifications/read', { ids, kind: category.value || null }, 'PUT')
      app.unread = result.unread_count
    }
    if (route.fullPath !== previous) return
    if (rows) await router.push(rows[0].path)
    else await load()
  })
}
function decide(item: Offer & { kind: string }, status: string) {
  run(async () => {
    const result = await change(
      '/' + item.kind + '-requests/' + item.id + '/status',
      { status },
      item.version,
    )
    await app.refresh()
    if (result.conversation_id) await router.push('/conversations/' + result.conversation_id)
    else {
      await load()
      app.toast(status === 'accepted' ? '已成为好友' : '申请已处理')
    }
  })
}
function refresh() {
  if (!document.hidden && !busy.value && !loading.value && notices.value.length <= 20) load()
}
let timer: number
onMounted(() => {
  timer = window.setInterval(refresh, 15000)
  window.addEventListener('focus', refresh)
})
onUnmounted(() => {
  seq++
  window.clearInterval(timer)
  window.removeEventListener('focus', refresh)
})
</script>
<template>
  <Panel title="消息" :error="error">
    <template #actions
      ><RouterLink to="/me/settings?tab=alerts" class="soc-icon" aria-label="通知设置"
        ><Settings /></RouterLink
    ></template>
    <nav class="soc-tabs" aria-label="消息分类">
      <RouterLink
        v-for="(item, k) in tabs"
        :key="k"
        :to="{ path: '/inbox', query: { tab: k } }"
        :aria-current-value="k === tab ? 'page' : 'false'"
      >
        <component :is="item.icon" :size="17" aria-hidden="true" />
        {{ item.title }}
        <span v-if="k === 'alerts' && app.unread" class="soc-count">{{ app.unread }}</span>
      </RouterLink>
    </nav>
    <section v-if="tab === 'alerts'" class="soc-stack alerts" :aria-busy="loading">
      <div class="alert-tools">
        <select
          :value="category"
          class="soc-field"
          aria-label="通知类型"
          :disabled="busy"
          @change="filter(($event.target as HTMLSelectElement).value, onlyUnread)"
        >
          <option value="">全部通知</option>
          <option v-for="(name, k) in notificationKinds" :key="k" :value="k">{{ name }}</option>
        </select>
        <button
          type="button"
          class="soc-tag"
          :aria-pressed="onlyUnread"
          :disabled="busy"
          @click="filter(category, !onlyUnread)"
        >
          只看未读
        </button>
        <button type="button" class="soc-btn mark-all" :disabled="busy || !unread" @click="mark()">
          <CheckCheck />{{ category ? '本类已读' : '全部已读' }}
        </button>
      </div>
      <p v-if="loading && !notices.length" role="status" class="soc-muted">正在读取通知…</p>
      <div v-else-if="!notices.length && !error" class="soc-card soc-blank">
        <Bell />
        <p>{{ onlyUnread ? '没有未读通知' : '暂时没有新通知' }}</p>
        <button v-if="category || onlyUnread" class="soc-btn" @click="filter('', false)">查看全部通知</button>
      </div>
      <NoticeFeed v-else :items="notices" :busy="busy" @open="mark" />
      <button v-if="cursor" :disabled="busy || loading" class="soc-btn" @click="load(true)">更多通知</button>
      <button v-if="error" class="soc-btn" :disabled="loading" @click="load()">重试</button>
    </section>
    <p v-else-if="loading && !requests.length && !chats.length" role="status" class="soc-muted">
      正在读取消息…
    </p>
    <section v-else-if="tab === 'requests'" class="soc-stack">
      <div v-if="!requests.length && !loading && !error" class="soc-card soc-blank">
        <UserRoundPlus />
        <p>没有待处理的好友或联系申请</p>
        <RouterLink class="soc-btn" to="/me/friends">查看好友</RouterLink>
      </div>
      <article v-for="item in requests" :key="item.id" class="soc-card soc-stack">
        <RouterLink class="soc-row" :to="'/users/' + item.user.id"
          ><Avatar :user="item.user" />
          <div class="soc-grow">
            <h3>{{ item.user.display_name }}</h3>
            <p class="soc-muted">
              {{ item.incoming ? '收到' : '发出' }}的{{ item.kind === 'friend' ? '好友' : '联系' }}申请 ·
              {{ dateTime(item.created_at) }}
            </p>
          </div>
        </RouterLink>
        <p v-if="item.note" class="soc-long">{{ item.note }}</p>
        <div class="soc-flex">
          <RouterLink v-if="item.post_id" class="soc-btn ghost" :to="'/mates/' + item.post_id"
            >来源帖子</RouterLink
          >
          <template v-if="item.incoming">
            <button class="soc-btn primary" :disabled="busy" @click="decide(item, 'accepted')">
              {{ item.kind === 'friend' ? '同意加好友' : '同意并聊天' }}
            </button>
            <button class="soc-btn ghost" :disabled="busy" @click="decide(item, 'declined')">婉拒</button>
          </template>
          <button v-else class="soc-btn" :disabled="busy" @click="decide(item, 'cancelled')">撤回申请</button>
        </div>
      </article>
    </section>
    <section v-else class="soc-card soc-list">
      <div v-if="!chats.length && !loading && !error" class="soc-blank">
        <MessagesSquare />
        <p>双方同意联系后，就能在这里聊天。</p>
        <RouterLink class="soc-btn" to="/mates">去找饭搭子</RouterLink>
      </div>
      <RouterLink v-for="chat in chats" :key="chat.id" class="soc-row" :to="'/conversations/' + chat.id">
        <Avatar :user="chat.user" :size="46" />
        <div class="soc-grow">
          <div class="summary">
            <h3 class="soc-ell">{{ chat.user.display_name }}</h3>
            <time :datetime="chat.latest?.created_at || chat.created_at">{{
              dateTime(chat.latest?.created_at || chat.created_at)
            }}</time>
          </div>
          <div class="summary">
            <p class="soc-ell soc-muted">
              {{ chat.status === 'ended' ? '[已结束] ' : '' }}{{ chat.latest?.body || '可以开始聊天了' }}
            </p>
            <span v-if="chat.unread_count" class="soc-count">{{ chat.unread_count }}</span>
          </div>
        </div>
      </RouterLink>
    </section>
  </Panel>
</template>
<style scoped>
.alert-tools {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  gap: 8px;
  align-items: center;
}
.alert-tools .soc-field {
  font-size: 14px;
  border-radius: 22px;
  min-height: 42px;
}
.mark-all {
  background: transparent;
  padding-inline: 5px;
  font-size: 13px;
  gap: 3px;
}
.alert-tools .soc-tag[aria-pressed='false'] {
  color: var(--muted);
  background: var(--surface);
  border-color: var(--line);
}
@media (max-width: 380px) {
  .alert-tools {
    gap: 5px;
  }
  .alert-tools .soc-tag {
    padding-inline: 8px;
    font-size: 12px;
  }
  .alert-tools .soc-field {
    font-size: 13px;
    padding-inline: 9px 3px;
  }
  .mark-all {
    font-size: 12px;
    padding-inline: 2px;
  }
}
.summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.summary time {
  font-size: 12px;
  color: var(--muted);
  flex: none;
  font-variant-numeric: tabular-nums;
}
</style>
