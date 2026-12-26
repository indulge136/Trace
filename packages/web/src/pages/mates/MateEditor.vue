<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ChevronUp, Globe2, MapPin, Users, X } from 'lucide-vue-next'
import { api, requestKey } from '@/api/client'
import type { FeedRecord, Place, Topic } from '@/types'
import { useApp } from '@/store'
import { useExpiry } from '../records/expiry'
import PlacePicker from '@/components/PlacePicker.vue'
import TopicInput from '@/components/TopicInput.vue'
import AvailabilityPicker from './AvailabilityPicker.vue'
import IntentButton from './IntentButton.vue'
import { instant, localInput, localZone, modeLabel, readWindowsParam, topicInput } from './mates'
import type { Availability, MatePost, MateTemplate, Mode, ParsedIntent } from './mates'

const route = useRoute()
const router = useRouter()
const app = useApp()
const id = String(route.params.id || '')
const modes: Mode[] = ['either', 'online', 'offline']
const title = ref('')
const body = ref('')
const mode = ref<Mode>('either')
const topics = ref<Topic[]>([])
const preferences = ref<Topic[]>([])
const place = ref<Place | null>(null)
const source = ref<FeedRecord | null>(null)
const windows = ref<Availability[]>([])
const peopleMin = ref<number | ''>('')
const peopleMax = ref<number | ''>('')
const deadline = ref('')
const original = ref<MatePost>()
const templates = ref<MateTemplate[]>([])
const timePicker = ref<InstanceType<typeof AvailabilityPicker>>()
const busy = ref(false)
const loading = ref(true)
const error = ref('')
const failed = ref(false)
const initial = ref('')
const snapshot = computed(() =>
  JSON.stringify([
    title.value,
    body.value,
    topics.value,
    preferences.value,
    mode.value,
    windows.value,
    peopleMin.value,
    peopleMax.value,
    deadline.value,
    place.value?.id,
    source.value?.id,
  ]),
)
const parentLabel = computed(() => place.value?.path?.at(-2)?.name || '上级区域')
useExpiry(
  () => (source.value ? [source.value] : []),
  () => {
    const pristine = initial.value === snapshot.value
    source.value = null
    if (pristine) initial.value = snapshot.value
  },
)
let submitted = false
let lastBody = ''
let key = requestKey()

