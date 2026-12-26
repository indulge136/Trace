<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  ChevronDown,
  Compass,
  LocateFixed,
  Plus,
  Search,
  SlidersHorizontal,
  Smile,
  UsersRound,
  X,
} from 'lucide-vue-next'
import { useRoute, useRouter } from 'vue-router'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import type { FeedRecord, Place, Topic } from '@/types'
import Modal from '@/components/Modal.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import TopicInput from '@/components/TopicInput.vue'
import AvailabilityPicker from './AvailabilityPicker.vue'
import MateCard from './MateCard.vue'
import IntentButton from './IntentButton.vue'
import { suggestedInterest } from './interest'
import { modeLabel, queryRanges, readWindowsParam, windowLabel } from './mates'
import type { Availability, ListPage, MatePost, ParsedIntent, SearchMode } from './mates'

interface Filters {
  place: Place | null
  nearby: { lat: number; lon: number } | null
  radius: number
  parents: boolean
  anywhere: boolean
  topics: Topic[]
  all: boolean
  preferences: Topic[]
  required: Topic[]
  times: Availability[]
  minimum: number
  flexible: boolean
}
const defaults = (): Filters => ({
  place: null,
  nearby: null,
  radius: 2000,
  parents: false,
  anywhere: false,
  topics: [],
  all: false,
  preferences: [],
  required: [],
  times: [],
  minimum: 0,
  flexible: false,
})
const app = useApp()
const router = useRouter()
const route = useRoute()
const mine = computed(() => route.path === '/me/mates')
const modes: SearchMode[] = ['all', 'online', 'offline']
const mode = ref<SearchMode>('all')
const scope = ref('created')
const sort = ref('recommended')
const q = ref('')
const applied = ref(defaults())
const editing = ref(defaults())
const filterOpen = ref(false)
const draftMode = ref<SearchMode>('all')
const interpreted = ref(false)
const finding = ref(false)
const timePicker = ref<InstanceType<typeof AvailabilityPicker>>()
const loading = ref(false)
const error = ref('')
const results = ref<MatePost[]>([])
const next = ref<string | null>(null)
const topics = ref<Topic[]>([])
let revision = 0

const selected = computed(() => {
  const f = applied.value
  const chips: { label: string; remove: () => void }[] = []
  if (f.place || f.nearby)
    chips.push({
      label: f.place?.name || '附近 ' + f.radius + ' 米',
      remove: () => {
        f.place = null
        f.nearby = null
        f.parents = false
        f.anywhere = false
      },
    })
  for (const [key, prefix] of [
    ['topics', '# '],
    ['preferences', '偏好 · '],
    ['required', '必选 · '],
  ] as const) {
    f[key].forEach((topic, i) =>
      chips.push({ label: prefix + topic.name, remove: () => f[key].splice(i, 1) }),
    )
  }
  f.times.forEach((window, i) =>
    chips.push({ label: windowLabel(window), remove: () => f.times.splice(i, 1) }),
  )
  return chips
})

function creation() {
  if (!app.requireLogin()) return
  const f = applied.value
  const names = f.topics.map((topic) => topic.name)
  if (!names.length && q.value && q.value === history.state?.suggestedTopic) names.push(q.value)
  router.push({
    path: '/mates/new',
    query: {
      node_id: f.place?.id,
      mode: mode.value === 'all' ? undefined : mode.value,
      topics: names,
      preferences: [...f.preferences, ...f.required].map((t) => t.name),
      windows: f.times.length ? JSON.stringify(f.times) : undefined,
    },
  })
}

function pickTopic(topic: Topic) {
  const existing = applied.value.topics.findIndex((t) => t.name === topic.name)
  if (existing < 0) applied.value.topics.push(topic)
  else applied.value.topics.splice(existing, 1)
  applyRoute()
}

function clear() {
  applied.value = defaults()
  q.value = ''
  mode.value = 'all'
  sort.value = 'recommended'
  applyRoute()
}

function openFilters(intent?: ParsedIntent) {
  interpreted.value = Boolean(intent)
  const draft: Filters = intent ? defaults() : JSON.parse(JSON.stringify(applied.value))
  draftMode.value = mode.value
  if (intent) {
    draftMode.value = intent.mode === 'either' ? 'all' : intent.mode || (intent.node ? 'offline' : 'all')
    draft.topics = intent.topics
    draft.place = intent.node
    draft.times = intent.windows
  }
  editing.value = draft
  filterOpen.value = true
}

