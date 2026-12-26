<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowUpRight, Compass, LocateFixed, MapPin, MessageCircleQuestion, Plus, X } from 'lucide-vue-next'
import { api, mediaUrl, post } from '@/api/client'
import { useApp } from '@/store'
import type { DiscoveryPost, Place, Topic } from '@/types'
import GeoMap, { type Viewport } from '@/components/GeoMap.vue'
import DiscoveryLayout from './DiscoveryLayout.vue'
import Modal from '@/components/Modal.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import TopicInput from '@/components/TopicInput.vue'
import RecordCard from '@/components/RecordCard.vue'
import type { Page } from './shared'

interface Discovery extends Page<DiscoveryPost> {
  range: Place | null
}
const app = useApp()
const route = useRoute()
const router = useRouter()
const sort = computed(() => (route.query.sort === 'latest' ? 'latest' : 'hot'))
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
const rows = ref<DiscoveryPost[]>([])
const cursor = ref<string | null>(null)
const busy = ref(false)
const locating = ref(false)
const error = ref('')
const nearbyView = ref<Viewport>()
const center = computed(() => nearbyView.value?.center)
const pendingView = ref<Viewport>()
const frame = ref(0)
const mapView = ref<Viewport>()
const lastNode = ref('')
const inView = ref(false)
const positionLabel = computed(() => {
  if (center.value) return '附近 ' + radius.value / 1000 + ' km'
  if (area.value) return area.value.name
  const names = new Set(rows.value.map((row) => row.place?.path?.[0]?.name).filter(Boolean))
  return names.size === 1 && !cursor.value ? [...names][0] || '全部地点' : '全部地点'
})
const points = computed(() => {
  const pinned = rows.value.flatMap((item) => {
    const p = item.place
    if (p?.kind !== 'place' || p.lat == null || p.lon == null) return []
    return [
      {
        id: item.id,
        name: p.name,
        placeId: p.id,
        lat: p.lat,
        lon: p.lon,
        author: item.author,
        body: item.body,
        kind: item.kind,
        photo: item.media_ids[0] ? mediaUrl(item.media_ids[0], true) : undefined,
      },
    ]
  })
  const site = area.value
  if (!pinned.length && site?.kind === 'place' && site.lat != null && site.lon != null) {
    return [{ id: site.id, name: site.name, lat: site.lat, lon: site.lon }]
  }
  return pinned
})
const hasFilters = computed(() => kind.value !== 'all' || selectedTopics.value.length > 0)
let generation = 0
let restoreTop = 0
let restoreCount = 0

