<script setup lang="ts">
import { computed, ref, nextTick, watch } from 'vue'
import { Plus, Heart, MapPin, Bookmark, LocateFixed, MapPinned } from 'lucide-vue-next'
import GeoMap from '@/components/GeoMap.vue'
import { buildTrail } from '@/components/footprints'
import { useApp } from '@/store'
import { minutes, modes, routeLeg, type Mode, type Leg } from '@/api/maps'
import { mediaUrl } from '@/api/client'
import { useAtlas, front, short, stamp, type Spot } from './state'
import { itinerary } from './itinerary'
const props = defineProps<{ shared: boolean }>()
const a = useAtlas()
const app = useApp()
const mode = ref<Mode>('walking')
const segment = ref(0)
const route = ref<Leg>()
const pending = ref(false)
const warning = ref('')
const mapEl = ref<HTMLElement>()
const books = computed(() => (a.trip ? [a.trip] : [...a.trips].reverse()))
const visits = computed(() =>
  itinerary(
    books.value.map((t) => t.stops),
    a.spots,
  ),
)
const plans = computed(() =>
  itinerary(
    books.value.map((t) => t.plans),
    a.spots,
  ),
)
const planned = ref(!visits.value.points.length && (!!plans.value.points.length || !visits.value.missing))
const visible = computed(() => (planned.value ? plans.value : visits.value))
const positioned = computed(() => {
  const { points, missing } = visible.value
  if (points.length === 1 && !missing) return points[0]
  return points.find(({ entry }) => entry.id === a.selected)
})
const actualTrail = computed(() =>
  buildTrail(
    {
      points: visits.value.points.map(({ entry, spot, lat, lon }) => ({
        id: entry.id,
        place_id: spot.id,
        name: spot.name,
        lat,
        lon,
        occurred_at: entry.day + 'T' + stamp(entry),
        media_id: front(entry) ?? null,
        body: entry.entries.find((e) => e.caption)?.caption || '',
      })),
      segments: visits.value.paths.map((path) => path.map(({ entry }) => entry.id)),
    },
    'today',
  ),
)
const planPins = computed(() =>
  plans.value.points.map(({ entry, spot, lat, lon }, i) => ({
    id: entry.id,
    name: spot.name,
    lat,
    lon,
    symbol: String(i + 1),
  })),
)
const planLines = computed(() =>
  plans.value.paths.map((path) => ({
    points: path.map(({ lat, lon }): [number, number] => [lat, lon]),
    planned: true,
  })),
)
function switchLayer(next: boolean) {
  planned.value = next
  a.resetMap()
}
watch(
  [() => visits.value.points.length, () => plans.value.points.length],
  ([stopCount, planCount], [previousStops, previousPlans]) => {
    if (props.shared) return
    if (stopCount > previousStops || (stopCount && !planCount)) switchLayer(false)
    else if (planCount > previousPlans || !stopCount) switchLayer(true)
    else a.resetMap()
  },
)
watch(
  () => a.reading,
  (reading) => {
    if (reading) switchLayer(!visits.value.points.length && !!plans.value.points.length)
  },
)
const symbols = { wish: '♥', planned: '▤', saved: '⚑', visited: '✓' }
const filters = ['全部', '一起去过', '都来过', '都想去', '我想去', '对方想去', '已排期', '留给下次']
const showingCrossings = computed(() => props.shared && a.filter === '都来过')
const crossingPins = computed(() =>
  a.crossings.map(([mine, other]) => {
    const image = mine.media_id || other.media_id
    return {
      id: mine.place_id!,
      name: mine.name!,
      lat: mine.lat,
      lon: mine.lon,
      photo: image ? mediaUrl(image, true) : undefined,
      symbol: '双',
    }
  }),
)
const rows = computed(() =>
  a.state.places
    .map((p) => {
      const visits = a.stopList.filter((x) => x.s.place_id === p.id)
      const plans = a.planList.filter((x) => x.p.place_id === p.id)
      const keep = plans.some((x) => x.p.status === 'missed' && x.p.decision === 'keep' && !x.p.next_plan_id)
      const queued = plans.some((x) => x.p.status === 'pending')
      const tags = [
        p.wishes.length === 2
          ? '都想去'
          : p.wishes.includes(a.uid)
            ? '我想去'
            : p.wishes.length
              ? '对方想去'
              : '',
        queued ? '已排期' : '',
        visits.length ? '一起去过' : '',
        keep ? '留给下次' : '',
      ].filter(Boolean)
      const photo = visits.flatMap((x) => front(x.s) || [])[0]
      return { p, tags, visits, keep, queued, photo }
    })
    .filter((x) => a.filter === '全部' || x.tags.includes(a.filter)),
)
const sharedPins = computed(() =>
  rows.value.map(({ p, photo, keep, queued, visits }) => ({
    ...p,
    photo: photo ? mediaUrl(photo, true) : undefined,
    symbol: visits.length
      ? symbols.visited
      : keep
        ? symbols.saved
        : queued
          ? symbols.planned
          : p.wishes.length
            ? symbols.wish
            : '•',
  })),
)
const pins = computed(() => {
  if (props.shared) return showingCrossings.value ? crossingPins.value : sharedPins.value
  return planned.value ? planPins.value : []
})
const hasMap = computed(() =>
  props.shared ? pins.value.some((p) => p.lat != null && p.lon != null) : !!visible.value.points.length,
)
const emptyText = computed(() => {
  if (props.shared) return pins.value.length ? '这些地点还没标位置' : '还没有可定位的地点'
  if (visible.value.missing) return '这几站还没标位置'
  return planned.value ? '还没有安排地点' : '还没有到访记录'
})
// Never upload the whole atlas. Plan just the selected same-day leg on request.
const segments = computed(() => {
  const result: { label: string; start: Spot; end: Spot }[] = []
  const plans = a.trip?.plans || []
  for (let i = 1; i < plans.length; i++) {
    const prev = plans[i - 1],
      curr = plans[i]
    const start = a.spots[prev.place_id],
      end = a.spots[curr.place_id]
    if (
      prev.day !== curr.day ||
      start.id === end.id ||
      start.lat == null ||
      start.lon == null ||
      end.lat == null ||
      end.lon == null
    )
      continue
    result.push({
      label: curr.day + ' · ' + start.name + ' → ' + end.name,
      start,
      end,
    })
  }
  return result
})
let seq = 0
watch(segments, () => {
  segment.value = 0
})
watch([segment, mode, planned, segments], () => {
  seq++
  pending.value = false
  warning.value = ''
  route.value = undefined
})
async function calculate() {
  const pair = segments.value[segment.value]
  if (!pair || pending.value) return
  const id = ++seq
  pending.value = true
  warning.value = ''
  route.value = undefined
  try {
    const r = await routeLeg(
      { lat: pair.start.lat!, lon: pair.start.lon! },
      { lat: pair.end.lat!, lon: pair.end.lon! },
      mode.value,
    )
    if (id === seq) {
      route.value = r
      a.center = undefined
      a.selected = ''
      a.frame++
    }
  } catch (e) {
    if (id === seq) warning.value = (e as Error).message
  } finally {
    if (id === seq) pending.value = false
  }
}
function select(id: string) {
  if (!props.shared) {
    const target = visible.value.points.find(({ entry }) => entry.id === id)
    if (!target) return
    if (!a.trip) {
      const book = books.value.find((t) => (planned.value ? t.plans : t.stops).some((item) => item.id === id))
      if (book) a.go(book, !planned.value, id)
      return
    }
    if (!a.reading || !planned.value) {
      a.showPage(id)
      return
    }
    const stop = a.trip.stops.find((s) => s.plan_id === id)
    if (stop) a.showPage(stop.id)
    else a.open('placeInfo', { place: target.spot, trip: a.trip })
    return
  }
  if (showingCrossings.value) {
    focusCrossing(id)
    document.getElementById('crossing-' + id)?.scrollIntoView({ block: 'nearest' })
    return
  }
  a.focus(a.spots[id])
  a.open('placeInfo', { place: a.spots[id] })
}
function focusCrossing(id: string) {
  const target = crossingPins.value.find((p) => p.id === id)
  if (!target || target.lat == null || target.lon == null) return
  a.selected = id
  a.center = [target.lat, target.lon]
  a.frame++
}
function locate(p: Spot) {
  a.focus(p)
  scrollToMap()
}
function scrollToMap() {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  mapEl.value?.scrollIntoView({ block: 'start', behavior: reduced ? 'auto' : 'smooth' })
}
watch([() => a.selected, () => a.frame], async ([id, frame], [, previousFrame]) => {
  if (!a.trip || !id) return
  planned.value = a.trip.plans.some((p) => p.id === id)
  if (frame === previousFrame) return
  if (!a.center) {
    a.app.toast('该地点还没标位置')
    return
  }
  await nextTick()
  scrollToMap()
})
</script>
<template>
  <aside class="paper atlas-map" ref="mapEl" :class="{ 'plan-map': planned && !shared }">
    <div class="between wrap map-heading">
      <h2>{{ shared ? '共同地图' : a.trip && !a.reading ? '行程地图' : '旅行足迹' }}</h2>
      <div v-if="!shared" class="row layers" role="group" aria-label="旅行路线">
        <button :aria-pressed="!planned" @click="switchLayer(false)">实际</button>
        <button :aria-pressed="planned" @click="switchLayer(true)">计划</button>
      </div>
      <button
        v-if="shared || (a.trip && !a.reading)"
        class="btn sm"
        @click="a.open('place', { trip: a.trip })"
      >
        <Plus :size="15" />添加地点
      </button>
    </div>
    <div v-if="shared" class="row atlas-filters">
      <button
        v-for="item in filters"
        :key="item"
        class="chip"
        :class="{ active: a.filter === item }"
        :aria-pressed="a.filter === item"
        @click="
          () => {
            a.resetMap()
            a.filter = item
          }
        "
      >
        {{ item }}
      </button>
    </div>
    <div v-if="hasMap" class="atlas-canvas">
      <GeoMap
        instant-zoom
        :points="pins"
        :trail="!shared && !planned ? actualTrail : undefined"
        :album-lines="planned && !shared && !route ? planLines : undefined"
        :trip-path="route?.path"
        :active="a.selected"
        :center="a.center"
        :zoom="a.center ? 15 : undefined"
        :frame="a.frame"
        @select="select"
      />
    </div>
    <div v-else-if="!showingCrossings" class="map-placeholder" role="status">
      <MapPinned :size="26" />
      <span>{{ emptyText }}</span>
      <button
        v-if="!shared && (planned ? visits : plans).points.length"
        class="chip"
        @click="switchLayer(!planned)"
      >
        {{ planned ? '看实际足迹' : '看计划路线' }}
      </button>
    </div>
    <section class="map-key stack" v-if="planned && segments.length && app.config.amap_services">
      <select v-model.number="segment" aria-label="行程路段" style="min-width: 0; width: 100%">
        <option v-for="(s, i) in segments" :key="i" :value="i">
          {{ s.label }}
        </option>
      </select>
      <div class="row wrap">
        <select v-model="mode" aria-label="出行方式" style="width: auto">
          <option v-for="(name, key) in modes" :key="key" :value="key">
            {{ name }}
          </option>
        </select>
        <button class="btn sm" :disabled="pending" @click="calculate">
          {{ pending ? '规划中…' : '高德规划' }}
        </button>
        <button class="chip" v-if="route" @click="route = undefined">收起路线</button>
      </div>
      <small v-if="warning">{{ warning }}</small>
      <small v-else-if="route"
        >{{ modes[mode] }} {{ (route.length_m / 1000).toFixed(1) }} 公里
        {{ route.duration_s ? ' · ' + minutes(route.duration_s) : '' }}</small
      >
      <small v-else>点击规划仅将所选路段的起终点坐标发送给高德。</small>
    </section>
    <div v-if="hasMap" class="between map-key small">
      <span v-if="showingCrossings">双方分别分享过的同一地点 · {{ crossingPins.length }} 处</span>
      <span v-else-if="route">蓝线 · 高德规划路段</span>
      <span v-else-if="!shared" class="route-summary">
        <b>{{ planned ? '计划' : '到访' }} {{ visible.points.length }} 站</b>
        <button v-if="positioned" @click="a.open('placeInfo', { place: positioned.spot, trip: a.trip })">
          {{ short(positioned.entry.day) }} · {{ positioned.spot.name }}
        </button>
        <span v-else-if="visible.missing">另有 {{ visible.missing }} 站未标位置</span>
        <span v-else-if="visible.paths.some((path) => path.length > 1)">{{
          planned ? '虚线为计划顺序' : '箭头为到访方向'
        }}</span>
      </span>
      <span v-else class="key-items">
        <span
          ><b>{{ symbols.wish }}</b> 想去</span
        >
        <span
          ><b>{{ symbols.planned }}</b> 已排期</span
        >
        <span
          ><b>{{ symbols.saved }}</b> 留给下次</span
        >
      </span>
      <button
        class="chip"
        @click="
          () => {
            a.center = undefined
            a.selected = ''
            a.frame++
          }
        "
      >
        全览
      </button>
    </div>
    <div v-if="showingCrossings && a.member" class="atlas-spots intersections">
      <p v-if="!a.crossings.length" class="muted map-key">
        当你们都向彼此分享过同一处具体地点时，两条足迹会在这里相遇。
      </p>
      <article
        v-for="pair in a.crossings"
        class="crossing"
        :class="{ chosen: pair[0].place_id === a.selected }"
        :id="'crossing-' + pair[0].place_id"
        :key="pair[0].place_id!"
      >
        <button type="button" class="row" @click="focusCrossing(pair[0].place_id!)">
          <LocateFixed :size="16" />{{ pair[0].name }}
        </button>
        <div class="twins">
          <RouterLink v-for="item in pair" :key="item.id" :to="'/records/' + item.id">
            <img v-if="item.media_id" :src="mediaUrl(item.media_id, true)" alt="" loading="lazy" />
            <span
              ><b>{{ item.author_id === a.uid ? '我' : a.member.partner.display_name }}</b> ·
              {{ item.occurred_at.slice(0, 10) }}</span
            >
            <p>{{ item.body || '查看足迹' }}</p>
          </RouterLink>
        </div>
      </article>
    </div>
    <div class="atlas-spots" v-else-if="shared && rows.length">
      <div
        v-for="{ p, tags, visits, photo, keep } in rows"
        :key="p.id"
        :class="{ chosen: a.selected === p.id }"
        class="row spot-row"
      >
        <button class="row grow" @click="select(p.id)">
          <img v-if="photo" :src="mediaUrl(photo, true)" alt="" loading="lazy" /><span
            v-else
            class="paper-icon"
            ><component :is="keep ? Bookmark : MapPin" :size="20"
          /></span>
          <span class="grow"
            ><b>{{ p.name }}</b
            ><small>{{
              tags.map((x) => (x === '一起去过' ? visits.length + ' 次到访' : x)).join(' · ') ||
              p.city ||
              '共同地点'
            }}</small></span
          >
        </button>
        <button v-if="p.lat != null" class="icon-btn" :aria-label="'定位' + p.name" @click="locate(p)">
          <LocateFixed :size="17" />
        </button>
        <button
          class="icon-btn"
          :aria-pressed="p.wishes.includes(a.uid)"
          :aria-label="'想去' + p.name"
          @click="
            a.send(a.root + '/places/' + p.id + '/interest', { wanted: !p.wishes.includes(a.uid) }, 'PUT')
          "
        >
          <Heart :size="18" :fill="p.wishes.includes(a.uid) ? 'currentColor' : 'none'" />
        </button>
        <button class="chip" @click="a.open('plan', { place: p })">安排</button>
      </div>
    </div>
  </aside>
</template>
<style scoped>
.crossing {
  padding: 0 14px 14px;
  transition: background-color 0.18s;
}
.crossing + .crossing {
  border-top: 1px solid var(--line);
}
.crossing button {
  min-height: 44px;
  color: var(--brand-strong);
  font-weight: 700;
  text-align: left;
}
.crossing .twins {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.crossing a {
  min-width: 0;
}
.crossing img {
  width: 100%;
  height: clamp(88px, 12vh, 130px);
  object-fit: cover;
  border-radius: 13px;
  margin-bottom: 6px;
}
.crossing span {
  font-size: 12px;
  color: var(--muted);
}
.crossing p {
  font-size: 14px;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}
.crossing a:hover {
  color: var(--brand);
}
</style>
