<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { isNavigationFailure, NavigationFailureType, useRoute, useRouter } from 'vue-router'
import {
  ArrowUpRight,
  ArrowLeft,
  Dices,
  Shuffle,
  Compass,
  LocateFixed,
  Scan,
  MapPin,
  MessageCircleQuestion,
  Plus,
  X,
} from 'lucide-vue-next'
import { api, mediaUrl } from '@/api/client'
import { useApp } from '@/store'
import type { DiscoveryPost, Engagement, Place, Topic } from '@/types'
import GeoMap, { type Viewport } from '@/components/GeoMap.vue'
import DiscoveryLayout from './DiscoveryLayout.vue'
import { useSpotList } from './useSpotList'
import Modal from '@/components/Modal.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import TopicInput from '@/components/TopicInput.vue'
import RecordCard from '@/components/RecordCard.vue'
import type { Page } from './shared'
import { countdown, freshLabel, markRead, readHistory, useMomentClock } from './freshness'
import { hasExpired, useExpiry } from '../records/expiry'
import { recordPreview } from '../records/shared'
import { canVisit, chooseStops } from './stroll'
import StreetWalk from './StreetWalk.vue'
import SpotGroup from './SpotGroup.vue'
import SignalBoard from './SignalBoard.vue'

interface Discovery extends Page<DiscoveryPost> {
  range: Place | null
}
const app = useApp()
const route = useRoute()
const router = useRouter()
const sort = computed(() => {
  if (route.query.sort === 'nearby') return 'nearby'
  return route.query.sort === 'latest' ? 'latest' : 'hot'
})
const nearby = computed(() => sort.value === 'nearby')
const campus = computed(() => app.config.nearby_demo)
const nodeId = computed(() =>
  !nearby.value && typeof route.query.node_id === 'string' ? route.query.node_id : '',
)
const picker = ref<InstanceType<typeof PlacePicker>>()
const { container: list, selected: active, expanded, reveal, scrollTo } = useSpotList()
const area = ref<Place | null>(null)
const home = ref<Place | null>(null)
const lastNode = ref('')
const filtering = ref(false)
const filters = ref<Topic[]>([])
const filterKind = ref('all')
const range = ref(3000)
const distances = [500, 1000, 3000, 5000]
const regularFilters = ref({ kind: 'all', topics: [] as Topic[], radius: 3000 })
const nearbyFilters = ref({ kind: 'note', topics: [] as Topic[], radius: 500 })
const applied = computed(() => (nearby.value ? nearbyFilters.value : regularFilters.value))
const defaultKind = computed(() => (nearby.value ? 'note' : 'all'))
const hasFilters = computed(() => applied.value.kind !== defaultKind.value || applied.value.topics.length > 0)
const nextRadius = computed(() => distances.find((meters) => meters > applied.value.radius))
const rows = ref<DiscoveryPost[]>([])
const groupIds = ref<string[]>([])
const groupPosts = computed(() => {
  const ids = new Set(groupIds.value)
  return ids.size ? rows.value.filter((row) => ids.has(row.id)) : []
})
const busy = ref(false)
const locating = ref(false)
const read = shallowRef(readHistory(app.me?.id))
const walkIds = ref<string[]>([])
const candidates = computed(() => rows.value.filter(canVisit))
const stops = computed(() => {
  const byId = new Map(candidates.value.map((item) => [item.id, item]))
  return walkIds.value.map((id) => byId.get(id)).filter((item) => !!item)
})
const walkRequested = computed(() => route.query.view === 'stroll')
const walking = computed(() => walkRequested.value && stops.value.length > 0)
const stop = computed(() => stops.value.find((item) => item.id === active.value) || stops.value[0])
const walkCenter = computed<Viewport['center'] | undefined>(() => {
  const place = stop.value?.place
  return place ? [place.lat, place.lon] : undefined
})
const launch = ref<HTMLButtonElement>()
const closeWalk = ref<HTMLButtonElement>()
const playing = ref(false)