async function load(more = false, preserve = false) {
  const request = ++generation
  busy.value = true
  error.value = ''
  const origin = center.value
  const params = {
    node_id: (!origin && nodeId.value) || undefined,
    sort: origin && sort.value === 'hot' ? 'distance' : sort.value,
    center: origin ? { lat: origin[0], lon: origin[1] } : undefined,
    radius_m: origin ? radius.value : undefined,
    kind: kind.value,
    topic_ids: selectedTopics.value.map((t) => t.id).filter(Boolean),
  }
  const count = preserve ? rows.value.length : restoreCount
  const incoming = more ? [...rows.value] : []
  let next = more ? cursor.value : null
  try {
    let result: Discovery
    do {
      result = await post<Discovery>('/discovery/feed', { ...params, limit: 40, cursor: next })
      if (request !== generation) return
      incoming.push(...result.items)
      next = result.next_cursor
    } while (next && incoming.length < count)
    rows.value = Array.from(new Map(incoming.map((row) => [row.id, row])).values())
    cursor.value = next
    area.value = result.range
    if (!more) {
      if (!preserve) {
        frame.value++
        if (!restoreCount) active.value = ''
      }
      if (!points.value.some((p) => p.id === active.value)) active.value = points.value[0]?.id || ''
      await nextTick()
      if (list.value) list.value.scrollTop = restoreTop
      restoreTop = 0
      restoreCount = 0
    }
  } catch (e) {
    if (request === generation) {
      error.value = (e as Error).message
      if (!more) {
        rows.value = []
        cursor.value = null
        area.value = null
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
  pendingView.value = undefined
  nearbyView.value = undefined
  mapView.value = undefined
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
      pendingView.value = undefined
      nearbyView.value = { center: [position.coords.latitude, position.coords.longitude], zoom: 14 }
      mapView.value = nearbyView.value
      load()
    },
    () => {
      locating.value = false
      app.toast('未取得位置，仍可在地图上选择区域', 'error')
    },
    { timeout: 8000, maximumAge: 60000 },
  )
}

function searchHere() {
  if (!pendingView.value || busy.value) return
  nearbyView.value = pendingView.value
  mapView.value = pendingView.value
  pendingView.value = undefined
  load()
}

function selectFromMap(id: string) {
  active.value = id
  if (id === area.value?.id) {
    router.push('/places/' + id)
    return
  }
  if (expanded.value) expanded.value = false
  nextTick(() => {
    const item = list.value?.querySelector<HTMLElement>('[data-spot="' + id + '"]')
    if (item && list.value) list.value.scrollTo({ top: item.offsetTop - 12, behavior: 'smooth' })
  })
}

function moved(view: Viewport) {
  pendingView.value = view
  mapView.value = view
}
function highlight(id: string) {
  if (!pendingView.value && points.value.some((point) => point.id === id)) active.value = id
}
function refresh() {
  if (inView.value && !busy.value) {
    restoreTop = list.value?.scrollTop || 0
    load(false, true)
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
    radius.value = state.radius ?? 3000
    expanded.value = !!state.expanded
    nearbyView.value = state.nearby
    pendingView.value = state.pending
    mapView.value = state.pending ?? state.nearby
    restoreCount = state.count ?? 0
  }
  load()
  window.addEventListener('focus', refresh)
})
function remember(event: MouseEvent) {
  const id = (event.target as Element).closest<HTMLElement>('[data-spot]')?.dataset.spot
  if (id) highlight(id)
  history.replaceState(
    {
      ...history.state,
      traceDiscovery: {
        id: active.value,
        user: app.me?.id ?? null,
        scroll: list.value?.scrollTop ?? 0,
        topics: selectedTopics.value.map((t) => ({ name: t.name, id: t.id })),
        kind: kind.value,
        expanded: expanded.value,
        radius: radius.value,
        pending: pendingView.value && { ...pendingView.value, center: [...pendingView.value.center] },
        nearby: nearbyView.value && { ...nearbyView.value, center: [...nearbyView.value.center] },
        count: rows.value.length,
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
  <DiscoveryLayout
    v-model:expanded="expanded"
    :mode="sort"
    :place-id="nodeId"
    :position-label="positionLabel"
    :has-filters="hasFilters"
    :pending="!!pendingView"
    :busy="busy"
    :nearby="!!center"
    :locating="locating"
    @pick="openPicker"
    @filter="openFilters"
    @locate="nearby"
    @add="addPlace"
    @search="searchHere"
    @sort="changeSort"
    @click.capture="remember"
  >
    <template #chips>
      <div v-if="hasFilters || center || nodeId" class="row wrap current-filters">
        <button v-if="center || nodeId" class="chip active" @click="chooseRange()">
          {{ positionLabel }} <X :size="13" />
        </button>
        <button v-if="hasFilters" class="chip active" @click="applyFilter(true)">
          {{ kind === 'review' ? '探店' : kind === 'note' ? '足迹' : '' }}
          {{ selectedTopics.map((t) => t.name).join(' · ') }} <X :size="13" />
        </button>
      </div> </template
    ><template #map>
      <GeoMap
        :points="points"
        :active="active"
        :frame="frame"
        :center="mapView?.center"
        :zoom="mapView?.zoom"
        :origin="center"
        :moving="!!pendingView"
        @select="selectFromMap"
        @viewport="moved"
      />
    </template>
    <div class="spot-list" ref="list" :aria-busy="busy">
      <div v-if="area" class="range-detail row between">
        <RouterLink :to="'/places/' + area.id"
          ><MapPin :size="15" />{{ area.name }}<ArrowUpRight :size="15"
        /></RouterLink>
      </div>
      <div v-if="busy && !rows.length" class="skeleton" aria-label="正在加载内容">
        <span></span><span></span>
      </div>
      <div v-if="error" class="empty">
        <p>{{ error }}</p>
        <button class="btn" @click="load()">重新加载</button>
      </div>
      <div v-else-if="!busy && !rows.length" class="empty first-place">
        <Compass :size="36" />
        <h2>这里还没有公开的帖子</h2>
        <p v-if="center || nodeId">可以换个范围，或分享一条新足迹。</p>
        <p v-else>搜索感兴趣的目的地，或分享一条新足迹。</p>
        <button v-if="hasFilters" class="btn" @click="applyFilter(true)">清除筛选</button>
        <button v-else-if="center || nodeId" class="btn" @click="chooseRange()">浏览全部</button>
        <RouterLink class="btn primary" to="/record"><Plus :size="16" />记录足迹</RouterLink>
      </div>
      <RecordCard
        v-for="row in rows"
        :key="row.id"
        :record="row"
        compact
        :selected="row.id === active"
        :data-spot="row.id"
        @mouseenter="highlight(row.id)"
        @focusin="highlight(row.id)"
      />
      <button v-if="cursor && !error" class="btn more" :disabled="busy" @click="load(true)">
        {{ busy ? '加载中…' : '加载更多' }}
      </button>
      <div v-else-if="rows.length && !busy" class="list-footer">
        <button class="btn" @click="addPlace"><Plus :size="16" />补录地点</button>
        <RouterLink :to="{ path: '/questions/new', query: { node_id: area?.id } }" class="btn"
          ><MessageCircleQuestion :size="16" />提个问题</RouterLink
        >
      </div>
    </div>
  </DiscoveryLayout>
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
  <Modal v-model="filtering" title="筛选内容">
    <div class="stack">
      <label class="field"
        >内容类型<select v-model="filterKind">
          <option value="all">所有记录</option>
          <option value="review">探店</option>
          <option value="note">足迹</option>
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
</template>

<style scoped>
.range-detail a,
.list-footer {
  display: flex;
  align-items: center;
  gap: 8px;
}
.range-detail a {
  color: var(--brand);
}
.spot-list .record-card {
  margin-bottom: 12px;
}
.range-detail a {
  min-height: 34px;
  overflow-wrap: anywhere;
}
.range-detail a:last-child {
  flex: none;
  max-width: 100%;
}
.range-detail {
  margin-bottom: 8px;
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
  height: 144px;
  border-radius: 18px;
  background: var(--bg);
  margin-bottom: 18px;
}

@media (max-width: 899px) {
  .first-place {
    padding: 12px;
  }
  .spot-list .record-card {
    margin-bottom: 10px;
  }
}
</style>
