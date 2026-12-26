<script setup lang="ts">
import { computed, ref, watch, nextTick, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  Plus,
  Clock3,
  ArrowUpRight,
  Coins,
  Search,
  ClipboardList,
  Mail,
  X,
  LocateFixed,
  Route,
} from 'lucide-vue-next'
import { api, post } from '@/api/client'
import { type Visit, type Trip, type RoutePage, format, statusLabel, visitPin } from '@/api/visits'
import { minutes, modes, routeLeg } from '@/api/maps'
import { useApp } from '@/store'
import { instant } from '@/time'
import GeoMap, { type Viewport } from '@/components/GeoMap.vue'
import VisitPlace from './VisitPlace.vue'
import { zoneLabel } from './timing'
import TripPlanner from './TripPlanner.vue'
import DiscoveryLayout from '../places/DiscoveryLayout.vue'
import { useSpotList } from '../places/useSpotList'
import Modal from '@/components/Modal.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import type { Place, Page } from '@/types'

const app = useApp(),
  route = useRoute(),
  router = useRouter()
const personal = route.path === '/me/visits'
const scope = computed(() => (personal ? (route.query.scope === 'taken' ? 'taken' : 'posted') : 'open'))
const planner = ref(false)
const trip = ref<Trip>()
const tripPath = ref<RoutePage['path']>()
const lengthM = ref(0)
const duration = ref(0)
const detours = ref<Record<string, string>>({})
const checking = ref('')
async function detour(t: Visit) {
  const path = tripPath.value
  const mode = trip.value?.mode
  const { lat, lon } = t.place
  if (!path?.length || !mode || mode === 'demo' || lat == null || lon == null || checking.value) return
  const [y, x] = path[0],
    [ey, ex] = path[path.length - 1]
  checking.value = t.id
  try {
    const first = await routeLeg({ lat: y, lon: x }, { lat, lon }, mode)
    if (!alive || path !== tripPath.value) return
    const second = await routeLeg({ lat, lon }, { lat: ey, lon: ex }, mode)
    if (path !== tripPath.value) return
    if (!first.duration_s || !second.duration_s) throw new Error('暂无时间估计')
    const extra = first.duration_s + second.duration_s - duration.value
    detours.value[t.id] = extra > 0 ? '预计增加 ' + minutes(extra) + '，不含停留' : '预计无需额外绕行'
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    checking.value = ''
  }
}
const q = ref(String(route.query.q || '')),
  at = ref(String(route.query.at || '')),
  place = ref<Place | null>(null)
const list = ref<Visit[]>([]),
  loading = ref(false),
  error = ref(''),
  cursor = ref<string | null>(null)

const filters = ref(false)
const picker = ref<InstanceType<typeof PlacePicker>>()
const { container: results, selected, expanded, reveal, scrollTo } = useSpotList(!personal)
const locating = ref(false)
const mapFrame = ref(0)
const radius = ref(3000)
const area = ref<[number, number]>()
const mapView = ref<Viewport>()
const pending = ref(false)
const filterAt = ref('')
const filterRadius = ref(3000)
const positionLabel = computed(() =>
  trip.value
    ? '沿途 ' + trip.value.radius + ' m'
    : area.value
      ? '附近 ' + radius.value / 1000 + ' km'
      : place.value?.name || '全部地点',
)
const hasFilters = computed(() => !!(at.value || place.value || area.value || trip.value))
const pins = computed(() => list.value.filter((t) => t.place.id).map(visitPin))
let seq = 0
let alive = true
onBeforeUnmount(() => {
  alive = false
  seq++
})
async function load(more = false) {
  const request = ++seq
  error.value = ''
  loading.value = true
  if (!more) {
    list.value = []
    cursor.value = null
    tripPath.value = undefined
    lengthM.value = 0
    duration.value = 0
    detours.value = {}
  }
  try {
    const params = {
      scope: scope.value,
      limit: personal ? undefined : 40,
      q: q.value.trim(),
      at: at.value ? instant(at.value, 'Asia/Shanghai') : undefined,
      place_id: place.value?.id,
      cursor: cursor.value || undefined,
    }
    const search = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) if (v) search.set(k, String(v))
    const result = trip.value
      ? await post<RoutePage>('/visits/route', {
          start_id: trip.value.start.point ? undefined : trip.value.start.id,
          end_id: trip.value.end.point ? undefined : trip.value.end.id,
          start_point: trip.value.start.point,
          end_point: trip.value.end.point,
          mode: trip.value.mode,
          radius: trip.value.radius,
          limit: params.limit,
          at: params.at,
          q: params.q,
          cursor: params.cursor,
        })
      : area.value && scope.value === 'open'
        ? await post<Page<Visit>>('/visits/search', {
            ...params,
            scope: undefined,
            lat: area.value[0],
            lon: area.value[1],
            radius: radius.value,
          })
        : await api<Page<Visit>>('/visits?' + search)
    if (request !== seq) return
    list.value.push(...result.items)
    cursor.value = result.next_cursor ?? null
    if ('path' in result) {
      tripPath.value = result.path
      lengthM.value = result.length_m
      duration.value = result.duration_s ?? 0
    }
    if (!more) {
      mapFrame.value++
      if (!personal && !list.value.some((t) => t.id === selected.value))
        selected.value = list.value[0]?.id ?? ''
      scrollTo(0)
    }
  } catch (e) {
    if (request === seq) error.value = (e as Error).message
  } finally {
    if (request === seq) loading.value = false
  }
}

