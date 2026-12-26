<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { latLng } from 'leaflet'
import regions from 'china-division/dist/pc.json'
import { buildTrail, type RoutePoint } from '@/components/footprints'
import {
  ArrowRight,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  CircleDashed,
  Compass,
  Flame,
  Footprints,
  Globe2,
  MapPin,
  PencilLine,
  SlidersHorizontal,
  Timer,
  X,
} from 'lucide-vue-next'
import GeoMap from '@/components/GeoMap.vue'
import Modal from '@/components/Modal.vue'
import { mediaUrl } from '@/api/client'
import { recordPreview } from '../records/shared'
import {
  dayLength,
  dayOf,
  minutesLabel,
  newPlaceIds,
  shift,
  spotsOf,
  useJournal,
  within,
  type Entry,
  type Period,
  type Spot,
} from './journal'
import RevisitShelf from './RevisitShelf.vue'
import './life.css'

const route = useRoute()
const { entries, loading, error, load, today } = useJournal()
const modes = [
  { key: 'places', label: '足迹', icon: Footprints },
  { key: 'visits', label: '到访热力', icon: Flame },
  { key: 'duration', label: '停留热力', icon: Timer },
  { key: 'radius', label: '生活半径', icon: CircleDashed },
  { key: 'new', label: '探索', icon: Compass },
] as const
const mode = ref<(typeof modes)[number]['key']>('places')
const firstDay = computed(() =>
  entries.value.length ? dayOf(entries.value[entries.value.length - 1]) : today,
)
function validDay(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    shift(value, 0) === value
  )
}
const { since, until } = route.query
const custom = validDay(since) && validDay(until) && since <= until && since >= '0002-01-01' && until <= today
const recent = shift(today, -29)
const defaultFilters = { since: recent, until: today, season: '', friend: '', kind: '' }
const filters = ref(custom ? { ...defaultFilters, since, until } : { ...defaultFilters })
const editing = ref(false)
const draft = ref({ ...filters.value })
const seasons = ['春季', '夏季', '秋季', '冬季']
const provinceOf = new Map<string, string>()
for (const [province, names] of Object.entries(regions)) {
  // The directory accepts both 武汉 and 武汉市. Direct municipalities are already city names.
  for (const name of province.endsWith('市') ? [province] : names) {
    provinceOf.set(name, province)
    provinceOf.set(name.replace(/市$/, ''), province)
  }
}
const rangeLabel = computed(() => {
  if (filters.value.until === today) {
    if (!filters.value.since) return '全部时间'
    if (filters.value.since === recent) return '近 30 天'
  }
  return range.value.since + ' 至 ' + range.value.until
})
const friends = computed(() => new Map(entries.value.flatMap((record) => Object.entries(record.shared_with))))
const active = ref('')
const city = ref('')
const area = ref('')
const compare = ref(false)
const showOther = ref(false)
const editingOther = ref(false)
const otherDates = ref<Period>()
const limit = ref(8)
const range = computed(() => ({ since: filters.value.since || firstDay.value, until: filters.value.until }))
const days = computed(() => 1 + (Date.parse(range.value.until) - Date.parse(range.value.since)) / dayLength)
const canCompare = computed(
  () => days.value > 0 && Date.parse(range.value.since) - days.value * dayLength >= Date.parse('0001-01-01'),
)
const adjacent = computed(() =>
  canCompare.value
    ? { since: shift(range.value.since, -days.value), until: shift(range.value.since, -1) }
    : range.value,
)
const other = computed(() => otherDates.value ?? adjacent.value)
const period = computed(() => (showOther.value ? other.value : range.value))
const matches = (row: Entry) => {
  const { season, friend, kind } = filters.value
  const month = Number(dayOf(row).slice(5, 7))
  return (
    (!kind || row.kind === kind) &&
    (!friend || row.shared_with[friend]) &&
    (!season || season === seasons[Math.floor((month % 12) / 3)])
  )
}
const filtered = computed(() => entries.value.filter(matches))
const rows = computed(() => filtered.value.filter((row) => within(row, period.value)))
const areaNames = (key: 'city' | 'area', list: Entry[]) => [
  ...new Set(list.flatMap((item) => item.place?.[key] || [])),
]
const cities = computed(() => areaNames('city', rows.value))
const provinces = computed(() => [...new Set(cities.value.flatMap((name) => provinceOf.get(name) || []))])
const aroundCity = computed(() => rows.value.filter((item) => !city.value || item.place?.city === city.value))
const areas = computed(() => areaNames('area', aroundCity.value))
const visited = computed(() =>
  spotsOf(aroundCity.value.filter((item) => !area.value || item.place?.area === area.value)),
)
const newIds = computed(() => newPlaceIds(entries.value, period.value))
const spots = computed(() => {
  if (mode.value === 'new') return visited.value.filter((place) => newIds.value.has(place.id))
  if (mode.value === 'duration')
    return visited.value.filter((place) => place.minutes).sort((a, b) => b.minutes - a.minutes)
  if (mode.value === 'visits' || mode.value === 'radius')
    return [...visited.value].sort((a, b) => b.days - a.days || b.entries.length - a.entries.length)
  return visited.value
})
const located = computed(() =>
  spots.value.filter(
    (spot): spot is Spot & { lat: number; lon: number } => spot.lat != null && spot.lon != null,
  ),
)
const points = computed(() =>
  located.value.map((p) => {
    const cover = p.entries.find((e) => e.media_ids.length)?.media_ids[0]
    return {
      id: p.id,
      name: p.name,
      city: p.city,
      lat: p.lat,
      lon: p.lon,
      photo: cover ? mediaUrl(cover, true) : undefined,
    }
  }),
)
const cityTrail = computed(() => {
  if (city.value || mode.value !== 'places' || cities.value.length < 2) return undefined
  const firstVisits = new Map<string, RoutePoint>()
  for (const entry of [...aroundCity.value].reverse()) {
    const p = entry.place
    if (
      !p?.city ||
      p.lat == null ||
      p.lon == null ||
      firstVisits.has(p.city) ||
      (area.value && p.area !== area.value)
    )
      continue
    firstVisits.set(p.city, {
      id: entry.id,
      name: p.city,
      place_id: p.id,
      lat: p.lat,
      lon: p.lon,
      occurred_at: entry.occurred_at,
      media_id: null,
      body: '',
    })
  }
  const points = [...firstVisits.values()]
  return points.length > 1
    ? buildTrail({ points, segments: [points.map((point) => point.id)] }, 'all')
    : undefined
})
const heat = computed(() => {
  if (mode.value !== 'visits' && mode.value !== 'duration') return undefined
  return located.value.map((p) => ({
    lat: p.lat,
    lon: p.lon,
    weight: mode.value === 'visits' ? p.days : p.minutes,
  }))
})
const circle = computed(() => {
  if (mode.value !== 'radius' || !located.value.length) return undefined
  const frequent = located.value[0]
  const center: [number, number] = [frequent.lat, frequent.lon]
  const distances = located.value
    .flatMap((p) => {
      const distance = latLng(center).distanceTo([p.lat, p.lon])
      return p.entries.map(() => distance)
    })
    .sort((a, b) => a - b)
  return { center, radius: distances[Math.ceil(distances.length * 0.8) - 1] }
})
const distance = computed(() => {
  const meters = circle.value?.radius || 0
  return meters < 1000 ? Math.ceil(meters) + ' 米' : (meters / 1000).toFixed(1) + ' 公里'
})
const chosen = computed(() => spots.value.find((p) => p.id === active.value))
// Anchor the later photo in the visible period. The reference can be from an earlier year.
const oldPlaces = computed(() => {
  const inView = chosen.value ? [chosen.value] : spots.value
  const ids = new Set(inView.filter((p) => p.entries.some((e) => e.media_ids.length)).map((p) => p.id))
  return spotsOf(
    filtered.value.filter(
      (entry) =>
        entry.place &&
        ids.has(entry.place.id) &&
        entry.media_ids.length &&
        dayOf(entry) <= period.value.until,
    ),
  )
})
const ranked = computed(() => spots.value.filter((p) => p.id !== active.value))
const periods = computed(() =>
  [range.value, other.value].map((span) => {
    const subset = filtered.value.filter((row) => within(row, span))
    return { span, count: subset.length, places: spotsOf(subset).length }
  }),
)
const visibleCount = computed(
  () => aroundCity.value.filter((item) => !area.value || item.place?.area === area.value).length,
)
function toggleRange() {
  filters.value = { ...filters.value, since: filters.value.since ? '' : recent, until: today }
  compare.value = showOther.value = false
  otherDates.value = undefined
}
function openFilters(otherPeriod = false) {
  editingOther.value = otherPeriod
  draft.value = otherPeriod ? { ...filters.value, ...other.value } : { ...filters.value }
  editing.value = true
}
function setPeriod(start: string, end = today) {
  draft.value.since = start
  draft.value.until = end
}
function apply() {
  const { since, until } = draft.value
  if (editingOther.value) {
    otherDates.value =
      since === adjacent.value.since && until === adjacent.value.until ? undefined : { since, until }
    showOther.value = true
  } else {
    if (since !== filters.value.since || until !== filters.value.until) otherDates.value = undefined
    filters.value = { ...draft.value }
    compare.value = showOther.value = false
  }
  editing.value = false
}
function view(id: string) {
  active.value = id
  if (id) document.querySelector('.life-map')?.scrollIntoView({ block: 'nearest' })
}
watch(entries, (list) => {
  if (!custom && list.length && dayOf(list[0]) < recent) filters.value.since = ''
})
watch(rows, () => {
  city.value = ''
  area.value = ''
})
watch(spots, () => {
  limit.value = 8
  active.value = ''
})
</script>
<template>
  <section class="page life-page stack">
    <header class="life-heading between">
      <RouterLink to="/me" class="row"
        ><ChevronLeft :size="19" />
        <h1>人生地图</h1></RouterLink
      >
      <RouterLink to="/me/recap" class="chip">足迹回忆 <ArrowRight :size="15" /></RouterLink>
    </header>
    <div v-if="loading" role="status" class="empty">正在展开地图…</div>
    <div v-else-if="error" class="empty">
      <p>{{ error }}</p>
      <button class="btn" @click="load">重试</button>
    </div>
    <div v-else-if="!entries.length" class="empty card">
      <Globe2 />
      <p>记录去过的地方，点亮你的地图。</p>
      <RouterLink class="btn primary" to="/record">记足迹</RouterLink>
    </div>
    <template v-else>
      <div class="life-toolbar between">
        <button type="button" class="row" aria-label="筛选时间与记录" @click="openFilters()">
          <CalendarDays :size="17" />
          <span
            >{{ compare ? '主时段' : rangeLabel
            }}{{ !compare && (filters.friend || filters.kind || filters.season) ? ' · 已筛选' : '' }}</span
          >
          <SlidersHorizontal :size="16" />
        </button>
        <button v-if="compare" type="button" class="row" @click="openFilters(true)">
          <PencilLine :size="15" />对比日期
        </button>
        <button
          v-if="!compare && (!filters.since || filters.since === recent)"
          type="button"
          class="switch-period"
          @click="toggleRange"
        >
          {{ filters.since ? '全部时间' : '近 30 天' }}
        </button>
        <button
          v-if="canCompare && filters.since"
          class="compare-chip"
          :aria-pressed="compare"
          @click="
            () => {
              compare = !compare
              showOther = false
            }
          "
        >
          {{ compare ? '退出对比' : '时段对比' }}
        </button>
      </div>
      <div v-if="compare" class="periods">
        <button
          v-for="(item, index) in periods"
          :key="index"
          :aria-pressed="showOther === !!index"
          @click="showOther = !!index"
        >
          <small>{{ index ? (otherDates ? '自选时段' : '前一时段') : '主时段' }}</small>
          <b>{{ item.places }} 个地点 · {{ item.count }} 条</b>
          <small>{{ item.span.since }} — {{ item.span.until }}</small>
        </button>
      </div>
      <article class="card life-board">
        <div class="lenses" role="group" aria-label="查看方式">
          <button
            v-for="item in modes"
            :key="item.key"
            :aria-pressed="mode === item.key"
            @click="mode = item.key"
          >
            <component :is="item.icon" :size="19" />{{ item.label }}
          </button>
        </div>
        <div class="life-map">
          <GeoMap
            v-if="points.length"
            :key="mode"
            :points="points"
            :city-trail="cityTrail"
            :heat="heat"
            :circle="circle"
            :active="active"
            @select="view"
          />
          <div v-else class="life-blank">
            <MapPin :size="27" />
            <p>
              {{
                mode === 'duration'
                  ? '这段时间没有记录停留时长'
                  : mode === 'new'
                    ? '这段时间没有首次到访的新地点'
                    : '当前范围没有可定位的足迹'
              }}
            </p>
            <RouterLink v-if="mode === 'duration'" class="btn sm" to="/me/journey?mode=visit"
              >开启智能到访</RouterLink
            >
            <button v-else class="btn sm" @click="openFilters(showOther)">调整范围</button>
          </div>
          <div v-if="heat?.length" class="gradient-key">
            少 <i /> 多 · {{ mode === 'duration' ? '停留时长' : '到访天数' }}
          </div>
        </div>
        <div class="life-summary" aria-live="polite">
          <template v-if="circle"
            ><b>{{ distance }}</b
            ><span>以{{ located[0].name }}为中心，覆盖至少 80% 的有坐标足迹</span></template
          >
          <template v-else-if="mode === 'new'"
            ><span
              ><b>{{ spots.length }}</b> 个首次到访地点</span
            ></template
          >
          <template v-else-if="mode === 'duration'"
            ><b>{{ minutesLabel(spots.reduce((sum, p) => sum + p.minutes, 0)) }}</b
            ><span>仅统计已记录时长的地点</span></template
          >
          <template v-else>
            <span v-if="!city && !area && provinces.length > 1" :title="provinces.join('、')"
              ><b>{{ provinces.length }}</b> 省份</span
            >
            <span v-if="cities.length && !area"
              ><b>{{ city ? 1 : cities.length }}</b> 城市</span
            >
            <span
              ><b>{{ visited.length }}</b> 地点</span
            ><span
              ><b>{{ visibleCount }}</b> 足迹</span
            >
          </template>
        </div>
        <div class="itinerary" v-if="cityTrail">
          <small>城市初访顺序</small>
          <button
            v-for="point in cityTrail.points"
            :key="point.id"
            @click="
              () => {
                city = point.name
                area = ''
              }
            "
          >
            {{ point.name }}<ChevronRight :size="14" />
          </button>
        </div>
      </article>
      <div v-if="cities.length || areas.length" class="location-fields">
        <select v-model="city" aria-label="城市" @change="area = ''">
          <option value="">全部城市</option>
          <option v-for="name in cities" :key="name">{{ name }}</option>
        </select>
        <select v-model="area" aria-label="街区">
          <option value="">全部街区</option>
          <option v-for="name in areas" :key="name">{{ name }}</option>
        </select>
      </div>
      <article v-if="chosen" class="card chosen-place" :key="chosen.id">
        <div class="between">
          <RouterLink class="row" :to="{ path: '/places/' + chosen.id, query: { tab: 'mine' } }"
            ><h2>{{ chosen.name }}</h2>
            <ChevronRight :size="17"
          /></RouterLink>
          <button class="icon-btn" @click="view('')" aria-label="收起地点"><X :size="18" /></button>
        </div>
        <RouterLink
          v-for="e in chosen.entries.slice(0, 4)"
          class="life-row"
          :key="e.id"
          :to="'/records/' + e.id"
        >
          <img v-if="e.media_ids.length" :src="mediaUrl(e.media_ids[0], true)" alt="" />
          <span
            ><small>{{ dayOf(e) }} · {{ e.occurred_at.slice(11, 16) }}</small
            ><b>{{ recordPreview(e, '记下了这个地点') }}</b></span
          >
          <ChevronRight :size="16" />
        </RouterLink>
        <RouterLink
          v-if="chosen.entries.length > 4"
          class="text-link"
          :to="{ path: '/places/' + chosen.id, query: { tab: 'mine' } }"
          >这个地点的全部回忆</RouterLink
        >
      </article>
      <RevisitShelf v-if="mode === 'places'" :places="oldPlaces" />
      <div v-if="ranked.length" class="card place-directory">
        <h2>
          {{
            mode === 'new'
              ? '新发现'
              : mode === 'places'
                ? '最近到访'
                : mode === 'duration'
                  ? '停留最久'
                  : '常去地点'
          }}
        </h2>
        <button
          type="button"
          class="life-row"
          v-for="spot in ranked.slice(0, limit)"
          :key="spot.id"
          @click="view(spot.id)"
        >
          <img
            v-if="spot.entries[0].media_ids[0]"
            :src="mediaUrl(spot.entries[0].media_ids[0], true)"
            loading="lazy"
            alt=""
          />
          <i v-else><MapPin :size="21" /></i>
          <span
            ><b>{{ spot.name }}</b
            ><small>{{ dayOf(spot.entries[0]) }} · {{ spot.area || spot.city || '未分区' }}</small></span
          >
          <strong>{{ mode === 'duration' ? minutesLabel(spot.minutes) : spot.days + ' 天' }}</strong
          ><ChevronRight :size="16" />
        </button>
        <button v-if="ranked.length > limit" class="text-link" @click="limit += 15">更多地点</button>
      </div>
    </template>
    <Modal v-model="editing" :title="editingOther ? '选择对比日期' : '地图范围'">
      <form class="stack" @submit.prevent="apply">
        <div class="row wrap">
          <button
            v-if="editingOther"
            class="chip"
            type="button"
            @click="setPeriod(adjacent.since, adjacent.until)"
          >
            前一时段
          </button>
          <button v-else class="chip" type="button" @click="setPeriod('')">全部时间</button>
          <button
            v-for="n in [7, 30, 90]"
            :key="n"
            class="chip"
            type="button"
            @click="setPeriod(shift(today, 1 - n))"
          >
            近 {{ n }} 天
          </button>
          <button class="chip" type="button" @click="setPeriod(today.slice(0, 4) + '-01-01')">今年</button>
        </div>
        <div class="location-fields">
          <label class="field"
            >从<input
              type="date"
              v-model="draft.since"
              :max="draft.until"
              :min="editingOther ? '0001-01-01' : '0002-01-01'"
              :required="editingOther"
          /></label>
          <label class="field"
            >到<input type="date" v-model="draft.until" :min="draft.since || firstDay" :max="today" required
          /></label>
        </div>
        <div v-if="!editingOther" class="location-fields">
          <label class="field"
            >季节<select v-model="draft.season">
              <option value="">全部季节</option>
              <option v-for="name in seasons" :key="name">{{ name }}</option>
            </select></label
          >
          <label class="field"
            >类型<select v-model="draft.kind">
              <option value="">全部类型</option>
              <option value="note">足迹</option>
              <option value="review">探店</option>
            </select></label
          >
        </div>
        <label v-if="friends.size && !editingOther" class="field"
          >分享给<select v-model="draft.friend">
            <option value="">不限分享对象</option>
            <option v-for="[id, name] in friends" :key="id" :value="id">{{ name }}</option>
          </select></label
        >
        <div class="row">
          <button v-if="!editingOther" class="btn" type="button" @click="draft = { ...defaultFilters }">
            重置
          </button>
          <button type="submit" class="btn primary grow">
            {{ editingOther ? '对比这两个时段' : '查看地图' }}
          </button>
        </div>
      </form>
    </Modal>
  </section>
