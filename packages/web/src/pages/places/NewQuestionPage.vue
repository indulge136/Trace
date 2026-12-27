<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { CircleHelp } from 'lucide-vue-next'
import { api, requestKey } from '@/api/client'
import { useApp } from '@/store'
import type { Page, Place, Topic } from '@/types'
import PlacePicker from '@/components/PlacePicker.vue'
import PhotoInput from '@/components/PhotoInput.vue'
import TopicInput from '@/components/TopicInput.vue'
import { type Question, topicRefs, localInput } from './shared'

const route = useRoute()
const router = useRouter()
const app = useApp()
const place = ref<Place | null>(null)
const body = ref(route.query.q?.toString() || '')
const topics = ref<Topic[]>([])
const photos = ref<string[]>([])
const due = ref('')
const busy = ref(false)
const uploading = ref(false)
const duplicates = ref<Question[]>([])
const error = ref('')
let lastPayload = ''
let key = requestKey()

onMounted(async () => {
  if (!app.requireLogin()) return
  if (!route.query.node_id) return
  try {
    const target = await api<Place>('/places/' + encodeURIComponent(String(route.query.node_id)))
    if (target.scope === 'public' && !place.value) place.value = target
  } catch (e) {
    error.value = (e as Error).message
  }
})

watch([place, body], ([node, text], _, cleanup) => {
  duplicates.value = []
  if (!node || text.trim().length < 2) return
  let current = true
  const timer = setTimeout(async () => {
    try {
      const params = new URLSearchParams({ q: text.trim(), node_id: node.id, limit: '3' })
      const data = await api<Page<Question>>('/questions?' + params)
      if (current) duplicates.value = data.items
    } catch {
      /* 相关问题为可选提示。 */
    }
  }, 320)
  cleanup(() => {
    clearTimeout(timer)
    current = false
  })
})

async function submit() {
  if (!app.requireLogin() || busy.value || uploading.value || !place.value || !body.value.trim()) return
  const payload = JSON.stringify({
    node_id: place.value.id,
    body: body.value.trim(),
    media_ids: photos.value,
    topics: topicRefs(topics.value),
    due_at: due.value ? new Date(due.value).toISOString() : null,
  })
  if (payload !== lastPayload) {
    key = requestKey()
    lastPayload = payload
  }
  busy.value = true
  error.value = ''
  try {
    const q = await api<Question>('/questions', {
      method: 'POST',
      headers: { 'Idempotency-Key': key },
      body: payload,
    })
    app.toast('问题已发布', 'success')
    router.replace('/questions/' + q.id)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="page stack">
    <header class="page-title mobile-toolbar">
      <h1>提个问题</h1>
      <RouterLink to="/me/questions" class="btn sm">我的问答</RouterLink>
    </header>
    <div class="card stack ask">
      <div class="field">
        想了解哪里？<PlacePicker v-model="place" public-only placeholder="搜地点、区域或城市" />
      </div>
      <label class="field"
        >你的问题<textarea
          v-model="body"
          rows="4"
          placeholder="写下你想了解的具体情况…"
          maxlength="2000"
          required
        />
      </label>
      <div v-if="duplicates.length" class="related">
        <span class="row small muted"><CircleHelp :size="16" />有人问过相似的问题</span>
        <RouterLink v-for="q in duplicates" :key="q.id" :to="'/questions/' + q.id" target="_blank"
          >{{ q.body }} · {{ q.answer_count }} 条回答</RouterLink
        >
      </div>
      <PhotoInput v-model="photos" @busy="uploading = $event" />
      <div class="field">相关主题（选填）<TopicInput v-model="topics" /></div>
      <label class="field"
        >希望在此之前收到回答（选填）<input
          type="datetime-local"
          v-model="due"
          :min="localInput(new Date().toISOString())"
      /></label>
      <span v-if="error" class="error" role="alert">{{ error }}</span>
      <button class="btn primary" :disabled="busy || uploading || !place || !body.trim()" @click="submit">
        {{ busy ? '发布中…' : '公开提问' }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.ask {
  background: linear-gradient(170deg, var(--soft), white 24%);
}
.ask .field {
  font-weight: 600;
}
.ask :is(input, textarea) {
  font-weight: 400;
}
.ask textarea {
  font-size: 16px;
}
.related {
  display: grid;
  gap: 8px;
  background: var(--soft);
  border-radius: 12px;
  padding: 14px;
  overflow-wrap: anywhere;
  font-size: 14px;
}
.related a {
  color: var(--brand);
}
</style>