function updateEngagement(id: string, state: Omit<Engagement, 'comment_count'>) {
  const index = rows.value.findIndex((row) => row.id === id)
  const row = rows.value[index]
  if (row && row.kind !== 'question') rows.value[index] = { ...row, ...state }
}
function shuffleWalk() {
  playing.value = false
  const ids = chooseStops(candidates.value, walkIds.value, wasRead)
  walkIds.value = ids
  if (ids.length) active.value = ids[0]
}
function beginWalk() {
  savePosition()
  shuffleWalk()
  router.push({ query: { ...route.query, view: 'stroll' }, state: { fromDiscovery: true } })
}
function endWalk() {
  if (history.state?.fromDiscovery) router.back()
  else router.replace({ query: { ...route.query, view: undefined } })
}
watch([walkRequested, candidates, busy], ([requested, items, loading]) => {
  if (!requested || loading) return
  if (items.length < 2) {
    if (!locating.value && (!nearby.value || anchor.value)) endWalk()
    return
  }
  if (stops.value.length < 2) shuffleWalk()
  else active.value = stop.value.id
})
watch(walking, async (enabled) => {
  if (enabled) {
    await nextTick()
    closeWalk.value?.focus({ preventScroll: true })
  } else {
    playing.value = false
    await reveal(active.value)
    launch.value?.focus({ preventScroll: true })
  }
})
watch(
  () => (walking.value ? stop.value?.id : undefined),
  (id) => {
    if (!id) return
    read.value = markRead(app.me?.id, id, stop.value.version)
    savePosition()
  },
)
const clock = useMomentClock()
// Public timestamps have 10-minute precision. The selected pin's countdown can
// update more often without rebuilding markers or dismissing an open cluster.
const publishedClock = computed(() => Math.floor(clock.value / 600000) * 600000)
function wasRead(post: DiscoveryPost) {
  return post.kind !== 'question' && read.value.get(post.id) === post.version
}
const cursor = ref<string | null>(null)
const locationError = ref('')
const error = ref('')
// The radius stays anchored while the map moves. Only an explicit area search moves it.
interface Anchor {
  center: Viewport['center']
  label: string
}
const anchor = shallowRef<Anchor>()
const mapView = shallowRef<Viewport>()
const pendingView = shallowRef<Viewport>()
const zoomView = shallowRef<Viewport>()
const frame = ref(0)
const entrance = ref(0)
let inView = false
let locationRequest = 0
let zoomTimer = 0
let request: AbortController | undefined
let restoreTop = 0
let restoreCount = 0
function distanceLabel(meters: number) {
  return meters < 1000 ? meters + ' 米' : meters / 1000 + ' 公里'
}
const positionLabel = computed(() => {
  if (nearby.value) return anchor.value?.label || (locating.value ? '定位中…' : '选择地点')
  if (zoomView.value && (anchor.value || !nodeId.value)) return '地图视野'
  if (anchor.value) return '附近 ' + distanceLabel(applied.value.radius)
  if (area.value) return area.value.name
  const names = new Set(rows.value.map((row) => row.place?.path?.[0]?.name).filter(Boolean))
  return names.size === 1 && !cursor.value ? [...names][0] || '全部地点' : '全部地点'
})
const areaChip = computed(() => {
  if (!anchor.value) return positionLabel.value
  if (zoomView.value) return anchor.value.label
  const label = anchor.value.label + ' · ' + distanceLabel(applied.value.radius)
  return sort.value === 'hot' ? label + ' · 距离优先' : label
})
const kindLabels: Record<string, string> = { note: '足迹', review: '探店', all: '所有记录' }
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
        body: recordPreview(item, '在这里留下了足迹'),
        read: wasRead(item),
        fresh: item.kind !== 'question' && !!freshLabel(item.published_at, publishedClock.value),
        get remaining() {
          return item.kind === 'question' ? '' : countdown(item.expires_at, clock.value)
        },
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
function cancelLoad() {
  clearTimeout(zoomTimer)
  request?.abort()
  busy.value = false
}
function clearResults() {
  cancelLoad()
  rows.value = []
  groupIds.value = []
  active.value = ''
  cursor.value = null
  area.value = null
  error.value = ''
  restoreCount = 0
  restoreTop = 0
}
async function load(more = false, preserve = false) {
  cancelLoad()
  if (nearby.value && !anchor.value) return
  request = new AbortController()
  const { signal } = request
  busy.value = true
  error.value = ''
  const bounds = zoomView.value?.bounds
  const origin = bounds ? undefined : anchor.value?.center
  const params = {
    node_id: (!anchor.value && nodeId.value) || undefined,
    sort: origin && sort.value === 'hot' ? 'distance' : sort.value,
    center: origin ? { lat: origin[0], lon: origin[1] } : undefined,
    radius_m: origin ? applied.value.radius : undefined,
    bounds,
    kind: applied.value.kind,
    topic_ids: applied.value.topics.map((t) => t.id).filter(Boolean),
  }
  const count = preserve ? rows.value.length : restoreCount
  const scroll = restoreTop
  restoreCount = 0
  restoreTop = 0
  const incoming = more ? [...rows.value] : []
  let next = more ? cursor.value : null
  try {
    let result: Discovery
    do {
      result = await api<Discovery>('/discovery/feed', {
        method: 'POST',
        signal,
        body: JSON.stringify({ ...params, limit: 40, cursor: next }),
      })
      if (signal.aborted) return
      incoming.push(...result.items)
      next = result.next_cursor
    } while (next && incoming.length < count)
    rows.value = Array.from(new Map(incoming.map((row) => [row.id, row])).values())
    cursor.value = next
    area.value = result.range
    if (!more) {
      if (!preserve) {
        frame.value++
        if (!count && !zoomView.value) entrance.value++
        if (!count) active.value = ''
      }
      if (!rows.value.some((row) => row.id === active.value))
        active.value = rows.value[0]?.id || points.value[0]?.id || ''
      await nextTick()
      if (signal.aborted) return
      if (!walkRequested.value) scrollTo(scroll)
    }
  } catch (e) {
    if (signal.aborted) return
    if (!more) clearResults()
    error.value = (e as Error).message
  } finally {
    if (!signal.aborted) busy.value = false
  }
}