</template>
<style scoped>
.life-toolbar button {
  min-height: 44px;
  font-size: 14px;
  font-weight: 700;
  gap: 7px;
  text-align: left;
}
.life-toolbar svg {
  color: var(--brand);
}
.switch-period {
  color: var(--muted);
  flex: none;
  margin-right: auto;
  padding-left: 10px;
}
.itinerary {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
  padding: 0 12px 6px;
  color: var(--muted);
}
.itinerary button {
  display: flex;
  align-items: center;
  gap: 2px;
  color: var(--brand-strong);
  font-weight: 700;
  font-size: 13px;
  min-height: 38px;
}
.compare-chip {
  color: var(--brand);
  flex: none;
}
.compare-chip[aria-pressed='true'] {
  color: var(--muted);
}
.life-board {
  padding: 0;
  overflow: hidden;
}
.lenses {
  display: flex;
  padding: 6px 5px;
  gap: 3px;
}
.lenses button {
  display: flex;
  flex-direction: column;
  gap: 5px;
  align-items: center;
  justify-content: center;
  flex: 1;
  min-height: 56px;
  border-radius: 14px;
  color: var(--muted);
  font-size: 13px;
  font-weight: 650;
  transition: background 0.2s;
}
.lenses [aria-pressed='true'] {
  background: var(--soft);
  color: var(--brand-strong);
  font-weight: 800;
}
.lenses [aria-pressed='true'] svg {
  animation: life-in 0.24s ease-out;
}
.life-map {
  position: relative;
  height: clamp(260px, 43dvh, 475px);
  background: var(--soft);
  scroll-margin-top: calc(var(--mobile-top, 0px) + 70px);
}
.life-map :deep(.geo-canvas) {
  animation: life-in 0.22s ease-out;
}
.life-blank {
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 12px;
  height: 100%;
  color: var(--brand-strong);
  padding: 15px;
  text-align: center;
}
.gradient-key {
  position: absolute;
  left: 12px;
  top: 12px;
  display: flex;
  align-items: center;
  gap: 5px;
  background: white;
  color: var(--ink);
  padding: 5px 10px;
  border-radius: 16px;
  font-size: 12px;
  pointer-events: none;
  box-shadow: var(--shadow);
}
.gradient-key i {
  width: 68px;
  height: 7px;
  border-radius: 6px;
  background: linear-gradient(90deg, #1b90c6, #2aca95, #ffdf49, #ff812e, #d9354f);
}
.life-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 22px;
  align-items: center;
  padding: 10px 16px;
  color: var(--muted);
  font-size: 13px;
  min-height: 55px;
}
.life-summary b {
  font-size: 19px;
  color: var(--brand-strong);
  font-weight: 900;
  margin-right: 3px;
}
.periods,
.location-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.periods button {
  display: grid;
  text-align: left;
  border: 1px solid var(--line);
  padding: 10px;
  border-radius: 15px;
  background: white;
}
.periods small {
  color: var(--muted);
  font-size: 12px;
}
.periods button[aria-pressed='true'] {
  background: var(--soft);
  border-color: var(--leaf);
  color: var(--brand-strong);
}
.chosen-place {
  animation: life-in 0.2s ease-out;
}
@media (max-width: 380px) {
  .life-summary {
    gap: 4px 13px;
    padding-inline: 11px;
  }
  .lenses button {
    font-size: 12px;
  }
  .lenses button:first-child,
  .lenses button:last-child {
    flex: 0.78;
  }
  .life-toolbar button {
    font-size: 13px;
  }
  .periods small {
    font-size: 11px;
  }
  .periods button {
    font-size: 13px;
    padding: 8px;
  }
}
</style>
