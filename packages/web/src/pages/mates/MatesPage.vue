<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ChevronDown,
  History,
  LocateFixed,
  Plus,
  Search,
  SlidersHorizontal,
  Soup,
  Utensils,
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
import MealPicker from './MealPicker.vue'
import MealWeek from './MealWeek.vue'
import MealTags from './MealTags.vue'
import {
  localZone,
  mealStyles,
  readMeal,
  queryRanges,
  readWindowsParam,
  windowLabel,
  proposedWindows,
  wholeDay,
} from './mates'
import type { Availability, ListPage, MatePost, ParsedIntent, MealType, Once } from './mates'

interface Filters {
  meal: MealType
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
  meal: '不限餐次',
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
const legacy = ref(false)
const pickerKey = ref(0)
const scope = ref('created')
const sort = ref('recommended')
const q = ref('')
const applied = ref(defaults())
const editing = ref(defaults())
const filterOpen = ref(false)
const interpreted = ref(false)
const finding = ref(false)
const timePicker = ref<InstanceType<typeof AvailabilityPicker>>()
const loading = ref(false)
const error = ref('')
const results = ref<MatePost[]>([])
const next = ref<string | null>(null)
const filtered = computed(
  () =>
    !!(
      q.value ||
      selected.value.length ||
      applied.value.meal !== '不限餐次' ||
      applied.value.required.length
    ),
)
let revision = 0
const criteria = computed(() => {
  const f = applied.value
  return {
    q: q.value.trim(),
    node_id: f.place?.id,
    center: f.nearby,
    radius_m: f.nearby ? f.radius : null,
    include_ancestor_posts: f.parents,
    include_unspecified_location: f.anywhere,
    topic_names: f.topics.map((t) => t.name),
    topic_match: f.all ? 'all' : 'any',
    preference_names: f.preferences.map((t) => t.name),
    required_preference_names: f.required.map((t) => t.name),
  } as const
})
function selectDay(meal: MealType, window?: Once) {
  applied.value = { ...applied.value, meal, times: window ? [window] : [], minimum: 0, flexible: false }
  applyRoute()
}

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
    ['required', ''],
  ] as const) {
    f[key].forEach((topic, i) => {
      if (key === 'required' && mealStyles.slice(0, 3).includes(topic.name)) return
      chips.push({ label: prefix + topic.name, remove: () => f[key].splice(i, 1) })
    })
  }
  f.times.forEach((window, i) =>
    chips.push({ label: windowLabel(window), remove: () => f.times.splice(i, 1) }),
  )
  return chips
})

function creation() {
  if (!app.requireLogin()) return
  const f = applied.value
  const windows = proposedWindows(f.times, f.meal)
  const names = f.topics.map((topic) => topic.name)
  if (!names.length && q.value && q.value === history.state?.suggestedTopic) names.push(q.value)
  router.push({
    path: '/mates/new',
    query: {
      node_id: f.place?.id,
      meal: f.meal === '不限餐次' ? undefined : f.meal,
      topics: names,
      preferences: f.required.map((t) => t.name),
      windows: windows.length ? JSON.stringify(windows) : undefined,
    },
  })
}

function clear() {
  applied.value = defaults()
  q.value = ''
  sort.value = 'recommended'
  applyRoute()
}

