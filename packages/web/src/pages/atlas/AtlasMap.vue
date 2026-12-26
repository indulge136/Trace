<script setup lang="ts">
import { computed, ref, nextTick, watch } from 'vue'
import { Plus, Heart, MapPin, Bookmark, LocateFixed } from 'lucide-vue-next'
import GeoMap from '@/components/GeoMap.vue'
import { useApp } from '@/store'
import { minutes, modes, routeLeg, type Mode, type Leg } from '@/api/maps'
import { mediaUrl } from '@/api/client'
import { useAtlas, front, type Spot } from './state'
const a = useAtlas()
const app = useApp()
const mode = ref<Mode>('walking')
const segment = ref(0)
const route = ref<Leg>()
const pending = ref(false)
const warning = ref('')
const planned = ref(!!a.trip && !a.trip.stops.length)
const mapEl = ref<HTMLElement>()
watch(
  () => a.trip?.stops.length,
  (count, previous) => {
    if (count === 1 && previous === 0) {
      planned.value = false
      a.resetMap()
    }
  },
)
const symbols = { wish: '♥', planned: '▤', saved: '⚑', visited: '✓' }
const filters = ['全部', '一起去过', '都来过', '都想去', '我想去', '对方想去', '已排期', '留给下次']
const showingCrossings = computed(() => !a.trip && a.filter === '都来过')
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
      const visits = a.stopList.filter((x) => x.s.place_id === p.id && (!a.trip || x.t.id === a.trip.id))
      const plans = a.planList.filter((x) => x.p.place_id === p.id && (!a.trip || x.t.id === a.trip.id))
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
      return { p, tags, visits, plans, keep, queued, photo }
    })
    .filter((x) =>
      a.trip ? x.plans.length || x.visits.length : a.filter === '全部' || x.tags.includes(a.filter),
    ),
)
const pins = computed(() =>
  rows.value
    .filter((x) => !a.trip || (planned.value ? x.plans.length : x.visits.length))
    .map(({ p, photo, keep, queued, visits }) => ({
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
const lines = computed(() => {
  const result: { points: [number, number][]; planned: boolean }[] = []
  const items = planned.value ? a.trip?.plans : a.trip?.stops
  let last: Spot | undefined,
    day = ''
  for (const item of items || []) {
    const p = a.spots[item.place_id]
    if (p.lat == null || p.lon == null) {
      last = undefined
      continue
    }
    const far =
      last &&
      Math.hypot(
        (last.lat! - p.lat) * 111,
        (last.lon! - p.lon) * 111 * Math.cos(((last.lat! + p.lat) * Math.PI) / 360),
      ) > 50
    if (!last || day !== item.day || far || (p.city && last.city && p.city !== last.city))
      result.push({ points: [], planned: planned.value })
    result.at(-1)!.points.push([p.lat, p.lon])
    last = p
    day = item.day
  }
  return result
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
  if (showingCrossings.value) {
    focusCrossing(id)
    document.getElementById('crossing-' + id)?.scrollIntoView({ block: 'nearest' })
    return
  }
  a.focus(a.spots[id])
  a.open('placeInfo', { place: a.spots[id], trip: a.trip })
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
  mapEl.value?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
watch(
  () => a.selected,
  async (id) => {
    if (!id) return
    if (a.trip && !pins.value.some((p) => p.id === id)) planned.value = !planned.value
    await nextTick()
    if (a.trip) mapEl.value?.scrollIntoView({ block: 'nearest' })
  },
)
</script>
<template>
  <aside class="paper atlas-map" ref="mapEl">
    <div class="between wrap map-heading">
      <h2>{{ a.trip ? '行程地图' : '共同地图' }}</h2>
      <div v-if="a.trip" class="row">
        <button
          class="chip"
          :class="{ active: !planned }"
          @click="
            () => {
              planned = false
              a.resetMap()
            }
          "
        >
          实际</button
        ><button
          class="chip"
          :class="{ active: planned }"
          @click="
            () => {
              planned = true
              a.resetMap()
            }
          "
        >
          计划
        </button>
      </div>
      <button class="btn sm" @click="a.open('place', { trip: a.trip })"><Plus :size="15" />添加地点</button>
    </div>
    <div v-if="!a.trip" class="row atlas-filters">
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
    <div class="atlas-canvas" v-if="!showingCrossings || crossingPins.length">
      <GeoMap
        instant-zoom
        :points="showingCrossings ? crossingPins : pins"
        :album-lines="route ? undefined : lines"
        :trip-path="route?.path"
        :active="a.selected"
        :center="a.center"
        :zoom="a.center ? 15 : undefined"
        :frame="a.frame"
        @select="select"
      />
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
    <div class="between map-key small">
      <span v-if="showingCrossings">双方分别分享过的同一地点 · {{ crossingPins.length }} 处</span>
      <span v-else-if="route">蓝线 · 高德规划路段</span>
      <span v-else-if="a.trip">{{ planned ? '虚线 · 计划顺序' : '实线 · 到访顺序' }} · 每天分别连线</span>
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
    <p v-if="!showingCrossings && !pins.some((p) => p.lon != null)" class="muted small map-key">
      {{ a.trip && !planned ? '暂无带坐标的到访，可切换到计划。' : '暂无可定位的地点，仍可使用列表。' }}
    </p>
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
    <div class="atlas-spots" v-else-if="!a.trip">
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
      <p v-if="!rows.length" class="muted map-key">还没有符合条件的地点。</p>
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
@media (max-width: 1050px) {
  .atlas-map .intersections {
    max-height: none;
  }
}
</style>
