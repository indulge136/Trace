<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowUpRight,
  ChevronDown,
  ChevronUp,
  Compass,
  LocateFixed,
  MapPin,
  MessageCircleQuestion,
  Plus,
  RefreshCw,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-vue-next'
import { api, mediaUrl, post } from '@/api/client'
import { useApp } from '@/store'
import type { Place, Topic } from '@/types'
import GeoMap from '@/components/GeoMap.vue'
import Modal from '@/components/Modal.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import TopicInput from '@/components/TopicInput.vue'
import DiscoverResult from './DiscoverResult.vue'
import type { Page, PlaceCard } from './shared'

interface Bounds {
  north: number
  south: number
  west: number
  east: number
}
interface Discovery extends Page<PlaceCard> {
  total: number
  range: Place | null
}
const app = useApp()
const route = useRoute()
const router = useRouter()
const tabs = [
  { id: 'hot', label: '热门' },
  { id: 'latest', label: '最新' },
  { id: 'unanswered', label: '待回答' },
]
const sort = computed(() => tabs.find((t) => t.id === route.query.sort)?.id ?? 'hot')
const nodeId = computed(() => (typeof route.query.node_id === 'string' ? route.query.node_id : ''))
const picker = ref<InstanceType<typeof PlacePicker>>()
const active = ref('')
const area = ref<Place | null>(null)
const home = ref<Place | null>(null)
const list = ref<HTMLElement>()
const expanded = ref(false)
const filtering = ref(false)
const filters = ref<Topic[]>([])
const selectedTopics = ref<Topic[]>([])
const filterKind = ref('all')
const kind = ref('all')
const range = ref(3000)
const radius = ref(3000)
const rows = ref<PlaceCard[]>([])
const total = ref(0)
const cursor = ref<string | null>(null)
const busy = ref(false)
const locating = ref(false)
const error = ref('')
const center = ref<[number, number]>()
const pendingBounds = ref<Bounds>()
const bounds = ref<Bounds>()
const lastNode = ref('')
const inView = ref(false)
const positionLabel = computed(() => {
  if (bounds.value) return '地图范围'
  if (center.value) return '附近 ' + radius.value / 1000 + ' km'
  if (area.value) return area.value.name
  const names = new Set(rows.value.map((row) => row.path?.[0]?.name).filter(Boolean))
  return names.size === 1 && !cursor.value ? [...names][0] : '全部地点'
})
const points = computed(() =>
  rows.value
    .filter((item) => item.lat != null && item.lon != null)
    .map((item) => ({
      id: item.id,
      name: item.name,
      lat: item.lat,
      lon: item.lon,
      photo: item.cover?.media_ids?.[0] ? mediaUrl(item.cover.media_ids[0], true) : undefined,
      count: sort.value === 'unanswered' ? item.waiting_count : item.record_count,
      kind: sort.value === 'unanswered' || (!item.cover && item.waiting_count) ? 'question' : item.kind,
    })),
)
const hasFilters = computed(() => kind.value !== 'all' || selectedTopics.value.length > 0)
let generation = 0
let positioned = false
let restoreTop = 0

async function load(more = false) {
  const request = ++generation
  busy.value = true
  error.value = ''
  pendingBounds.value = undefined
  const nearby = center.value && !bounds.value
  try {
    const result = await post<Discovery>('/discovery/search', {
      node_id: (!nearby && !bounds.value && nodeId.value) || undefined,
      sort: nearby && sort.value === 'hot' ? 'distance' : sort.value,
      bounds: bounds.value,
      center: nearby ? { lat: center.value![0], lon: center.value![1] } : undefined,
      radius_m: nearby ? radius.value : undefined,
      kind: kind.value,
      topic_ids: selectedTopics.value.map((t) => t.id).filter(Boolean),
      cursor: more ? cursor.value : null,
    })
    if (request !== generation) return
    rows.value = more ? [...rows.value, ...result.items] : result.items
    total.value = result.total
    cursor.value = result.next_cursor
    area.value = result.range
    if (!rows.value.some((r) => r.id === active.value)) active.value = rows.value[0]?.id || ''
    if (!more) {
      await nextTick()
      if (list.value) list.value.scrollTop = restoreTop
      restoreTop = 0
    }
  } catch (e) {
    if (request === generation) {
      error.value = (e as Error).message
      if (!more) {
        rows.value = []
        total.value = 0
        cursor.value = null
      }
    }
  } finally {
    if (request === generation) busy.value = false
  }
}