async function broadenDraft() {
  const nextId = editing.value.place?.parent_id
  if (!nextId) return
  try {
    editing.value.place = await api<Place>('/places/' + nextId)
  } catch (e) {
    app.toast((e as Error).message, 'error')
  }
}

function usePoint() {
  const place = editing.value.place
  if (!place || place.lat === null || place.lon === null) return
  editing.value.nearby = { lat: place.lat, lon: place.lon }
  editing.value.place = null
}
function locate() {
  if (!navigator.geolocation) return app.toast('无法使用设备定位，请选择地区', 'error')
  finding.value = true
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      editing.value.nearby = { lat: pos.coords.latitude, lon: pos.coords.longitude }
      editing.value.place = null
      finding.value = false
    },
    () => {
      finding.value = false
      app.toast('定位失败，可改用地区筛选', 'error')
    },
    { timeout: 8000 },
  )
}

function saveFilters() {
  if (timePicker.value && !timePicker.value.commit()) return
  const f = editing.value
  mode.value = draftMode.value
  if (interpreted.value) q.value = ''
  if (!f.place) f.parents = false
  if (!f.place && !f.nearby) f.anywhere = false
  if (!f.times.length) {
    f.flexible = false
    f.minimum = 0
  }
  applied.value = f
  filterOpen.value = false
  applyRoute()
}

function applyRoute() {
  if (mode.value === 'online') {
    const f = applied.value
    f.place = null
    f.nearby = null
    f.parents = false
    f.anywhere = false
  }
  if (sort.value === 'distance' && !applied.value.nearby) sort.value = 'recommended'
  const f = applied.value
  const query = mine.value
    ? { scope: scope.value }
    : {
        mode: mode.value,
        q: q.value.trim() || undefined,
        sort: sort.value,
        node_id: f.place?.id,
        topics: f.topics.map((t) => t.name),
        preferences: f.preferences.map((t) => t.name),
        required: f.required.map((t) => t.name),
        parents: f.parents ? '1' : undefined,
        anywhere: f.anywhere ? '1' : undefined,
        all: f.all ? '1' : undefined,
        windows: f.times.length ? JSON.stringify(f.times) : undefined,
        minimum: f.minimum || undefined,
        flexible: f.flexible ? '1' : undefined,
      }
  // A precise device location is transient, never written into a shared URL.
  const target = { path: route.path, query }
  if (router.resolve(target).fullPath === route.fullPath) load()
  else router.replace(target)
}

function names(value: unknown): Topic[] {
  return (Array.isArray(value) ? value : [value]).filter(Boolean).map((name) => {
    const match = topics.value.find((t) => t.name === name)
    return match || { name: String(name) }
  })
}

async function restore() {
  if (route.path !== '/mates' && route.path !== '/me/mates') return
  const token = ++revision
  const p = route.query
  if (mine.value) {
    if (!app.requireLogin()) return
    scope.value = p.scope === 'replied' ? 'replied' : 'created'
  } else if (p.source_record_id) {
    // Migrate links shared before suggestions switched from venues to topics.
    const record = await api<FeedRecord>('/records/' + encodeURIComponent(String(p.source_record_id))).catch(
      () => null,
    )
    if (token !== revision) return
    const topic = record?.visibility === 'public' ? suggestedInterest(record) : ''
    return router.replace({
      path: '/mates',
      query: { q: topic || undefined },
      state: { suggestedTopic: topic },
    })
  } else {
    mode.value =
      p.mode === 'online' || p.mode === 'offline' || p.mode === 'all' ? p.mode : p.node_id ? 'offline' : 'all'
    q.value = String(p.q || '')
    sort.value =
      p.sort === 'latest'
        ? 'latest'
        : p.sort === 'distance' && applied.value.nearby
          ? 'distance'
          : 'recommended'
    const f = defaults()
    if (!p.node_id && mode.value !== 'online') {
      f.nearby = applied.value.nearby
      f.radius = applied.value.radius
    }
    try {
      if (p.node_id && mode.value !== 'online')
        f.place = await api<Place>('/places/' + encodeURIComponent(String(p.node_id)))
      if (token !== revision) return
      f.topics = names(p.topics || p.topic)
      f.preferences = names(p.preferences)
      f.required = names(p.required)
      f.times = readWindowsParam(p.windows)
      f.parents = p.parents === '1'
      f.anywhere = p.anywhere === '1'
      f.all = p.all === '1'
      f.minimum = Number(p.minimum || 0)
      f.flexible = p.flexible === '1'
      applied.value = f
    } catch (e) {
      if (token === revision) {
        error.value = (e as Error).message
        loading.value = false
        results.value = []
      }
      return
    }
  }
  await load()
}