function resetMap(view?: Viewport) {
  pending.value = false
  mapView.value = view
  selected.value = ''
  expanded.value = false
}
function change(value: string) {
  if (!personal || value === scope.value) return
  area.value = undefined
  place.value = null
  at.value = ''
  q.value = ''
  resetMap()
  router.replace({ query: { scope: value } })
}
function apply(view?: Viewport) {
  resetMap(view || (area.value ? { center: area.value, zoom: 14 } : undefined))
  router.replace({
    query: {
      scope: scope.value,
      q: q.value || undefined,
      at: at.value || undefined,
      place_id: place.value?.id,
    },
  })
  load()
}
function choosePlace(value: Place | null) {
  picker.value?.close()
  trip.value = undefined
  place.value = value
  area.value = undefined
  apply()
}
function planTrip(value?: Trip) {
  planner.value = false
  area.value = undefined
  place.value = null
  trip.value = value
  apply()
}
function clearTime() {
  at.value = ''
  apply()
}
function openFilters() {
  filterAt.value = at.value
  filterRadius.value = radius.value
  filters.value = true
}
function applyFilters(clear = false) {
  at.value = clear ? '' : filterAt.value
  radius.value = clear ? 3000 : filterRadius.value
  filters.value = false
  if (clear) {
    q.value = ''
    choosePlace(null)
  } else apply()
}
function moved(view: Viewport) {
  mapView.value = view
  pending.value = !personal && !trip.value
}
function searchArea() {
  if (!mapView.value) return
  place.value = null
  area.value = mapView.value.center
  apply(mapView.value)
}
function locate() {
  picker.value?.close()
  if (!navigator.geolocation || !window.isSecureContext) {
    app.toast('无法定位，请在地图上手动选区', 'error')
    return
  }
  locating.value = true
  const request = seq
  navigator.geolocation.getCurrentPosition(
    (p) => {
      locating.value = false
      if (!alive || request !== seq || scope.value !== 'open') return
      area.value = [p.coords.latitude, p.coords.longitude]
      trip.value = undefined
      place.value = null
      apply()
    },
    () => {
      locating.value = false
      if (alive) app.toast('定位未授权，可手选地点或拖动地图筛选', 'error')
    },
    { timeout: 8000 },
  )
}
function focusPlace(id: string, center: [number, number]) {
  // Recenter without changing the search radius or replacing the current results.
  pending.value = false
  mapView.value = { center, zoom: 15 }
  mapFrame.value++
  reveal(id, true)
}
function remember() {
  const view = mapView.value
  history.replaceState(
    {
      ...history.state,
      visitScroll: results.value?.scrollTop,
      visitView: view && { center: [...view.center], zoom: view.zoom },
      visitArea: area.value?.slice(),
      visitRadius: radius.value,
      visitCount: list.value.length,
      visitSelection: selected.value,
      visitPending: pending.value,
      visitExpanded: expanded.value,
      visitPath: route.fullPath,
      visitTrip: trip.value && JSON.parse(JSON.stringify(trip.value)),
    },
    '',
  )
}
watch(
  scope,
  async (value, old) => {
    if (value !== 'open' && !app.requireLogin()) return
    const saved = history.state
    const restore = !old && saved?.visitPath === route.fullPath && saved.visitCount
    if (!old && route.query.place_id) {
      try {
        const chosen = await api<Place>('/places/' + route.query.place_id)
        if (!alive || scope.value !== value) return
        place.value = chosen
      } catch {
        error.value = '地点暂不可用，请重新选择地点'
        return
      }
    }
    if (restore) {
      mapView.value = saved.visitView
      area.value = saved.visitArea
      radius.value = saved.visitRadius
      expanded.value = saved.visitExpanded
      pending.value = saved.visitPending
      if (!personal) trip.value = saved.visitTrip
    }
    await load()
    if (restore) {
      while (alive && cursor.value && !error.value && list.value.length < saved.visitCount) await load(true)
      await nextTick()
      if (list.value.some((t) => t.id === saved.visitSelection)) selected.value = saved.visitSelection
      scrollTo(saved.visitScroll)
    }
  },
  { immediate: true },
)
function observation(t: Visit) {
  const start = format(t.starts_at, t.timezone)
  const end = format(t.ends_at, t.timezone)
  return start.slice(5) + ' – ' + end.slice(start.slice(0, 10) === end.slice(0, 10) ? 11 : 5)
}
function deadline(t: Visit) {
  const open = t.status === 'open'
  const end = format(open ? t.next_action_at : t.due_at, t.timezone)
  const sameDay = end.slice(0, 10) === format(t.starts_at, t.timezone).slice(0, 10)
  return end.slice(sameDay ? 11 : 5) + (open ? ' 截单' : ' 交付截止')
}
</script>
<template>
  <DiscoveryLayout
    v-model:expanded="expanded"
    :mode="scope === 'open' ? 'visits' : scope"
    :personal="personal"
    @sort="change"
    :place-id="place?.id"
    :position-label="positionLabel"
    :has-filters="hasFilters"
    :pending="pending"
    :busy="loading"
    :locating="locating"
    :hide-location="scope !== 'open'"
    @pick="trip ? (planner = true) : picker?.open()"
    @filter="openFilters"
    @locate="locate"
    @search="searchArea"
  >
    <template #search>
      <form class="visit-search" @submit.prevent="apply()">
        <button type="submit" aria-label="搜索"><Search :size="18" /></button>
        <input
          v-model="q"
          aria-label="搜索地点或需求"
          type="search"
          placeholder="搜索地点、求助内容…"
          @search="!q && apply()"
        />
      </form>
    </template>
    <template #chips>
      <div v-if="hasFilters" class="row current-filters">
        <div v-if="trip" class="row trip-chip">
          <button class="grow" @click="planner = true">{{ trip.start.name }} → {{ trip.end.name }}</button>
          <button aria-label="清除路线" @click="planTrip()"><X :size="15" /></button>
        </div>
        <button v-if="area || place" class="chip active" @click="choosePlace(null)">
          {{ positionLabel }} <X :size="13" />
        </button>
        <button v-if="at" class="chip active" @click="clearTime">
          {{ at.slice(5).replace('T', ' ') }} <X :size="13" />
        </button>
      </div>
    </template>
    <template #map>
      <GeoMap
        :points="pins"
        :trip-path="tripPath"
        :center="mapView?.center"
        :zoom="mapView?.zoom"
        :frame="mapFrame"
        :origin="area"
        :active="selected"
        :follow-active="!personal"
        :moving="pending"
        @viewport="moved"
        @select="reveal"
        instant-zoom
      />
    </template>
    <div class="between visit-actions">
      <RouterLink v-if="personal" class="v-link" to="/visits">帮我看看</RouterLink>
      <button v-else class="btn sm trip-btn" @click="planner = true">
        <Route :size="16" />{{ trip ? '修改路线' : '顺路接单' }}
      </button>
      <div class="row">
        <RouterLink v-if="app.me" class="v-link wallet-link" to="/visits/wallet"
          ><Coins :size="16" />积分</RouterLink
        >
        <RouterLink v-if="app.config.visits_enabled" class="btn primary sm" to="/visits/new"
          ><Plus :size="16" />发需求</RouterLink
        >
      </div>
    </div>
    <div ref="results" class="spot-list" :aria-busy="loading">
      <p v-if="trip && lengthM" class="small muted trip-info">
        {{ trip.mode && trip.mode !== 'demo' ? '高德' + modes[trip.mode] : '武汉示例路线' }}约
        {{ (lengthM / 1000).toFixed(1) }} 公里{{ duration ? ' · ' + minutes(duration) : '' }} · 按途经顺序推荐
      </p>
      <p v-if="error" class="v-warn">{{ error }} <button @click="load()">重试</button></p>
      <article
        v-for="t in list"
        :id="'visit-' + t.id"
        :data-spot="t.id"
        :key="t.id"
        class="card v-task"
        :class="{ picked: selected === t.id }"
        :aria-current="selected === t.id ? 'true' : undefined"
      >
        <div class="between">
          <div class="row wrap small muted">
            <span class="v-tag" :data-status="t.status">{{ statusLabel[t.status] }}</span>
            <span v-if="t.place.sample_poi">高德地点 · 示例单</span>
            <span v-else-if="t.place.description?.endsWith('（示例地点）')">示例地点</span>
            <span v-if="t.thanked_at" class="reply-mark"
              ><Mail :size="13" /> {{ t.role === 'helper' ? '收到回信' : '已回信' }}</span
            >
            <span v-else>{{ t.questions.length }} 个问题</span>
            <span v-if="['open', 'claimed', 'observing'].includes(t.status)">{{ deadline(t) }}</span>
          </div>
          <strong v-if="!t.reward.amount" class="v-tag">免费互助</strong>
          <strong v-else class="v-amount">
            <Coins :size="15" />{{ t.reward.amount }} <small>模拟积分</small>
          </strong>
        </div>
        <h2>
          <RouterLink :to="'/visits/' + t.id" @click="remember">{{ t.title }}</RouterLink>
        </h2>
        <p class="small muted">
          <Clock3 :size="13" /> {{ observation(t) }} 观察 ·
          {{ zoneLabel(t.timezone) }}
          <span v-if="t.questions.some((x) => x.evidence === 'photo_or_detail')"> · 需图或说明</span>
        </p>
        <button
          v-if="trip && duration"
          class="chip detour"
          type="button"
          :disabled="!!checking || !!detours[t.id]"
          @click="detour(t)"
        >
          {{ detours[t.id] || (checking === t.id ? '正在估算…' : '估算途经此处的绕行时间') }}
        </button>
        <div class="between visit-foot">
          <VisitPlace
            :place="t.place"
            :distance="t.distance_m"
            :along-route="!!trip"
            @locate="focusPlace(t.id, $event)"
          />
          <span class="visit-cta"
            >{{ t.status === 'open' && t.role !== 'owner' ? '去看看' : '查看详情' }} <ArrowUpRight :size="14"
          /></span>
        </div>
      </article>
      <div v-if="!loading && !list.length && !error" class="v-empty">
        <ClipboardList :size="28" />
        <h3>
          {{
            trip
              ? '沿途暂时没有可接的需求'
              : personal && !hasFilters && !q
                ? scope === 'posted'
                  ? '还没有发布过需求'
                  : '还没有接过单'
                : '暂无匹配的需求'
          }}
        </h3>
        <p v-if="trip">可以修改路线或扩大搜索范围。</p>
        <p v-else-if="!personal">试试其他地点或时间，也可以发起一条新需求。</p>
        <button v-if="hasFilters || q" class="btn sm" @click="applyFilters(true)">清空筛选</button>
      </div>
      <button v-if="cursor" class="btn" :disabled="loading" @click="load(true)">加载更多</button>
      <p v-if="loading" class="small muted">正在查找…</p>
      <p class="small muted">免费互助或积分悬赏 · 模拟积分不可提现 · 无需消费</p>
    </div>
  </DiscoveryLayout>
  <TripPlanner v-if="planner" :trip="trip" @plan="planTrip" @close="planner = false" />
  <PlacePicker ref="picker" :model-value="place" public-only modal-only @update:model-value="choosePlace">
    <template #quick>
      <div class="row">
        <button class="chip" @click="choosePlace(null)">浏览全部</button>
        <button v-if="scope === 'open'" class="chip" @click="locate">
          <LocateFixed :size="15" />定位到我
        </button>
      </div>
    </template>
  </PlacePicker>
  <Modal v-model="filters" title="筛选求助内容">
    <div class="stack">
      <label class="field">观察时间（北京时间）<input v-model="filterAt" type="datetime-local" /></label>
      <label v-if="scope === 'open' && !trip" class="field"
        >附近搜索范围
        <select v-model.number="filterRadius">
          <option v-for="r in [1, 3, 5, 10]" :key="r" :value="r * 1000">{{ r }} 公里</option>
        </select>
      </label>
      <div class="row">
        <button class="btn" @click="applyFilters(true)">重置</button>
        <button class="btn primary grow" @click="applyFilters()">查看结果</button>
      </div>
    </div>
  </Modal>
