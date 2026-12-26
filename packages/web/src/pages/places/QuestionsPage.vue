<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Plus, ThumbsUp } from 'lucide-vue-next'
import { api } from '@/api/client'
import { useApp } from '@/store'
import type { Page } from '@/types'
import type { Question } from './shared'
import QuestionCard from './QuestionCard.vue'

const app = useApp()
const route = useRoute()
const router = useRouter()
const tabs = [
  { key: 'asked', name: '我问的', hint: '在想了解的地方提一个问题' },
  { key: 'answered', name: '我答的', hint: '还没有回答过问题' },
  { key: 'following', name: '关注地点', hint: '在地点详情里关注新问题，回到这里就能看到' },
  { key: 'relevant', name: '去过的地点', hint: '最近 30 天公开记录过的地点暂无新问题' },
  { key: 'waiting', name: '待回答', hint: '暂时没有待回答的问题' },
]
const current = computed(() => tabs.find((tab) => tab.key === route.query.scope) || tabs[0])
const items = ref<Question[]>([])
const next = ref<string | null>(null)
const busy = ref(false)
const helpfulCount = ref(0)
const error = ref('')
let seq = 0
async function load(more = false) {
  if (!app.requireLogin()) return
  const n = ++seq
  busy.value = true
  error.value = ''
  if (!more) {
    items.value = []
    next.value = null
    helpfulCount.value = 0
  }
  const params = new URLSearchParams({ scope: current.value.key })
  if (next.value) params.set('cursor', next.value)
  try {
    const data = await api<Page<Question> & { helpful_count?: number }>('/questions?' + params)
    if (seq !== n) return
    items.value.push(...data.items)
    next.value = data.next_cursor
    helpfulCount.value = data.helpful_count || 0
  } catch (e) {
    if (seq === n) error.value = (e as Error).message
  } finally {
    if (seq === n) busy.value = false
  }
}
watch([current, () => app.me?.id], () => load(), { immediate: true })
</script>

<template>
  <section class="page stack">
    <header class="page-title mobile-toolbar">
      <h1>我的问答</h1>
      <RouterLink class="btn primary" to="/questions/new"><Plus :size="17" />提问</RouterLink>
    </header>
    <nav class="row wrap">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        class="chip"
        :class="{ active: current.key === tab.key }"
        @click="router.replace({ query: { scope: tab.key } })"
      >
        {{ tab.name }}
      </button>
    </nav>
    <div v-if="current.key === 'answered'" class="row card">
      <ThumbsUp :size="18" />获得 {{ helpfulCount }} 次「有帮助」
    </div>
    <QuestionCard v-for="q in items" :key="q.id" :question="q" />
    <div v-if="busy" class="empty" role="status">正在加载…</div>
    <div v-else-if="error" class="empty">
      <p>{{ error }}</p>
      <button class="btn" @click="load()">重试</button>
    </div>
    <button v-else-if="next" class="btn" @click="load(true)">加载更多</button>
    <div v-else-if="!items.length" class="card empty">
      <p>{{ current.hint }}</p>
      <RouterLink to="/home/discover" class="btn">看看有哪些地点</RouterLink>
    </div>
  </section>
</template>