async function load(more = false) {
  const token = ++revision
  const f = applied.value
  const cursor = more ? next.value : null
  if (!more) {
    results.value = []
    next.value = null
  }
  loading.value = true
  error.value = ''
  try {
    const data = mine.value
      ? await api<ListPage<MatePost>>(
          '/me/mates?scope=' + scope.value + (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''),
        )
      : await post<ListPage<MatePost>>('/mates/search', {
          q: q.value.trim(),
          mode: mode.value,
          sort: sort.value,
          cursor,
          node_id: f.place?.id,
          center: f.nearby,
          radius_m: f.nearby ? f.radius : null,
          include_ancestor_posts: f.parents,
          include_unspecified_location: f.anywhere,
          topic_names: f.topics.map((t) => t.name),
          topic_match: f.all ? 'all' : 'any',
          preference_names: f.preferences.map((t) => t.name),
          required_preference_names: f.required.map((t) => t.name),
          time_ranges: queryRanges(f.times),
          min_overlap_min: Number(f.minimum),
          include_flexible: f.flexible,
        })
    if (token !== revision) return
    results.value = more ? [...results.value, ...data.items] : data.items
    next.value = data.next_cursor
  } catch (e) {
    if (token === revision) error.value = (e as Error).message
  } finally {
    if (token === revision) loading.value = false
  }
}

watch(() => [route.fullPath, app.me?.id], restore, { immediate: true })
onMounted(async () => {
  try {
    topics.value = (await api<ListPage<Topic>>('/topics?limit=8')).items
  } catch (e) {
    app.toast((e as Error).message, 'error')
  }
})
</script>

