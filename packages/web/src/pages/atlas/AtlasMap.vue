<script setup lang="ts">
import { computed, ref, nextTick, watch } from 'vue'
import { Plus, Heart, MapPin, Bookmark, LocateFixed } from 'lucide-vue-next'
import GeoMap from '@/components/GeoMap.vue'
import { mediaUrl } from '@/api/client'
import { useAtlas, front, type Spot } from './state'
const a = useAtlas()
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
const filters = ['全部', '都想去', '我想去', '对方想去', '已排期', '去过', '留给下次']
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
        visits.length ? '去过' : '',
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
function select(id: string) {
  a.focus(a.spots[id])
  a.open('placeInfo', { place: a.spots[id], trip: a.trip })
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
    <div class="atlas-canvas">
      <GeoMap
        instant-zoom
        :points="pins"
        :album-lines="lines"
        :active="a.selected"
        :center="a.center"
        :zoom="a.center ? 15 : undefined"
        :frame="a.frame"
        @select="select"
      />
    </div>
    <div class="between map-key small">
      <span v-if="a.trip">{{ planned ? '虚线 · 计划顺序' : '实线 · 到访顺序' }} · 每天分别连线</span>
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
    <p v-if="!pins.some((p) => p.lon != null)" class="muted small map-key">
      {{ a.trip && !planned ? '暂无带坐标的到访，可切换到计划。' : '暂无可定位的地点，仍可使用列表。' }}
    </p>
    <div class="atlas-spots" v-if="!a.trip">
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
              tags.map((x) => (x === '去过' ? visits.length + ' 次到访' : x)).join(' · ') ||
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