function replayPins() {
  if (!busy.value && !walking.value && !pendingView.value && points.value.length) {
    expanded.value = false
    entrance.value++
  }
}
// A second tap on Home can resolve to the exact same route. Replay only on
// that deliberate navigation, never on a focus refresh or return from detail.
const stopHomeTap = router.afterEach((to, from, failure) => {
  if (to.fullPath !== '/home/discover' || from.path !== to.path) return
  if (failure && !isNavigationFailure(failure, NavigationFailureType.duplicated)) return
  if (!from.query.node_id && !from.query.view && (!from.query.sort || from.query.sort === 'hot')) replayPins()
})
function changeSort(id: string) {
  if (sort.value === id) return replayPins()
  router.replace({
    query: {
      ...route.query,
      sort: id,
      demo: undefined,
      node_id: id === 'nearby' ? undefined : nodeId.value || undefined,
    },
  })
}
function clearView() {
  clearTimeout(zoomTimer)
  zoomView.value = undefined
  pendingView.value = undefined
  mapView.value = undefined
}
function cancelLocation() {
  locationRequest++
  locating.value = false
  locationError.value = ''
}
function chooseRange(placeId = '') {
  picker.value?.close()
  cancelLocation()
  clearView()
  anchor.value = undefined
  if (nearby.value) return changeSort('hot')
  if (nodeId.value === placeId) return load()
  if (nodeId.value) lastNode.value = nodeId.value
  router.replace({ query: { ...route.query, node_id: placeId || undefined } })
}
function choosePlace(place: Place | null) {
  if (!nearby.value || !place) return chooseRange(place?.id)
  if (place.lat == null || place.lon == null) {
    app.toast('这里还没有坐标，请选择一个有地图位置的地点', 'error')
    return
  }
  setAnchor({ center: [place.lat, place.lon], label: place.name })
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
  filters.value = [...applied.value.topics]
  filterKind.value = applied.value.kind
  range.value = applied.value.radius
  filtering.value = true
}
function applyFilter(clear = false) {
  if (!clear && filters.value.some((t) => !t.id)) {
    app.toast('请选择已收录的主题来筛选', 'error')
    return
  }
  applied.value.topics = clear ? [] : filters.value
  applied.value.kind = clear ? defaultKind.value : filterKind.value
  if (!nearby.value && !zoomView.value) applied.value.radius = clear ? 3000 : range.value
  filtering.value = false
  load()
}
function changeRadius(meters: number) {
  if (meters === applied.value.radius) return
  applied.value.radius = meters
  clearResults()
  clearView()
  load()
}
function setAnchor(value: Anchor, view?: Viewport) {
  picker.value?.close()
  cancelLocation()
  clearResults()
  clearView()
  anchor.value = value
  mapView.value = view
  expanded.value = false
  load()
}
function sampleLocation() {
  const site = campus.value
  if (!site) return
  nearbyFilters.value = { kind: 'note', topics: [], radius: 500 }
  setAnchor({ center: [site.lat, site.lon], label: '示例·' + site.name })
}
function locate() {
  picker.value?.close()
  const token = ++locationRequest
  function failed(message: string) {
    if (token !== locationRequest) return
    locating.value = false
    if (nearby.value && !anchor.value) locationError.value = message
    else app.toast(message, 'error')
  }
  locationError.value = ''
  if (!navigator.geolocation || !window.isSecureContext) {
    failed('此浏览器无法定位，可以手动选择地点')
    return
  }
  locating.value = true
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      if (token !== locationRequest) return
      const center: Viewport['center'] = [coords.latitude, coords.longitude]
      setAnchor({ center, label: '我的位置' }, nearby.value ? undefined : { center, zoom: 14 })
    },
    ({ code }) => failed(code === 1 ? '位置权限未开启' : '暂时无法获取位置'),
    { timeout: 8500, maximumAge: 45000, enableHighAccuracy: nearby.value },
  )
}
function searchHere() {
  const view = pendingView.value
  if (!view || busy.value) return
  setAnchor({ center: view.center, label: '地图中心' }, nearby.value ? undefined : view)
}
function selectFromMap(id: string) {
  groupIds.value = []
  if (walking.value) {
    playing.value = false
    active.value = id
    return
  }
  if (id === area.value?.id) router.push('/places/' + id)
  else {
    const post = rows.value.find((row) => row.id === id)
    if (post && post.kind !== 'question') read.value = markRead(app.me?.id, id, post.version)
    reveal(id)
  }
}
function resetZoom() {
  clearView()
  load()
}
function moved(view: Viewport) {
  if (walking.value) return
  if (view.reset) {
    if (zoomView.value) resetZoom()
    else clearView()
    return
  }
  mapView.value = view
  if (sort.value === 'hot' && view.bounds && (view.zoomChanged || (zoomView.value && busy.value))) {
    // A wheel or pinch gesture can produce several zoom events. Only fetch the settled viewport.
    cancelLoad()
    pendingView.value = undefined
    zoomView.value = view
    busy.value = true
    zoomTimer = window.setTimeout(() => load(), 220)
    return
  }
  if (nearby.value && view.zoomChanged && !pendingView.value && anchor.value) return
  pendingView.value = view
}
function highlight(id: string) {
  if (!pendingView.value && active.value !== id && points.value.some((point) => point.id === id))
    active.value = id
}
function refresh() {
  if (inView && !busy.value && !locating.value && (!nearby.value || anchor.value)) {
    restoreTop = list.value?.scrollTop || 0
    load(false, true)
  }
}
useExpiry(
  () => rows.value.filter((item) => item.kind !== 'question'),
  () => {
    rows.value = rows.value.filter((item) => item.kind === 'question' || !hasExpired(item))
    if (!rows.value.some((item) => item.id === active.value)) active.value = rows.value[0]?.id || ''
    refresh()
  },
)
watch([nodeId, sort, () => app.me?.id], ([, mode, actor], [, previousMode, previousActor]) => {
  cancelLocation()
  clearResults()
  clearView()
  if (mode === 'nearby' || previousMode === 'nearby' || actor !== previousActor) anchor.value = undefined
  if (mode === 'nearby') locate()
  else load()
})
onMounted(() => {
  inView = true
  const state = history.state?.traceDiscovery
  if (state && state.path === route.fullPath && state.user === (app.me?.id ?? null)) {
    active.value = state.id
    if (walkRequested.value && Array.isArray(state.stops)) walkIds.value = state.stops
    restoreTop = state.scroll
    Object.assign(applied.value, state.filters)
    expanded.value = !!state.expanded
    anchor.value = state.anchor
    pendingView.value = state.pending
    zoomView.value = state.zoom
    mapView.value = state.view
    restoreCount = state.count
  }
  if (nearby.value && !anchor.value) {
    if (campus.value && route.query.demo === 'campus') sampleLocation()
    else locate()
  } else load()
  window.addEventListener('focus', refresh)
})
function remember(event: MouseEvent) {
  const id = (event.target as Element).closest<HTMLElement>('[data-spot]')?.dataset.spot
  if (id) highlight(id)
  if ((event.target as Element).closest('a, .engagement')) savePosition()
}
function savePosition() {
  history.replaceState(
    {
      ...history.state,
      traceDiscovery: {
        path: route.fullPath,
        id: active.value,
        stops: walking.value ? [...walkIds.value] : undefined,
        user: app.me?.id ?? null,
        scroll: list.value?.scrollTop ?? 0,
        filters: { ...applied.value, topics: applied.value.topics.map((t) => ({ name: t.name, id: t.id })) },
        expanded: expanded.value,
        anchor: anchor.value,
        pending: pendingView.value,
        zoom: zoomView.value,
        view: mapView.value,
        count: rows.value.length,
      },
    },
    '',
  )
}
onBeforeUnmount(() => {
  inView = false
  stopHomeTap()
  cancelLocation()
  cancelLoad()
  window.removeEventListener('focus', refresh)
})
</script>