<template>
  <section class="page stack mates">
    <div class="card stack search-panel">
      <header class="between wrap">
        <h1 class="row">
          {{ mine ? '我的搭子帖' : '找搭子' }}
          <span class="faces" aria-hidden="true"><Smile /><Smile /></span>
        </h1>
        <div class="row">
          <RouterLink v-if="!mine && app.me" class="mine-link" to="/me/mates">我的帖子</RouterLink>
          <RouterLink v-else-if="mine" class="mine-link" to="/mates">找搭子</RouterLink>
          <button class="btn primary" @click="creation"><Plus :size="18" />发帖</button>
        </div>
      </header>
      <div v-if="mine" class="tabs">
        <button
          :class="{ active: scope === 'created' }"
          @click="
            () => {
              scope = 'created'
              applyRoute()
            }
          "
        >
          我发的
        </button>
        <button
          :class="{ active: scope === 'replied' }"
          @click="
            () => {
              scope = 'replied'
              applyRoute()
            }
          "
        >
          我回应的
        </button>
      </div>
      <template v-else>
        <form class="row mate-search" @submit.prevent="applyRoute">
          <div class="search-field grow">
            <Search :size="19" /><input
              v-model="q"
              type="search"
              aria-label="搜索搭子帖"
              placeholder="想和谁一起做什么？"
              @search="applyRoute"
            />
          </div>
          <button class="btn primary" type="submit">搜索</button>
        </form>
        <div class="between wrap controls">
          <div class="tabs">
            <button
              v-for="key in modes"
              :key="key"
              :aria-pressed="mode === key"
              :class="{ active: mode === key }"
              @click="
                () => {
                  mode = key
                  applyRoute()
                }
              "
            >
              {{ modeLabel[key] }}
            </button>
          </div>
          <div class="row filters">
            <IntentButton :text="q" @apply="openFilters" />
            <button class="btn sm" @click="openFilters()">
              <SlidersHorizontal :size="16" />筛选{{ selected.length ? ' · ' + selected.length : '' }}
            </button>
          </div>
        </div>
        <div v-if="selected.length" class="row wrap chips">
          <button
            class="chip active"
            v-for="(chip, i) in selected"
            :key="i"
            @click="
              () => {
                chip.remove()
                applyRoute()
              }
            "
          >
            {{ chip.label }}<X :size="14" />
          </button>
          <button class="reset" @click="clear">清空</button>
        </div>
        <div v-else-if="topics.length" class="row chips suggestions">
          <button class="chip" v-for="t in topics" :key="t.id" @click="pickTopic(t)"># {{ t.name }}</button>
        </div>
        <p v-if="mode === 'all' && (applied.place || applied.nearby)" class="muted small">
          线上不限地域，线下按所选范围查找。
        </p>
      </template>
    </div>
    <div v-if="!mine" class="between sorting">
      <div class="row"><Compass :size="19" />正在招募</div>
      <label
        ><select v-model="sort" aria-label="排序方式" @change="applyRoute">
          <option value="recommended">推荐排序</option>
          <option value="latest">最新发布</option>
          <option v-if="applied.nearby" value="distance">距离优先</option></select
        ><ChevronDown :size="15"
      /></label>
    </div>
    <article v-if="error" role="alert" class="card stack">
      <div class="error">{{ error }}</div>
      <div class="row">
        <button class="btn sm" @click="restore">重试</button
        ><button v-if="!mine" class="btn sm" @click="clear">清空筛选</button>
      </div>
    </article>
    <div v-else-if="!loading && !results.length" class="card empty no-matches">
      <div class="empty-icon"><UsersRound :size="32" /></div>
      <h2>
        {{
          mine
            ? scope === 'created'
              ? '还没有发布搭子帖'
              : '还没有回应过帖子'
            : selected.length || q
              ? '暂时没有符合条件的帖子'
              : '还没有人在这里招募'
        }}
      </h2>
      <div class="row wrap">
        <button v-if="selected.length || q || mode !== 'all'" class="btn" @click="clear">清空筛选</button>
        <RouterLink v-if="mine && scope === 'replied'" class="btn primary" to="/mates"
          >看看大家在约什么</RouterLink
        >
        <button v-else class="btn primary" @click="creation">
          {{ applied.place ? '在这里发帖' : '发布我的需求' }}
        </button>
      </div>
    </div>
    <div v-if="results.length" class="mate-feed">
      <MateCard v-for="entry in results" :key="entry.id" :entry="entry" />
    </div>
    <p v-if="loading" class="muted small" role="status">正在查找…</p>
    <button v-else-if="next" class="btn" @click="load(true)">加载更多</button>

    <Modal v-model="filterOpen" title="筛选搭子帖">
      <div class="stack filter-form">
        <div class="row wrap">
          <button
            v-for="item in modes"
            :key="item"
            class="chip"
            :class="{ active: draftMode === item }"
            @click="draftMode = item"
          >
            {{ modeLabel[item] }}
          </button>
        </div>
        <template v-if="draftMode !== 'online'">
          <div class="between wrap">
            <strong>线下范围</strong
            ><button class="btn sm" :disabled="finding" @click="locate">
              <LocateFixed :size="16" />{{ finding ? '正在定位…' : '我的附近' }}
            </button>
          </div>
          <div v-if="editing.nearby" class="row">
            <select class="grow" v-model.number="editing.radius">
              <option v-for="r in [500, 1000, 2000, 5000, 10000, 20000]" :value="r" :key="r">
                {{ r >= 1000 ? r / 1000 + ' 公里' : r + ' 米' }}以内
              </option></select
            ><button class="btn sm" @click="editing.nearby = null">改用地区</button>
          </div>
          <PlacePicker v-else v-model="editing.place" public-only placeholder="选择城市、区域或具体地点" />
          <div class="row wrap" v-if="editing.place">
            <button v-if="editing.place.parent_id" class="btn sm" @click="broadenDraft">
              扩大到上级区域
            </button>
            <button
              v-if="editing.place.lat != null && editing.place.lon != null"
              class="btn sm"
              @click="usePoint"
            >
              以此点为中心
            </button>
          </div>
          <label class="row" v-if="editing.place"
            ><input v-model="editing.parents" type="checkbox" />也看覆盖这里的区域需求</label
          >
          <label class="row" v-if="editing.place || editing.nearby"
            ><input v-model="editing.anywhere" type="checkbox" />包括地点待定的线下帖</label
          >
        </template>
        <div class="field">主题<TopicInput v-model="editing.topics" placeholder="输入感兴趣的主题" /></div>
        <label class="row" v-if="editing.topics.length > 1"
          ><input v-model="editing.all" type="checkbox" />需要全部主题都符合</label
        >
        <div class="field">
          优先看<TopicInput v-model="editing.preferences" placeholder="按符合的偏好排序" />
        </div>
        <div class="field">
          必须符合<TopicInput v-model="editing.required" placeholder="只看满足这些偏好的帖子" />
        </div>
        <AvailabilityPicker
          v-if="filterOpen"
          ref="timePicker"
          v-model="editing.times"
          :timezone="app.me?.timezone"
          search
        />
        <template v-if="editing.times.length">
          <label class="field"
            >至少连续有空多少分钟<input type="number" min="0" v-model.number="editing.minimum"
          /></label>
          <label class="row"><input v-model="editing.flexible" type="checkbox" />也看时间可商量的帖子</label>
        </template>
      </div>
      <template #footer>
        <div class="row">
          <button
            class="btn"
            @click="
              () => {
                editing = defaults()
                draftMode = 'all'
              }
            "
          >
            重置
          </button>
          <button class="btn primary grow" :disabled="finding" @click="saveFilters">查看结果</button>
        </div>
      </template>
    </Modal>
  </section>
