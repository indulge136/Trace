<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Send } from 'lucide-vue-next'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import Avatar from '@/components/Avatar.vue'
import Panel from './Panel.vue'
import ReportButton from '@/components/ReportButton.vue'
import { change, dateTime, useAction, type Message, type Chat } from './common'
const app = useApp()
const route = useRoute()
const chat = ref<Chat>()
const list = ref<Message[]>([])
const cursor = ref<string | null>(null)
const input = ref('')
const viewport = ref<HTMLElement>()
const { run, busy, error } = useAction()
const path = computed(() => '/conversations/' + String(route.params.id))
let seq = 0
let timer: number
async function load(earlier = false, follow = false) {
  if (!app.me) return
  const current = ++seq
  const url = path.value
  const el = viewport.value
  const prevHeight = el?.scrollHeight || 0
  const atBottom = !el || el.scrollHeight - el.scrollTop - el.clientHeight < 60
  const data = await api(url + '/messages' + (earlier && cursor.value ? '?cursor=' + cursor.value : ''))
  if (current !== seq) return
  const first = !chat.value
  chat.value = data.conversation
  if (earlier || first || list.value.length <= 40) cursor.value = data.next_cursor
  const items: Message[] = data.items
  if (earlier) list.value = [...items, ...list.value]
  else {
    const idx = list.value.findIndex((m) => m.id === items[0]?.id)
    list.value = idx > 0 && list.value.length > 40 ? [...list.value.slice(0, idx), ...items] : items
  }
  if (data.conversation.unread_count && !document.hidden) {
    await post(
      url + '/read',
      { ids: list.value.filter((m) => m.sender_id !== app.me?.id && !m.read_at).map((m) => m.id) },
      'PUT',
    )
    await app.refresh()
  }
  await nextTick()
  if (!viewport.value || current !== seq) return
  if (earlier) viewport.value.scrollTop += viewport.value.scrollHeight - prevHeight
  else if (first || atBottom || follow) viewport.value.scrollTop = viewport.value.scrollHeight
}
function refresh() {
  if (!busy.value && !document.hidden)
    load().catch((e) => {
      if (e.status === 404) {
        list.value = []
        chat.value = undefined
      }
      error.value = e.message
    })
}
watch(
  [path, () => app.me?.id],
  () => {
    seq++
    list.value = []
    input.value = ''
    chat.value = undefined
    cursor.value = null
    refresh()
  },
  { immediate: true },
)
onMounted(() => {
  timer = window.setInterval(refresh, 4000)
  window.addEventListener('focus', refresh)
})
onUnmounted(() => {
  seq++
  window.clearInterval(timer)
  window.removeEventListener('focus', refresh)
})
function send() {
  const body = input.value.trim()
  if (!body) return
  run(async () => {
    await post(path.value + '/messages', { body })
    if (body === input.value.trim()) input.value = ''
    await load(false, true)
  })
}
async function close() {
  if (!(await app.confirm('结束本次会话？以后联系需要重新取得对方同意。'))) return
  run(async () => {
    await change(path.value + '/status', { status: 'ended' }, chat.value?.version)
    await load()
  })
}
</script>
<template>
  <Panel :title="chat?.user.display_name || '私信'" back="/inbox?tab=chats" :error="error">
    <template #actions
      ><button v-if="chat?.status === 'active'" class="soc-btn ghost" @click="close">
        结束会话
      </button></template
    >
    <section class="soc-card chat" v-if="chat">
      <div class="history" ref="viewport" aria-live="polite">
        <button v-if="cursor" class="soc-btn more" :disabled="busy" @click="run(() => load(true))">
          查看更早消息
        </button>
        <p v-if="!list.length" class="soc-blank">和 {{ chat.user.display_name }} 打个招呼吧</p>
        <div v-for="m in list" :key="m.id" class="line" :class="{ mine: m.sender_id === app.me?.id }">
          <RouterLink v-if="m.sender_id !== app.me?.id" :to="'/users/' + chat.user.id"
            ><Avatar :user="chat.user" :size="36"
          /></RouterLink>
          <div class="bubble">
            <p class="soc-long">{{ m.body }}</p>
            <time>{{ dateTime(m.created_at) }}</time>
          </div>
          <ReportButton v-if="m.sender_id !== app.me?.id" kind="message" :id="m.id" />
        </div>
      </div>
      <form v-if="chat.status === 'active'" class="soc-row composer" @submit.prevent="send">
        <textarea
          class="soc-field soc-grow"
          rows="2"
          v-model="input"
          maxlength="2000"
          placeholder="输入消息"
          aria-label="输入消息"
          @keydown.ctrl.enter.prevent="send"
        />
        <button class="soc-btn primary" :disabled="!input.trim() || busy"><Send />发送</button>
      </form>
      <p v-else class="soc-muted composer">会话已经结束</p>
    </section>
  </Panel>
</template>
<style scoped>
.chat {
  display: flex;
  flex-direction: column;
  height: clamp(292px, calc(100dvh - 130px), 780px);
  padding: 0;
  overflow: hidden;
}
.history {
  overflow-y: auto;
  flex: 1;
  padding: clamp(12px, 3vw, 22px);
  background: radial-gradient(#16593214 1px, transparent 1px) 0 0 / 16px 16px #f0f7ef;
  overscroll-behavior: contain;
}
.line {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 16px;
}
.line.mine {
  justify-content: flex-end;
}
.bubble {
  max-width: 75%;
  min-width: 0;
}
.bubble p {
  background: var(--surface);
  box-shadow: 0 2px 6px #2038230d;
  border-radius: 4px 20px 20px;
  padding: 10px 14px;
}
.mine .bubble p {
  color: white;
  background: var(--brand);
  border-radius: 20px 4px 20px 20px;
}
.bubble time {
  display: block;
  margin: 4px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: #52695b;
}
.mine time {
  text-align: right;
}
.more {
  margin: 0 auto 16px;
}
.composer {
  border-top: 1px solid var(--line);
  padding: 14px;
}
.composer textarea {
  max-height: 30dvh;
}
@media (max-width: 899px) {
  .chat {
    height: max(232px, calc(100dvh - var(--mobile-top) - 32px - env(safe-area-inset-bottom)));
  }
  .soc-view:has(.chat) {
    padding-block: 16px;
  }
  .composer {
    padding: 10px;
  }
}
</style>