function changeSort(id: string) {
  if (sort.value !== id) router.replace({ query: { ...route.query, sort: id } })
}

function chooseRange(placeId = '') {
  picker.value?.close()
  bounds.value = undefined
  center.value = undefined
  if (nodeId.value === placeId) {
    load()
    return
  }
  if (nodeId.value) lastNode.value = nodeId.value
  router.replace({ query: { ...route.query, node_id: placeId || undefined } })
}

async function openPicker() {
  picker.value?.open()
  const id = app.me?.settings?.home_node_id
  if (id && !home.value) {
    try {
      const place = await api<Place>('/places/' + id)
      home.value = place.path?.filter((p) => p.scope === 'public').at(-1) ?? null
    } catch {
      home.value = null
    }
  }
}
function addPlace() {
  picker.value?.openCreate('', area.value)
}

function openFilters() {
  filters.value = [...selectedTopics.value]
  filterKind.value = kind.value
  range.value = radius.value
  filtering.value = true
}

function applyFilter(clear = false) {
  if (!clear && filters.value.some((t) => !t.id)) {
    app.toast('请选择已收录的主题来筛选', 'error')
    return
  }
  selectedTopics.value = clear ? [] : filters.value
  kind.value = clear ? 'all' : filterKind.value
  radius.value = clear ? 3000 : range.value
  filtering.value = false
  load()
}

function nearby() {
  picker.value?.close()
  if (!navigator.geolocation || !window.isSecureContext) {
    app.toast('此浏览器无法定位，可手动选择城市或地点', 'error')
    openPicker()
    return
  }
  locating.value = true
  navigator.geolocation.getCurrentPosition(
    (position) => {
      locating.value = false
      bounds.value = undefined
      center.value = [position.coords.latitude, position.coords.longitude]
      load()
    },
    () => {
      locating.value = false
      app.toast('未取得位置，仍可在地图上选择区域', 'error')
    },
    { timeout: 8000, maximumAge: 60000 },
  )
}

function searchBounds() {
  if (!pendingBounds.value) return
  bounds.value = pendingBounds.value
  center.value = undefined
  load()
}

function selectFromMap(id: string) {
  active.value = id
  positioned = false
  if (expanded.value) expanded.value = false
  nextTick(() => {
    const item = list.value?.querySelector<HTMLElement>('[data-spot="' + id + '"]')
    if (item && list.value) list.value.scrollTo({ top: item.offsetTop - 12, behavior: 'smooth' })
  })
}

function setBounds(value: Bounds) {
  if (positioned && !busy.value) pendingBounds.value = value
}

let startY = 0
function finishSwipe(e: TouchEvent) {
  const delta = startY - e.changedTouches[0].clientY
  if (Math.abs(delta) > 26) expanded.value = delta > 0
}
function refresh() {
  if (inView.value && !busy.value) {
    restoreTop = list.value?.scrollTop || 0
    load()
  }
}
watch([nodeId, sort, () => app.me?.id], ([, , actor], old) => {
  if (old.length && old[2] !== actor) {
    rows.value = []
    active.value = ''
  }
  load()
})
onMounted(() => {
  inView.value = true
  const state = history.state?.traceDiscovery
  if (state && state.user === (app.me?.id ?? null)) {
    active.value = state.id
    restoreTop = state.scroll
    kind.value = state.kind
    selectedTopics.value = state.topics
  }
  load()
  window.addEventListener('focus', refresh)
})
function remember() {
  history.replaceState(
    {
      ...history.state,
      traceDiscovery: {
        id: active.value,
        user: app.me?.id ?? null,
        scroll: list.value?.scrollTop ?? 0,
        topics: selectedTopics.value.map((t) => ({ name: t.name, id: t.id })),
        kind: kind.value,
      },
    },
    '',
  )
}
onBeforeUnmount(() => {
  inView.value = false
  generation++
  window.removeEventListener('focus', refresh)
})
</script>

