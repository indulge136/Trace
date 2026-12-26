<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Bell, CheckCheck, MessagesSquare, Settings, UserRoundPlus } from 'lucide-vue-next'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import type { User } from '@/types'
import Avatar from '@/components/Avatar.vue'
import Panel from './Panel.vue'
import { allRows, change, dateTime, notificationKinds, useAction, type Chat } from './common'

type Notice = {
  id: string
  actor: User
  kind: string
  text: string
  path: string
  created_at: string
  read_at?: string
}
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
const category = ref('')
const notices = ref<Notice[]>([])
const chats = ref<Chat[]>([])
const requests = ref<(Offer & { kind: string })[]>([])
const cursor = ref<string | null>(null)
const unread = ref(0)
let seq = 0
async function load(more = false) {
  if (!app.me) return
  const request = ++seq
  if (tab.value === 'alerts') {
    const query = new URLSearchParams()
    if (category.value) query.set('kind', category.value)
    if (more && cursor.value) query.set('cursor', cursor.value)
    const result = await api('/notifications?' + query)
    if (request !== seq) return
    notices.value = more ? [...notices.value, ...result.items] : result.items
    cursor.value = result.next_cursor
    unread.value = result.unread_count
    if (!category.value) app.unread = result.unread_count
  } else if (tab.value === 'chats') {
    const list = await allRows<Chat>('/conversations')
    if (request === seq) chats.value = list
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
}
watch(
  [tab, category, () => app.me?.id],
  () => {
    notices.value = []
    requests.value = []
    chats.value = []
    cursor.value = null
    seq++
    load().catch((e) => {
      error.value = e.message
    })
  },
  { immediate: true },
)
function mark(notice?: Notice) {
  run(async () => {
    const result = await post(
      '/notifications/read',
      { ids: notice ? [notice.id] : undefined, kind: category.value || null },
      'PUT',
    )
    app.unread = result.unread_count
    if (notice) await router.push(notice.path)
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
  if (!document.hidden && !busy.value && notices.value.length <= 20)
    load().catch((e) => {
      error.value = e.message
    })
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
    <section v-if="tab === 'alerts'" class="soc-stack">
      <div class="soc-row">
        <select v-model="category" class="soc-field soc-grow" aria-label="通知类型">
          <option value="">全部通知</option>
          <option v-for="(name, k) in notificationKinds" :key="k" :value="k">{{ name }}</option>
        </select>
        <button class="soc-btn" :disabled="busy || !unread" @click="mark()"><CheckCheck />全部已读</button>
      </div>
      <div v-if="!notices.length" class="soc-card soc-blank">
        <Bell />
        <p>暂时没有新通知</p>
      </div>
      <div v-else class="soc-card soc-list">
        <button v-for="row in notices" :key="row.id" class="soc-row notice-row" @click="mark(row)">
          <span class="sender">
            <Avatar v-if="row.actor" :user="row.actor" :size="44" />
            <Bell v-else class="system" :size="44" />
            <span v-if="!row.read_at" class="unread" role="img" aria-label="未读" />
          </span>
          <div class="soc-grow">
            <div class="summary">
              <h3 class="soc-ell">{{ row.actor?.display_name || '系统通知' }}</h3>
              <time :datetime="row.created_at">{{ dateTime(row.created_at) }}</time>
            </div>
            <p>{{ row.text }}</p>
          </div>
        </button>
      </div>
      <button v-if="cursor" class="soc-btn" @click="run(() => load(true))">更多通知</button>
    </section>
    <section v-else-if="tab === 'requests'" class="soc-stack">
      <div v-if="!requests.length" class="soc-card soc-blank">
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
      <div v-if="!chats.length" class="soc-blank">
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
.notice-row {
  cursor: pointer;
  align-items: flex-start;
  color: inherit;
  background: none;
  width: 100%;
  text-align: left;
  border: none;
  border-radius: 0;
  font: inherit;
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
.notice-row p {
  color: var(--muted);
  font-size: 14px;
}
.sender {
  position: relative;
  display: flex;
}
.system {
  border-radius: 50%;
  padding: 11px;
  background: var(--soft);
  color: var(--brand);
}
.unread {
  position: absolute;
  right: -1px;
  top: -1px;
  width: 13px;
  height: 13px;
  border: 2px solid var(--surface);
  border-radius: 50%;
  background: var(--accent);
}
.notice-row:has(.unread) p {
  color: var(--ink);
}
@media (hover: hover) {
  .notice-row:hover h3 {
    color: var(--brand);
  }
}
</style>