</template>

<style scoped>
.mates {
  max-width: 1100px;
}
.search-panel {
  gap: 14px;
  background: linear-gradient(120deg, var(--soft), #f2fbeb 75%, #fff9db);
  border-color: color-mix(in srgb, var(--leaf) 18%, white);
}
.faces {
  display: inline-flex;
}
.faces svg {
  width: 1.2em;
  height: 1.2em;
  color: var(--brand-strong);
  fill: var(--sun);
  transform: rotate(-15deg);
}
.faces svg + svg {
  color: var(--brand);
  fill: white;
  transform: rotate(14deg);
  margin: 0.14em 0 0 -0.31em;
}
.mine-link {
  color: var(--brand-strong);
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
  padding: 10px 4px;
}
.mine-link:hover {
  text-decoration: underline;
}
.mate-search {
  padding: 4px;
  border-radius: 99px;
  background: var(--surface);
  border: 1px solid var(--line);
}
.mate-search:focus-within {
  border-color: var(--leaf);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--leaf) 14%, transparent);
}
.search-field {
  display: flex;
  align-items: center;
  padding-left: 12px;
  color: var(--brand);
}
.search-field input {
  padding: 6px 0 6px 10px;
  border: 0;
  background: transparent;
  color: var(--ink);
  outline: none;
  box-shadow: none;
  min-height: 40px;
}
.mate-search .btn {
  border-radius: 99px;
  min-height: 40px;
  padding-inline: 21px;
  flex-shrink: 0;
}
.controls .tabs {
  border: none;
}
.controls .tabs button {
  padding: 8px 12px;
  min-height: 40px;
}
.filters {
  margin-left: auto;
}
.chips {
  gap: 8px;
}
.chips .chip {
  max-width: 100%;
  overflow-wrap: anywhere;
  white-space: normal;
  font-size: 13px;
}
.suggestions {
  overflow-x: auto;
  padding-block: 4px;
  margin-block: -4px;
  scrollbar-width: thin;
  scrollbar-color: var(--line) transparent;
}
.suggestions .chip {
  flex: none;
  background: #ffffffce;
  border-color: transparent;
  color: var(--brand-strong);
}
.suggestions .chip:hover {
  border-color: var(--leaf);
}
.reset {
  color: var(--brand);
  padding-block: 8px;
}
.mate-feed {
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(auto-fit, minmax(min(390px, 100%), 1fr));
}
.sorting {
  margin-block: 0 -6px;
  font-size: 18px;
  font-weight: 750;
}
.sorting .row svg {
  color: var(--brand);
  fill: var(--soft);
  width: 23px;
  height: 23px;
}
.sorting label {
  position: relative;
  display: flex;
  align-items: center;
}
.sorting select {
  color: var(--muted);
  font-size: 14px;
  border: 0;
  background: transparent;
  appearance: none;
  padding: 6px 20px 6px 8px;
  cursor: pointer;
}
.sorting label svg {
  pointer-events: none;
  position: absolute;
  right: 1px;
  color: var(--muted);
}
.no-matches {
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
  padding: 45px 16px;
}
.no-matches h2 {
  font-size: 17px;
  color: var(--ink);
}
.empty-icon {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border-radius: 50%;
  background: var(--soft);
  color: var(--brand);
}
.filter-form {
  font-size: 14px;
}
.filter-form label.row {
  cursor: pointer;
}
@media (max-width: 500px) {
  .search-panel {
    gap: 10px;
    padding: 14px;
  }
  .search-panel header,
  .search-panel header .row,
  .controls,
  .filters {
    gap: 6px;
  }
  .search-panel header h1 {
    font-size: 21px;
  }
  .search-panel header .btn {
    min-height: 40px;
    padding-inline: 12px;
  }
  .controls .tabs {
    gap: 2px;
  }
  .controls .tabs button,
  .filters .btn {
    padding-inline: 6px;
    font-size: 13px;
  }
  .mate-feed {
    gap: 12px;
  }
}
@media (max-width: 374px) {
  .faces {
    display: none;
  }
  .controls .tabs {
    width: 100%;
  }
  .controls .tabs button {
    flex: 1;
  }
  .filters {
    width: 100%;
    justify-content: space-between;
  }
}
</style>