<template>
  <section class="discover" :class="{ 'is-expanded': expanded }" @click.capture="remember">
    <header class="discover-controls">
      <div class="search-row">
        <RouterLink to="/search" class="search-link" aria-label="搜索地点、足迹、问答与搭子">
          <Search :size="19" />搜索地点、足迹、问答…
        </RouterLink>
        <button class="choose-area" @click="openPicker">
          <MapPin :size="17" /><span>{{ positionLabel }}</span
          ><ChevronDown :size="14" />
        </button>
      </div>
      <div class="row between discover-switches">
        <div class="row modes" aria-label="浏览内容">
          <button
            v-for="tab in tabs"
            :key="tab.id"
            :class="{ current: sort === tab.id }"
            :aria-pressed="sort === tab.id"
            @click="changeSort(tab.id)"
          >
            {{ center && tab.id === 'hot' ? '距离最近' : tab.label }}
          </button>
        </div>
        <button class="filter" :class="{ on: hasFilters }" @click="openFilters">
          <SlidersHorizontal :size="16" />筛选
        </button>
      </div>
      <div v-if="hasFilters || center || bounds || nodeId" class="row wrap current-filters">
        <button v-if="center || bounds || nodeId" class="chip active" @click="chooseRange()">
          {{ positionLabel }} <X :size="13" />
        </button>
        <button v-if="hasFilters" class="chip active" @click="applyFilter(true)">
          {{ kind === 'review' ? '体验' : kind === 'note' ? '日常' : '' }}
          {{ selectedTopics.map((t) => t.name).join(' · ') }} <X :size="13" />
        </button>
      </div>
    </header>
    <div class="map-panel" @pointerdown.capture="positioned = true" @wheel.capture="positioned = true">
      <GeoMap
        :points="points"
        :active="active"
        :center="center"
        @select="selectFromMap"
        @bounds="setBounds"
      />
      <button v-if="pendingBounds" class="map-query" @click="searchBounds">
        <RefreshCw :size="15" />搜索此区域
      </button>
      <div class="map-tools">
        <button aria-label="定位到我" title="定位到我" :disabled="locating" @click="nearby">
          <LocateFixed :size="22" />
        </button>
        <button aria-label="补录地点" title="补录地点" @click="addPlace"><Plus :size="23" /></button>
      </div>
    </div>
    <div class="sheet" :class="{ compact: !expanded }">
      <button
        class="drag"
        :aria-expanded="expanded"
        @touchstart="startY = $event.touches[0].clientY"
        @touchend="finishSwipe"
        @click="expanded = !expanded"
      >
        <span class="handle"></span
        ><span>{{ sort === 'unanswered' ? '待回答的地点' : '地点列表' }} · {{ total }}</span>
        <ChevronDown v-if="expanded" :size="17" /><ChevronUp v-else :size="17" />
      </button>
      <div class="spot-list" ref="list" :aria-busy="busy">
        <div v-if="area" class="range-detail row between">
          <span class="muted small">{{ total }} 个地点</span
          ><RouterLink :to="'/places/' + area.id">查看{{ area.name }}<ArrowUpRight :size="16" /></RouterLink>
        </div>
        <div v-if="busy && !rows.length" class="skeleton" aria-label="正在加载地点">
          <span></span><span></span>
        </div>
        <div v-if="error" class="empty">
          <p>{{ error }}</p>
          <button class="btn" @click="load()">重新加载</button>
        </div>
        <div v-else-if="!busy && !rows.length" class="empty first-place">
          <Compass :size="36" />
          <h2>{{ sort === 'unanswered' ? '这里还没有待答的问题' : '这里还没有可展示的地点' }}</h2>
          <p v-if="bounds || center || nodeId">换个浏览范围，或补充你熟悉的地点。</p>
          <p v-else>搜索目的地，或者在地图上添加你熟悉的地点。</p>
          <button v-if="hasFilters" class="btn" @click="applyFilter(true)">清除筛选</button>
          <button v-else-if="bounds || center || nodeId" class="btn" @click="chooseRange()">浏览全部</button>
          <button class="btn primary" @click="addPlace"><Plus :size="16" />添加地点</button>
        </div>
        <DiscoverResult
          v-for="row in rows"
          :key="row.id"
          :item="row"
          :selected="row.id === active"
          :waiting="sort === 'unanswered'"
          :data-spot="row.id"
          @activate="
            () => {
              active = row.id
              positioned = false
            }
          "
        />
        <button v-if="cursor && !error" class="btn more" :disabled="busy" @click="load(true)">
          {{ busy ? '加载中…' : '查看更多地点' }}
        </button>
        <div v-else-if="rows.length && !busy" class="list-footer">
          <button class="btn" @click="addPlace"><Plus :size="16" />补录地点</button>
          <RouterLink :to="{ path: '/questions/new', query: { node_id: area?.id } }" class="btn"
            ><MessageCircleQuestion :size="16" />提个问题</RouterLink
          >
        </div>
      </div>
    </div>
    <PlacePicker
      ref="picker"
      :model-value="area"
      modal-only
      public-only
      @update:model-value="chooseRange($event?.id)"
    >
      <template #quick>
        <div class="row wrap">
          <button class="chip" @click="chooseRange()">浏览全部</button>
          <button class="chip" @click="nearby"><LocateFixed :size="15" />定位到我</button>
          <button v-if="home" class="chip" @click="chooseRange(home.id)">常驻地 · {{ home.name }}</button>
          <button v-if="lastNode && lastNode !== nodeId" class="chip" @click="chooseRange(lastNode)">
            上次的目的地
          </button>
        </div>
      </template>
    </PlacePicker>
    <Modal v-model="filtering" title="筛选地点">
      <div class="stack">
        <label class="field"
          >内容类型<select v-model="filterKind">
            <option value="all">所有记录</option>
            <option value="review">体验</option>
            <option value="note">日常</option>
          </select></label
        >
        <div class="field">内容主题<TopicInput v-model="filters" placeholder="从已收录主题中选择" /></div>
        <label v-if="center" class="field"
          >附近范围<select v-model.number="range">
            <option :value="1000">1 公里</option>
            <option :value="3000">3 公里</option>
            <option :value="5000">5 公里</option>
            <option :value="10000">10 公里</option>
          </select></label
        >
        <div class="row">
          <button class="btn" @click="applyFilter(true)">重置</button
          ><button class="btn primary grow" @click="applyFilter()">查看结果</button>
        </div>
      </div>
    </Modal>
  </section>