function selectMode(value: Mode) {
  mode.value = value
  if (value === 'online') selectPlace(null)
}
function selectPlace(value: Place | null) {
  place.value = value
  if (source.value?.place?.id !== value?.id) source.value = null
  if (!value) source.value = null
}
function applyIntent(intent: ParsedIntent, text: string) {
  if (!body.value.trim()) body.value = text
  if (intent.mode) selectMode(intent.mode)
  if (intent.node) {
    if (!intent.mode) selectMode('offline')
    selectPlace(intent.node)
  }
  if (intent.topics.length) topics.value = intent.topics
  if (intent.windows.length) windows.value = intent.windows
}
async function broaden() {
  if (!place.value?.parent_id) return
  try {
    selectPlace(await api<Place>('/places/' + place.value.parent_id))
  } catch (e) {
    app.toast((e as Error).message, 'error')
  }
}
function names(raw: unknown) {
  return (Array.isArray(raw) ? raw : [raw]).filter(Boolean).map((value) => ({ name: String(value) }))
}
async function load() {
  if (!app.requireLogin()) return
  loading.value = true
  failed.value = false
  error.value = ''
  try {
    if (id) {
      const item = await api<MatePost>('/mates/' + id)
      if (!item.can_manage) throw new Error('只有发布者可以编辑这条帖子')
      original.value = item
      title.value = item.title || ''
      body.value = item.body
      mode.value = item.mode
      topics.value = item.topics
      preferences.value = item.preferences
      place.value = item.node
      source.value = item.source_record
      windows.value = item.windows
      peopleMin.value = item.people_min ?? ''
      peopleMax.value = item.people_max ?? ''
      deadline.value = item.expires_at ? localInput(item.expires_at) : ''
    } else {
      const q = route.query
      const placeId = q.source_record_id ? null : q.node_id
      mode.value = q.mode === 'online' || q.mode === 'offline' ? q.mode : placeId ? 'offline' : 'either'
      topics.value = names(q.topics || q.topic)
      preferences.value = names(q.preferences)
      windows.value = readWindowsParam(q.windows)
      if (mode.value !== 'online' && placeId)
        place.value = await api<Place>('/places/' + encodeURIComponent(String(placeId)))
      templates.value = (await api<{ items: MateTemplate[] }>('/mate-templates')).items
    }
    initial.value = snapshot.value
  } catch (e) {
    failed.value = true
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function useTemplate(item: MateTemplate) {
  if (body.value && !(await app.confirm('用这个模板替换正文、主题、偏好与参与方式？'))) return
  body.value = item.body
  selectMode(item.mode)
  topics.value = [...item.topics]
  preferences.value = [...item.preferences]
}
async function submit() {
  if (busy.value || !app.requireLogin()) return
  error.value = ''
  if (!body.value.trim()) {
    error.value = '请先写下你想一起做的事'
    return
  }
  if (timePicker.value && !timePicker.value.commit()) return
  if (peopleMin.value && peopleMax.value && peopleMin.value > peopleMax.value) {
    error.value = '人数下限不能超过上限'
    return
  }
  busy.value = true
  try {
    const previousDeadline = original.value?.expires_at
    const expiresAt =
      previousDeadline && localInput(previousDeadline) === deadline.value
        ? previousDeadline
        : deadline.value
          ? instant(deadline.value, localZone)
          : null
    const payload = JSON.stringify({
      body: body.value.trim(),
      title: title.value.trim() || null,
      mode: mode.value,
      topics: topicInput(topics.value),
      preferences: topicInput(preferences.value),
      node_id: place.value?.id || null,
      source_record_id: source.value?.id || null,
      windows: windows.value,
      people_min: peopleMin.value || null,
      people_max: peopleMax.value || null,
      expires_at: expiresAt,
    })
    if (payload !== lastBody) {
      key = requestKey()
      lastBody = payload
    }
    const headers: Record<string, string> = { 'Idempotency-Key': key }
    if (original.value) headers['If-Match'] = String(original.value.version)
    const saved = await api<MatePost>(id ? '/mates/' + id : '/mates', {
      method: id ? 'PATCH' : 'POST',
      headers,
      body: payload,
    })
    submitted = true
    app.toast(id ? '帖子已更新' : '搭子帖已发布', 'success')
    await router.replace('/mates/' + saved.id)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
function back() {
  if (history.state?.back) router.back()
  else router.push(id ? '/mates/' + id : '/mates')
}
onBeforeRouteLeave(() => {
  if (!submitted && initial.value && snapshot.value !== initial.value)
    return app.confirm('放弃这次编辑并离开？')
})
onMounted(load)
</script>

<template>
  <section class="page stack editor">
    <header class="page-title row">
      <button class="icon-btn" aria-label="返回" @click="back"><ArrowLeft :size="21" /></button>
      <h1>{{ id ? '编辑搭子帖' : '发布搭子帖' }}</h1>
    </header>
    <p v-if="loading" class="muted" role="status">正在准备…</p>
    <div v-else-if="failed" class="card stack">
      <p class="error" role="alert">{{ error }}</p>
      <button class="btn" @click="load">重试</button>
    </div>
    <form v-else class="stack" @submit.prevent="submit">
      <div class="card stack">
        <div class="row wrap templates" v-if="templates.length">
          <span class="small muted">套用模板</span>
          <button
            v-for="item in templates"
            :key="item.id"
            type="button"
            class="chip"
            @click="useTemplate(item)"
          >
            {{ item.name }}
          </button>
        </div>
        <label class="field">
          <span class="between"
            ><strong>想一起做什么？</strong><span class="muted small">{{ body.length }}/3000</span></span
          >
          <textarea
            v-model="body"
            rows="4"
            required
            maxlength="3000"
            placeholder="写下你想做的事，以及想找什么样的搭子"
          />
        </label>
        <div class="row"><IntentButton :text="body" editor @apply="applyIntent" /></div>
        <div class="field">主题 <TopicInput v-model="topics" placeholder="搜索或输入新主题，回车添加" /></div>
        <div class="field">
          偏好 <TopicInput v-model="preferences" placeholder="喜欢的氛围、节奏或相处方式" />
        </div>
      </div>
      <div class="card stack">
        <strong>参与方式</strong>
        <div class="row wrap choices">
          <button
            v-for="item in modes"
            :key="item"
            type="button"
            class="chip row"
            :class="{ active: mode === item }"
            :aria-pressed="mode === item"
            @click="selectMode(item)"
          >
            <Globe2 v-if="item === 'online'" :size="16" /><MapPin
              v-else-if="item === 'offline'"
              :size="16"
            /><Users v-else :size="16" />
            {{ modeLabel[item] }}
          </button>
        </div>
        <template v-if="mode !== 'online'">
          <div class="field">
            意向地点（选填）
            <PlacePicker
              :model-value="place"
              @update:model-value="selectPlace"
              public-only
              placeholder="城市、区域或具体地点，留空可协商"
            />
          </div>
          <button v-if="place?.parent_id" type="button" class="btn sm widen" @click="broaden">
            <ChevronUp :size="17" />扩大到{{ parentLabel }}
          </button>
          <div v-if="source" class="reference row">
            <span class="grow"
              >引用公开足迹 · {{ source.body || source.author.display_name + ' 的照片' }}</span
            >
            <button type="button" class="icon-btn" aria-label="移除引用" @click="source = null">
              <X :size="16" />
            </button>
          </div>
        </template>
        <AvailabilityPicker ref="timePicker" v-model="windows" :timezone="app.me?.timezone" />
      </div>
      <details class="card extras" :open="!!(title || peopleMin || peopleMax || deadline)">
        <summary>标题、人数和招募截止时间（选填）</summary>
        <div class="stack">
          <label class="field"
            >标题<input v-model="title" maxlength="120" placeholder="留空时使用正文首行"
          /></label>
          <div class="pair">
            <label class="field"
              >至少几人<input type="number" v-model.number="peopleMin" min="1" step="1" placeholder="不限"
            /></label>
            <label class="field"
              >至多几人<input type="number" v-model.number="peopleMax" min="1" step="1" placeholder="不限"
            /></label>
          </div>
          <label class="field">招募截止时间<input v-model="deadline" type="datetime-local" /></label>
        </div>
      </details>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div class="between wrap end">
        <span class="row muted small"><Globe2 :size="16" />公开可见</span>
        <button class="btn primary" :disabled="busy || !body.trim()">
          {{ busy ? '正在保存…' : id ? '保存修改' : '公开发布' }}
        </button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.editor {
  max-width: 730px;
  align-content: start;
}
.editor h1 {
  margin: 0;
}
.editor form,
.editor form .card {
  min-width: 0;
}
.editor textarea {
  resize: vertical;
  min-height: 115px;
  line-height: 1.7;
}
.templates .chip {
  background: var(--soft);
  border-color: transparent;
  color: var(--brand-strong);
}
.templates .chip:hover {
  border-color: var(--leaf);
}
.choices {
  gap: 8px;
}
.choices .chip {
  min-height: 44px;
  flex: 1;
  border-radius: 14px;
  gap: 6px;
  white-space: nowrap;
}
.choices .chip.active {
  background: var(--brand);
  border-color: var(--brand);
  color: white;
}
.widen {
  justify-self: start;
}
.reference {
  background: var(--soft);
  border-radius: 12px;
  padding: 7px 12px;
  font-size: 14px;
  min-width: 0;
}
.reference span {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.extras[open] summary {
  color: var(--brand);
}
.extras summary {
  cursor: pointer;
  font-weight: 600;
}
.extras .stack {
  margin-top: 16px;
}
.pair {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.pair input {
  width: 100%;
  min-width: 0;
}
.end {
  padding: 0 2px 12px;
  gap: 14px;
}
.end .btn {
  min-width: 128px;
}
@media (max-width: 899px) {
  .page-title .icon-btn {
    display: none;
  }
}
@media (max-width: 500px) {
  .choices .chip {
    padding: 8px 6px;
    font-size: 13px;
  }
  .choices .chip svg {
    display: none;
  }
}
</style>