</template>
<style scoped>
.detour {
  position: relative;
  z-index: 1;
  width: fit-content;
}
.visit-search {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  color: var(--muted);
  background: var(--bg);
  border: 1px solid var(--line);
  border-radius: 99px;
  height: 46px;
}
.visit-search:focus-within {
  border-color: var(--leaf);
  box-shadow: 0 0 0 3px var(--soft);
}
.visit-search button {
  color: var(--brand);
  padding: 0 10px 0 14px;
  height: 100%;
}
.visit-search input {
  border: 0;
  background: transparent;
  padding: 0 6px 0 0;
  min-width: 0;
  min-height: 0;
  height: 100%;
  font-size: 14px;
  color: var(--ink);
  outline: none;
  box-shadow: none;
}
.visit-actions {
  padding: 14px 16px 0;
}
.visit-actions .btn {
  min-height: 38px;
  border-radius: 99px;
}
.wallet-link {
  padding: 8px 4px;
  color: #83510d;
}
.wallet-link svg {
  fill: var(--sun);
}
.trip-btn,
.trip-chip {
  color: var(--brand);
  background: var(--soft);
  border-color: transparent;
  font-weight: 600;
}
.trip-chip {
  min-width: 0;
  padding: 4px 10px;
  border-radius: 14px;
  font-size: 13px;
}
.trip-chip .grow {
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
}
.trip-info {
  margin-bottom: 8px;
}
.v-task {
  padding: 14px;
  margin-bottom: 12px;
  gap: 8px;
  border-radius: 18px;
  overflow-wrap: anywhere;
}
.v-task h2 {
  font-size: 16px;
  line-height: 1.5;
}
.v-task .row {
  gap: 4px 8px;
}
.v-task .small {
  font-size: 12px;
}
.reply-mark {
  color: #86591c;
  font-weight: 650;
}
.v-task .v-tag {
  white-space: nowrap;
}
.v-task .v-amount {
  font-size: 15px;
  padding: 3px 8px;
}
.v-task .v-amount small {
  font-size: 12px;
}
.visit-foot {
  padding-top: 10px;
  border-top: 1px dashed color-mix(in srgb, var(--leaf) 20%, var(--line));
}
.visit-cta {
  color: var(--brand-strong);
  white-space: nowrap;
  font-size: 13px;
  font-weight: 600;
}
@media (max-width: 899px) {
  .visit-actions {
    padding: 2px 12px 8px;
  }
  .visit-search {
    height: 42px;
  }
  .visit-search input {
    font-size: 13px;
  }
  .v-task {
    padding: 11px 12px;
    gap: 6px;
  }
  .v-task h2 {
    font-size: 15px;
  }
  .v-empty {
    padding: 16px 4px;
  }
}
@media (max-width: 349px), (min-width: 540px) and (max-width: 699px) and (max-height: 520px) {
  .visit-actions,
  .visit-actions .row {
    gap: 5px;
  }
  .visit-actions {
    padding: 4px 8px;
    white-space: nowrap;
  }
  .visit-actions .btn,
  .visit-actions .v-link {
    font-size: 13px;
    gap: 4px;
    padding-inline: 7px;
  }
  .visit-search button {
    padding-inline: 8px 5px;
  }
}
</style>