</template>

<style scoped>
.discover {
  display: grid;
  grid-template-columns: clamp(390px, 31vw, 420px) minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr);
  height: 100dvh;
  isolation: isolate;
  background: var(--surface);
  overflow: hidden;
}
.discover-controls {
  position: relative;
  z-index: 2;
  grid-column: 1;
  grid-row: 1;
  padding: 24px 20px 0;
  border-bottom: 1px solid var(--line);
  background: var(--surface);
}
.search-row,
.search-link,
.choose-area,
.filter,
.map-query,
.map-tools button,
.range-detail a,
.list-footer {
  display: flex;
  align-items: center;
  gap: 8px;
}
.search-row {
  gap: 12px;
}
.search-link {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  padding: 0 14px;
  height: 46px;
  font-size: 14px;
  color: var(--muted);
  background: var(--bg);
  border: 1px solid var(--line);
  border-radius: 14px;
}
.search-link:hover {
  border-color: var(--brand);
}
.choose-area,
.filter,
.modes button,
.drag {
  background: none;
  border: 0;
  color: var(--ink);
  min-height: 44px;
  cursor: pointer;
  font-weight: 550;
  padding: 0;
}
.choose-area {
  max-width: 36%;
  flex: none;
  gap: 4px;
  font-size: 14px;
}
.choose-area span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.choose-area svg,
.search-link svg {
  flex: none;
}
.choose-area svg:first-child {
  color: var(--brand);
}
.discover-switches {
  height: 57px;
  gap: 12px;
}
.modes {
  height: 100%;
  gap: 24px;
}
.modes button {
  position: relative;
  font-size: 15px;
  color: var(--muted);
  height: 100%;
}
.modes button.current {
  color: var(--brand);
  font-weight: 700;
}
.modes button.current:after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 50%;
  width: 26px;
  height: 3px;
  background: currentColor;
  transform: translateX(-50%);
  border-radius: 3px;
}
.filter {
  font-size: 13px;
  color: var(--muted);
  gap: 6px;
}
.filter.on,
.range-detail a {
  color: var(--brand);
}
.current-filters {
  padding: 0 0 12px;
}
.map-panel {
  position: relative;
  grid-column: 2;
  grid-row: 1/-1;
  min-height: 0;
  min-width: 0;
  isolation: isolate;
  overflow: hidden;
  background: #e8ede3;
}
.map-panel > :first-child {
  height: 100%;
  width: 100%;
}
.map-tools {
  display: grid;
  gap: 10px;
  position: absolute;
  left: 18px;
  top: 16px;
  z-index: 650;
}
.map-tools button,
.map-query {
  border: 1px solid #153b2e0d;
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 2px 12px #18383022;
  cursor: pointer;
  font-weight: 600;
}
.map-tools button {
  width: 44px;
  height: 44px;
  justify-content: center;
  border-radius: 14px;
}
.map-query {
  position: absolute;
  top: 22px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 650;
  border-radius: 24px;
  min-height: 42px;
  white-space: nowrap;
  padding: 0 16px;
  font-size: 14px;
  color: var(--brand);
}
.map-tools button:hover {
  background: var(--soft);
}
.sheet {
  background: var(--surface);
  grid-column: 1;
  grid-row: 2;
  min-height: 0;
  display: flex;
  flex-direction: column;
  z-index: 1;
  box-shadow: 6px 0 16px #1838300b;
}
.drag {
  display: none;
}
.spot-list {
  position: relative;
  overflow: auto;
  min-height: 0;
  padding: 16px 18px 24px;
  overscroll-behavior: contain;
  scrollbar-width: thin;
}
.range-detail {
  margin-bottom: 14px;
  font-size: 14px;
}
.list-footer {
  justify-content: center;
  flex-wrap: wrap;
  padding-block: 12px;
}
.more {
  width: 100%;
}
.first-place {
  padding: 50px 20px;
}
.first-place h2 {
  font-size: 17px;
  color: var(--ink);
}
.first-place p {
  font-size: 14px;
  line-height: 1.7;
}
.first-place .btn {
  margin: 4px;
}
.skeleton span {
  display: block;
  height: 235px;
  border-radius: 18px;
  background: var(--bg);
  margin-bottom: 18px;
}
@media (max-width: 899px) {
  .discover {
    height: calc(100dvh - 56px - 68px - env(safe-area-inset-bottom));
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto minmax(0, 1fr) minmax(0, 40%);
  }
  .discover-controls {
    padding: 10px 16px 0;
  }
  .search-link {
    height: 42px;
    font-size: 13px;
  }
  .discover-switches {
    height: 46px;
  }
  .map-panel {
    grid-row: 2;
    grid-column: 1;
    height: 100%;
  }
  .map-tools {
    top: 12px;
    left: 12px;
    right: auto;
    gap: 8px;
  }
  .map-tools button {
    height: 40px;
    width: 40px;
  }
  .map-query {
    top: 12px;
  }
  .sheet {
    grid-row: 3;
    border-radius: 22px 22px 0 0;
    box-shadow: 0 -6px 22px #18383017;
    overflow: hidden;
  }
  .drag {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 10px 18px 0;
    position: relative;
    font-size: 13px;
    touch-action: none;
  }
  .handle {
    width: 38px;
    height: 4px;
    border-radius: 4px;
    background: var(--line);
    position: absolute;
    top: 8px;
    left: calc(50% - 19px);
  }
  .spot-list {
    padding: 4px 14px 20px;
  }
  .discover.is-expanded .sheet {
    grid-row: 2/4;
    border-radius: 0;
  }
  .first-place {
    padding: 12px;
  }
}
</style>
