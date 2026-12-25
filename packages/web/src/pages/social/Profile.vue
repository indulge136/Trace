<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Ban, MessageSquare, UserMinus, UserPlus } from 'lucide-vue-next'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import type { FeedRecord, User } from '@/types'
import Avatar from '@/components/Avatar.vue'
import RecordCard from '@/components/RecordCard.vue'
import ReportButton from '@/components/ReportButton.vue'
import ContactButton from '@/components/ContactButton.vue'
import Panel from './Panel.vue'
import { useAction } from './common'

type Profile = User & {
  is_friend?: boolean
  friend_request?: { incoming: boolean }
  conversation_id?: string
  mates: { id: string; body: string; title?: string }[]
}
const app = useApp()
const route = useRoute()
const router = useRouter()
const user = ref<Profile>()
const records = ref<FeedRecord[]>([])
const tab = ref('records')
const cursor = ref<string | null>(null)
const { busy, error, run } = useAction()
let sequence = 0
async function fetchRecords(id: string, key: number, extra = false) {
  const query = new URLSearchParams({ scope: 'public', author_id: id })
  if (extra && cursor.value) query.set('cursor', cursor.value)
  const result = await api('/records?' + query)
  if (key !== sequence) return
  records.value = extra ? [...records.value, ...result.items] : result.items
  cursor.value = result.next_cursor
}
async function refresh() {
  const id = String(route.params.id)
  const key = ++sequence
  user.value = undefined
  records.value = []
  error.value = ''
  try {
    const data = await api<Profile>('/users/' + id)
    if (key !== sequence) return
    user.value = data
    await fetchRecords(id, key)
  } catch (e) {
    if (key === sequence) error.value = (e as Error).message
  }
}
watch([() => route.params.id, () => app.me?.id], refresh, { immediate: true })
async function toggleFriend(person: Profile) {
  if (!app.requireLogin()) return
  if (person.friend_request) {
    await router.push('/inbox?tab=requests')
    return
  }
  if (person.is_friend && !(await app.confirm('解除好友将同时收回双方过去的指定分享。继续吗？'))) return
  run(async () => {
    if (person.is_friend) await api('/friends/' + person.id, { method: 'DELETE' })
    else await post('/friend-requests', { target_user_id: person.id })
    app.toast(person.is_friend ? '已解除好友' : '已发出好友申请')
    await refresh()
  })
}
async function block(person: Profile) {
  if (!app.requireLogin() || !(await app.confirm('屏蔽后会解除好友、收回分享并结束私聊。确定屏蔽吗？')))
    return
  run(async () => {
    await post('/blocks/' + person.id, {}, 'PUT')
    app.toast('已屏蔽')
    await router.replace('/me/friends')
  })
}
</script>
<template>
  <Panel title="个人资料" back="/home/discover" guest :error="error">
    <div v-if="user" class="soc-stack">
      <section class="soc-card soc-stack">
        <div class="soc-row">
          <Avatar :user="user" :size="68" />
          <div class="soc-grow">
            <h2>{{ user.display_name }}</h2>
            <p class="soc-muted">@{{ user.handle }}</p>
          </div>
          <template v-if="app.me?.id !== user.id"
            ><ReportButton kind="user" :id="user.id" /><button
              class="soc-icon"
              title="屏蔽"
              aria-label="屏蔽"
              @click="block(user)"
            >
              <Ban /></button
          ></template>
        </div>
        <p v-if="user.bio" class="soc-long">{{ user.bio }}</p>
        <div v-if="user.interests?.length" class="soc-flex">
          <span class="soc-tag" v-for="name in user.interests" :key="name">{{ name }}</span>
        </div>
        <RouterLink v-if="app.me?.id === user.id" to="/me/settings" class="soc-btn">编辑资料</RouterLink>
        <div v-else class="soc-flex">
          <button class="soc-btn" :disabled="busy" @click="toggleFriend(user)">
            <UserMinus v-if="user.is_friend" /><UserPlus v-else />
            {{
              user.is_friend
                ? '解除好友'
                : user.friend_request
                  ? user.friend_request.incoming
                    ? '处理申请'
                    : '已申请'
                  : '加好友'
            }}
          </button>
          <RouterLink v-if="user.is_friend" class="soc-btn ghost" :to="'/day/' + user.id"
            >分享给我的足迹</RouterLink
          >
          <RouterLink
            v-if="user.conversation_id"
            class="soc-btn primary"
            :to="'/conversations/' + user.conversation_id"
            ><MessageSquare />发消息</RouterLink
          >
          <ContactButton v-else :user="user" />
        </div>
      </section>
      <div>
        <nav class="soc-tabs">
          <button :aria-current="tab === 'records' ? 'page' : undefined" @click="tab = 'records'">
            公开足迹</button
          ><button :aria-current="tab === 'mates' ? 'page' : undefined" @click="tab = 'mates'">
            正在找搭子
          </button>
        </nav>
        <div v-if="tab === 'records'" class="soc-stack">
          <RecordCard v-for="r in records" :key="r.id" :record="r" />
          <p v-if="!records.length" class="soc-blank">还没有公开足迹</p>
          <button
            v-if="cursor"
            class="soc-btn"
            :disabled="busy"
            @click="run(() => fetchRecords(String(route.params.id), sequence, true))"
          >
            加载更多
          </button>
        </div>
        <div v-else class="soc-stack">
          <RouterLink
            v-for="mate in user.mates"
            :key="mate.id"
            class="soc-row soc-card"
            :to="'/mates/' + mate.id"
            ><span class="soc-grow">{{ mate.title || mate.body }}</span></RouterLink
          >
          <p v-if="!user.mates?.length" class="soc-blank">暂时没有招募中的搭子帖</p>
        </div>
      </div>
    </div>
  </Panel>
</template>