<template>
  <Teleport defer to="#discovery-actions">
    <button
      v-if="!walking && !pendingView && candidates.length > 1"
      ref="launch"
      class="walk-launch"
      type="button"
      :disabled="busy"
      @click="beginWalk"
    >
      <Dices :size="18" />随心逛
    </button>
  </Teleport>
  <DiscoveryLayout
    v-model:expanded="expanded"
    :strolling="walking"
    @keydown.esc="walking && endWalk()"
    :mode="sort"
    :place-id="nodeId"
    :position-label="positionLabel"
    :has-filters="hasFilters"
    :pending="!!pendingView"
    :busy="busy"
    :locating="locating"
    @pick="openPicker"
    @filter="openFilters"
    @locate="locate"
    @add="addPlace"
    @search="searchHere"
    @sort="changeSort"
    @click.capture="remember"
  >
    <template #walk-heading>
      <div class="walk-bar">
        <button ref="closeWalk" type="button" @click="endWalk"><ArrowLeft :size="18" />列表</button>
        <strong>街角漫游</strong>
        <button type="button" :disabled="candidates.length < 2" @click="shuffleWalk">
          <Shuffle :size="16" />换一组
        </button>
      </div>
    </template>
    <template #chips>
      <div v-if="nearby" class="nearby-options">
        <div class="radii" role="group" aria-label="附近范围">
          <button
            v-for="meters in distances"
            :key="meters"
            type="button"
            :aria-pressed="applied.radius === meters"
            @click="changeRadius(meters)"
          >
            {{ distanceLabel(meters) }}
          </button>
        </div>
        <SignalBoard
          v-if="anchor"
          :center="anchor.center"
          :label="anchor.label"
          :radius="applied.radius"
          :initial="route.query.signals === '1'"
          @navigate="savePosition"
        />
      </div>
      <div v-if="hasFilters || (!nearby && (anchor || nodeId))" class="row wrap current-filters">
        <button v-if="!nearby && (anchor || nodeId)" class="chip active" @click="chooseRange()">
          {{ areaChip }} <X :size="13" />
        </button>
        <button v-if="hasFilters" class="chip active" @click="applyFilter(true)">
          {{ applied.kind !== defaultKind ? kindLabels[applied.kind] : '' }}
          {{ applied.topics.map((t) => t.name).join(' · ') }} <X :size="13" />
        </button>
      </div>
    </template>
    <template #map>
      <GeoMap
        :class="{ 'walk-map': walking }"
        :points="walking ? points.filter((point) => walkIds.includes(point.id)) : points"
        follow-active
        :limit-pins="!walking"
        :entrance="walking ? undefined : entrance"
        :active="active"
        :frame="walking ? undefined : frame"
        :center="walking ? walkCenter : (mapView?.center ?? anchor?.center)"
        :zoom="walking ? 15 : mapView?.zoom"
        :origin="walking ? undefined : anchor?.center"
        :radius-meters="!walking && nearby && anchor ? applied.radius : undefined"
        :moving="!!pendingView"
        @select="selectFromMap"
        @posts="groupIds = $event"
        @viewport="moved"
      />
    </template>
    <StreetWalk
      v-if="walking"
      v-model:playing="playing"
      :stops="stops"
      :current="stop"
      @visit="active = $event"
      @change="updateEngagement"
      @shuffle="shuffleWalk"
    />
    <div v-show="!walking" class="spot-list" ref="list" :aria-busy="busy">
      <div v-if="zoomView" class="zoom-range between">
        <span role="status">{{ busy ? '正在查找这片区域…' : '当前地图范围' }}</span>
        <button @click="resetZoom"><Scan :size="15" />返回原范围</button>
      </div>
      <div v-else-if="area" class="range-detail row between">
        <RouterLink :to="'/places/' + area.id"
          ><MapPin :size="15" />{{ area.name }}<ArrowUpRight :size="15"
        /></RouterLink>
      </div>
      <div v-if="busy && !rows.length" class="skeleton" aria-label="正在加载内容">
        <span></span><span></span>
      </div>
      <div v-if="nearby && !anchor" class="empty first-place location-prompt" role="status">
        <LocateFixed :size="30" :class="{ spin: locating }" />
        <h2>{{ locating ? '正在获取你的位置…' : locationError || '选择一个中心点' }}</h2>
        <p v-if="!locating">可以选一个地点，或移动地图后搜索此区域。</p>
        <div class="row wrap prompt-actions">
          <button v-if="!locating" class="btn sm primary" @click="locate">重新定位</button>
          <button class="btn sm" @click="openPicker">选择地点</button>
          <button v-if="campus" class="btn sm sample-location" @click="sampleLocation">
            体验{{ campus.label }}
          </button>
        </div>
      </div>
      <div v-else-if="error" class="empty">
        <p>{{ error }}</p>
        <button class="btn" @click="load()">重新加载</button>
      </div>
      <div v-else-if="!busy && !rows.length && nearby" class="empty first-place">
        <Compass :size="30" />
        <h2>
          {{ distanceLabel(applied.radius) }}内暂时没有符合条件的公开{{
            applied.kind === 'note' ? '足迹' : '帖子'
          }}
        </h2>
        <div class="row wrap prompt-actions">
          <button v-if="nextRadius" class="btn primary sm" @click="changeRadius(nextRadius)">
            扩大到 {{ distanceLabel(nextRadius) }}
          </button>
          <button v-if="hasFilters" class="btn sm" @click="applyFilter(true)">清除筛选</button>
          <button v-else class="btn sm" @click="openPicker">换个地点</button>
          <button v-if="campus" class="btn sm sample-location" @click="sampleLocation">
            体验{{ campus.label }}
          </button>
        </div>
      </div>
      <div v-else-if="!busy && !rows.length" class="empty first-place">
        <Compass :size="36" />
        <h2>这里还没有公开的帖子</h2>
        <p v-if="anchor || nodeId || zoomView">可以换个范围，或分享一条新足迹。</p>
        <p v-else>搜索感兴趣的目的地，或分享一条新足迹。</p>
        <button v-if="hasFilters" class="btn" @click="applyFilter(true)">清除筛选</button>
        <button v-else-if="anchor || nodeId" class="btn" @click="chooseRange()">浏览全部</button>
        <RouterLink class="btn primary" to="/record"><Plus :size="16" />记录足迹</RouterLink>
      </div>
      <RecordCard
        v-for="row in rows"
        :class="{ 'nearby-card': nearby }"
        :key="row.id"
        :record="row"
        compact
        :selected="row.id === active"
        :read="wasRead(row)"
        :data-spot="row.id"
        @change="updateEngagement(row.id, $event)"
        @mousemove="($event.movementX || $event.movementY) && highlight(row.id)"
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
  <SpotGroup
    v-if="groupPosts.length"
    :posts="groupPosts"
    :active="active"
    @select="selectFromMap"
    @close="groupIds = []"
  />
  <PlacePicker ref="picker" :model-value="area" modal-only public-only @update:model-value="choosePlace">
    <template #quick>
      <div class="row wrap">
        <button class="chip" @click="chooseRange()">浏览全部</button>
        <button class="chip" @click="locate"><LocateFixed :size="15" />定位到我</button>
        <button v-if="nearby && campus" class="chip sample-location" @click="sampleLocation">
          体验{{ campus.label }}
        </button>
        <button
          v-if="home && (!nearby || (home.lat != null && home.lon != null))"
          class="chip"
          @click="choosePlace(home)"
        >
          常驻地 · {{ home.name }}
        </button>
        <button v-if="!nearby && lastNode && lastNode !== nodeId" class="chip" @click="chooseRange(lastNode)">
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
      <label v-if="!nearby && anchor && !zoomView" class="field"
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
.walk-launch {
  position: relative;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 14px;
  min-height: 44px;
  color: var(--brand-strong);
  isolation: isolate;
  font-weight: 750;
  font-size: 14px;
}
.walk-launch::before {
  content: '';
  position: absolute;
  inset: 5px 0;
  background: var(--soft);
  border-radius: 24px;
  z-index: -1;
}
.walk-launch svg {
  transform: rotate(9deg);
  transition: transform 0.24s;
}
.walk-launch:active svg,
.walk-launch:hover svg {
  transform: rotate(-18deg) scale(1.12);
}
.walk-map :deep(.pin-preview) {
  display: none;
}
.walk-bar {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  padding: 3px 12px;
  font-size: 17px;
}
.walk-bar button {
  display: inline-flex;
  align-items: center;
  justify-self: start;
  min-height: 44px;
  font-size: 14px;
  font-weight: 650;
  gap: 5px;
  color: var(--brand-strong);
}
.walk-bar button:last-child {
  justify-self: end;
}
@media (min-width: 900px) {
  .walk-launch::before {
    inset: 0;
    background: var(--surface);
    box-shadow: var(--shadow);
  }
}
.nearby-options {
  display: flex;
  gap: 7px;
  margin-bottom: 12px;
}
.radii {
  display: flex;
  min-width: 0;
  flex: 1;
  padding: 3px;
  border-radius: 22px;
  background: var(--bg);
}
.radii button {
  flex: 1;
  white-space: nowrap;
  min-height: 34px;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  border-radius: 20px;
  transition:
    color 0.15s,
    background 0.15s,
    box-shadow 0.15s;
}
.radii button:hover {
  color: var(--brand);
}
.radii button[aria-pressed='true'] {
  background: white;
  color: var(--brand-strong);
  font-weight: 800;
  box-shadow: 0 1px 5px #203d2421;
}
.zoom-range {
  margin: 0 3px 10px;
  gap: 6px;
  font-size: 13px;
  color: var(--muted);
}
.zoom-range button {
  color: var(--brand);
  font-weight: 650;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 32px;
}
.prompt-actions {
  justify-content: center;
  gap: 7px;
}
.prompt-actions .btn {
  margin: 0;
}
.sample-location {
  background: var(--soft);
  color: var(--brand);
  border-color: transparent;
}
@media (max-width: 899px) {
  .nearby-options {
    margin-bottom: 8px;
  }
  .radii button {
    min-height: 31px;
  }
}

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
.spot-list .nearby-card :deep(.summary p) {
  -webkit-line-clamp: 3;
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
  background: var(--surface);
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