function openFilters(intent?: ParsedIntent) {
  interpreted.value = Boolean(intent)
  const draft: Filters = intent ? defaults() : JSON.parse(JSON.stringify(applied.value))
  if (intent) {
    draft.meal = readMeal(intent.meal_type)
    draft.required = intent.preferences || []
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
  const draft = editing.value
  finding.value = true
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      draft.nearby = { lat: pos.coords.latitude, lon: pos.coords.longitude }
      draft.place = null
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
  if (sort.value === 'distance' && !applied.value.nearby) sort.value = 'recommended'
  const f = applied.value
  const query = mine.value
    ? { scope: scope.value, collection: legacy.value ? 'legacy' : undefined }
    : {
        meal: f.meal === '不限餐次' ? undefined : f.meal,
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
  return (Array.isArray(value) ? value : [value]).filter(Boolean).map((name) => ({ name: String(name) }))
}

async function restore() {
  if (route.path !== '/mates' && route.path !== '/me/mates') return
  const token = ++revision
  const p = route.query
  if (mine.value) {
    if (!app.requireLogin()) return
    legacy.value = p.collection === 'legacy'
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
    q.value = String(p.q || '')
    sort.value =
      p.sort === 'latest'
        ? 'latest'
        : p.sort === 'distance' && applied.value.nearby
          ? 'distance'
          : 'recommended'
    const f = defaults()
    f.meal = readMeal(p.meal)
    if (!p.node_id) {
      f.nearby = applied.value.nearby
      f.radius = applied.value.radius
    }
    try {
      if (p.node_id) f.place = await api<Place>('/places/' + encodeURIComponent(String(p.node_id)))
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
          '/me/mates?scope=' +
            scope.value +
            '&collection=' +
            (legacy.value ? 'legacy' : 'meals') +
            (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''),
        )
      : await post<ListPage<MatePost>>('/mates/search', {
          ...criteria.value,
          mode: 'offline',
          meals_only: true,
          meal_type: f.meal === '不限餐次' ? undefined : f.meal,
          sort: sort.value,
          cursor,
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
</script>

<template>
  <section class="page stack mates">
    <div class="card stack search-panel">
      <header class="between">
        <h1 class="row">
          <span v-if="!mine" aria-hidden="true" class="table-icon"><Soup :size="27" /></span
          >{{ mine ? '我的饭约' : '一起吃饭' }}
        </h1>
        <div class="row">
          <RouterLink v-if="!mine && app.me" class="mine-link" to="/me/mates">我的饭约</RouterLink>
          <RouterLink v-else-if="mine" class="mine-link" to="/mates">饭搭子</RouterLink>
          <button class="btn primary" @click="creation"><Plus :size="17" />约个饭</button>
        </div>
      </header>
      <template v-if="mine">
        <div class="between wrap">
          <div class="tabs">
            <button
              v-for="item in ['created', 'replied']"
              :key="item"
              :class="{ active: scope === item }"
              :aria-pressed="scope === item"
              @click="
                () => {
                  scope = item
                  applyRoute()
                }
              "
            >
              {{ item === 'created' ? '我发的' : '我回应的' }}
            </button>
          </div>
          <button
            class="btn sm"
            :class="{ archived: legacy }"
            :aria-pressed="legacy"
            @click="
              () => {
                legacy = !legacy
                applyRoute()
              }
            "
          >
            <History :size="16" />{{ legacy ? '返回饭约' : '历史搭子帖' }}
          </button>
        </div>
      </template>
      <template v-else>
        <form role="search" class="row mate-search" @submit.prevent="applyRoute">
          <div class="search-field grow">
            <Search :size="19" />
            <input
              type="search"
              v-model="q"
              maxlength="300"
              aria-label="搜索饭约"
              placeholder="搜菜系、地点或偏好"
              @search="applyRoute"
            />
          </div>
          <button class="btn primary" type="submit">搜索</button>
        </form>
        <MealPicker search v-model="applied.meal" @update:model-value="applyRoute" />
        <div class="styles">
          <MealTags compact v-model="applied.required" @update:model-value="applyRoute" />
          <div class="between filters">
            <IntentButton :text="q" @apply="openFilters" />
            <MealWeek
              :timezone="app.me?.timezone || localZone"
              :filters="criteria"
              :meal="applied.meal"
              :selected="wholeDay(applied.times)"
              @pick="selectDay"
            />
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
      </template>
    </div>
    <div class="between sorting">
      <h2>
        {{
          mine
            ? legacy
              ? '历史搭子帖'
              : scope === 'created'
                ? '我发起的饭约'
                : '我回应的饭约'
            : '等人一起吃'
        }}
      </h2>
      <label v-if="!mine"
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
        <button class="btn sm" @click="restore">重试</button>
        <button v-if="!mine" class="btn sm" @click="clear">清空筛选</button>
      </div>
    </article>
    <div v-else-if="!loading && !results.length" class="card empty no-matches">
      <div class="empty-icon"><Utensils :size="30" /></div>
      <h2>
        {{
          legacy
            ? '没有历史搭子帖'
            : mine
              ? scope === 'created'
                ? '还没发起过饭约'
                : '还没回应过饭约'
              : filtered
                ? '暂时没有这样的饭约'
                : '还没有人在这里约饭'
        }}
      </h2>
      <div class="row wrap">
        <button v-if="filtered" class="btn" @click="clear">清空筛选</button>
        <RouterLink v-if="mine && (scope === 'replied' || legacy)" class="btn primary" to="/mates"
          >去看看饭约</RouterLink
        >
        <button v-else class="btn primary" @click="creation">
          {{ applied.place ? '在这里约饭' : '发起饭约' }}
        </button>
      </div>
    </div>
    <div v-if="results.length" class="mate-feed">
      <MateCard v-for="entry in results" :key="entry.id" :entry="entry" />
    </div>
    <p v-if="loading" class="muted small" role="status">正在查找…</p>
    <button v-else-if="next" class="btn" @click="load(true)">加载更多</button>

    <Modal v-model="filterOpen" title="筛选饭约">
      <div class="stack filter-form">
        <MealPicker v-model="editing.meal" search />
        <div class="between wrap">
          <strong>在哪里吃</strong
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
          <button v-if="editing.place.parent_id" class="btn sm" @click="broadenDraft">扩大到上级区域</button>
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
          ><input v-model="editing.anywhere" type="checkbox" />包括地点待定的饭约</label
        >
        <strong>相处方式</strong>
        <MealTags v-model="editing.required" />
        <AvailabilityPicker
          v-if="filterOpen"
          ref="timePicker"
          :key="pickerKey"
          v-model="editing.times"
          :timezone="app.me?.timezone"
          :meal="editing.meal"
          search
        />
        <template v-if="editing.times.length">
          <label class="field"
            >至少连续有空多少分钟<input type="number" min="0" v-model.number="editing.minimum"
          /></label>
          <label class="row"><input v-model="editing.flexible" type="checkbox" />也看时间可商量的饭约</label>
        </template>
        <strong>想吃什么</strong>
        <MealTags v-model="editing.topics" cuisine />
        <label class="row" v-if="editing.topics.length > 1"
          ><input v-model="editing.all" type="checkbox" />需要全部类别都符合</label
        >
        <div class="field">
          优先推荐<TopicInput v-model="editing.preferences" typed-only placeholder="有这些偏好的排前面" />
        </div>
      </div>
      <template #footer>
        <div class="row">
          <button
            class="btn"
            @click="
              () => {
                editing = defaults()
                pickerKey++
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
  background:
    radial-gradient(ellipse at 0 0, #fff0be 0, transparent 62%), linear-gradient(125deg, #fffdf5, #fff 80%);
  border-color: #efe5ca;
}
h1 {
  font-size: clamp(21px, 3vw, 29px);
  gap: 9px;
  letter-spacing: 0.015em;
  margin: 0;
  white-space: nowrap;
}
.table-icon {
  display: grid;
  place-items: center;
  color: #74400f;
  background: var(--sun);
  border-radius: 40% 60% 55% 45%;
  width: 44px;
  height: 42px;
  transform: rotate(-8deg);
}
.table-icon svg {
  fill: #fff9e6;
}
.archived {
  color: var(--brand);
  border-color: var(--leaf);
  background: var(--soft);
}
.styles {
  display: grid;
  align-items: center;
  gap: 14px;
  grid-template-columns: minmax(0, 1fr) auto;
}
.filters {
  gap: 8px;
}
.sorting h2 {
  font-size: 18px;
  margin: 0;
  display: flex;
  align-items: center;
  gap: 9px;
}
.sorting h2::before {
  content: '';
  width: 6px;
  height: 18px;
  transform: rotate(9deg);
  background: var(--leaf);
  border-radius: 6px;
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
.chips {
  gap: 8px;
}
.chips .chip {
  max-width: 100%;
  overflow-wrap: anywhere;
  white-space: normal;
  font-size: 13px;
}
.reset {
  color: var(--brand);
  padding-block: 8px;
}
.mate-feed {
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(auto-fit, minmax(min(390px, 100%), 1fr));
  animation: show-meals 0.2s ease-out;
}
@keyframes show-meals {
  from {
    opacity: 0.3;
    transform: translateY(5px);
  }
}
.sorting {
  margin-block: 0 -6px;
  font-size: 18px;
  font-weight: 750;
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
@media (max-width: 640px) {
  .search-panel,
  .styles {
    gap: 10px;
  }
  .search-panel {
    padding: 14px;
  }
  .styles {
    grid-template-columns: minmax(0, 1fr);
  }
  .search-panel header,
  .search-panel header .row {
    gap: 6px;
  }
  .search-panel header .btn {
    min-height: 40px;
    padding-inline: 11px;
    gap: 4px;
  }
  .mate-feed {
    gap: 12px;
  }
  .table-icon {
    width: 35px;
    height: 34px;
  }
  .table-icon svg {
    width: 23px;
  }
  .mine-link {
    font-size: 13px;
  }
  .search-field input {
    font-size: 14px;
  }
  .mate-search .btn {
    padding-inline: 14px;
    min-height: 36px;
  }
}
@media (max-width: 374px) {
  .filters {
    gap: 4px;
  }
  .filters :deep(.intent-trigger),
  .filters > .btn {
    gap: 3px;
    padding-inline: 7px;
    font-size: 12px;
    white-space: nowrap;
  }
  .search-field input {
    padding-left: 6px;
    font-size: 13px;
  }
  .table-icon {
    display: none;
  }
  .search-panel {
    padding: 11px;
  }
  .search-panel header .btn {
    font-size: 13px;
    padding-inline: 9px;
  }
  .tabs button {
    padding-inline: 8px;
  }
}
</style>
