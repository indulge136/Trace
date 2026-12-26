<script setup lang="ts">
import { ref, computed, watch, onUnmounted } from 'vue'
import { api, mediaUrl } from '@/api/client'
import type { Place, Page } from '@/types'
import { useAtlas, front, stamp } from './state'
import MapSearch from '@/components/MapSearch.vue'
import type { POI } from '@/api/maps'
import GeoMap from '@/components/GeoMap.vue'
const a = useAtlas()
const p = a.target.place
const query = ref(''),
  city = ref(''),
  coords = ref<[number, number]>(),
  matches = ref<Place[]>([])
const custom = ref(false)
const visits = computed(() => a.stopList.filter((x) => x.s.place_id === p?.id))
const plans = computed(() => a.planList.filter((x) => x.p.place_id === p?.id))
let timer = 0
watch(query, (q) => {
  clearTimeout(timer)
  matches.value = []
  if (!q.trim()) return
  timer = window.setTimeout(async () => {
    try {
      const result = await api<Page<Place>>('/places?scope=public&limit=50&q=' + encodeURIComponent(q))
      if (q === query.value)
        matches.value = result.items.filter((x) => x.kind === 'place' && x.scope === 'public')
    } catch (e) {
      a.error = (e as Error).message
    }
  }, 240)
})
onUnmounted(() => clearTimeout(timer))
function suggest(poi:POI) {
  query.value=poi.name
  city.value=poi.city
  coords.value=[poi.lat,poi.lon]
  custom.value=true
}
function add(id?: string) {
  const trip = a.target.trip
  const visit = a.target.visit
  const data = id
    ? { public_id: id }
    : { name: query.value, city: city.value, lat: coords.value?.[0], lon: coords.value?.[1] }
  a.send(a.root + '/places', data, 'POST', undefined, (key) => {
    const place = a.spots[key]
    if (!place) return
    if (trip) a.open(visit ? 'visit' : 'plan', { trip, place })
    else {
      a.resetMap()
      a.focus(place)
      a.open('placeInfo', { place })
    }
  })
}
</script>
<template>
  <template v-if="p">
    <div class="between wrap">
      <p>{{ p.city }} · {{ visits.length }} 次到访</p>
      <button
        class="chip"
        @click="
          a.send(a.root + '/places/' + p.id + '/interest', { wanted: !p.wishes.includes(a.uid) }, 'PUT')
        "
      >
        {{ p.wishes.includes(a.uid) ? '取消想去' : '我也想去' }}
      </button>
    </div>
    <div class="row wrap">
      <button class="btn primary" @click="a.open('plan', { place: p, trip: a.trip })">安排地点</button>
      <button class="btn" @click="a.open('visit', { place: p, trip: a.trip })">记录到访</button>
    </div>
    <template v-if="visits.length"
      ><h3>一起去过</h3>
      <button v-for="{ s, t } in visits" :key="s.id" class="row trip-row" @click="a.go(t, true, s.id)">
        <img v-if="front(s)" :src="mediaUrl(front(s)!, true)" alt="" /><span
          >{{ t.title
          }}<small
            >{{ s.day }} · {{ stamp(s) }} · {{ s.entries.flatMap((e) => e.photos).length }} 张照片</small
          ></span
        >
      </button></template
    >
    <template v-if="plans.some((x) => x.p.status !== 'visited')"
      ><h3>计划和书签</h3>
      <div class="between wrap" v-for="x in plans.filter((x) => x.p.status !== 'visited')" :key="x.p.id">
        <button @click="a.go(x.t, x.p.status === 'missed', x.p.id)">
          {{ x.t.title }} · {{ x.p.day
          }}<small>{{ x.p.status === 'pending' ? '已排期' : '这次没去' }} {{ x.p.reason }}</small>
        </button>
        <button
          v-if="x.p.decision === 'keep' && !x.p.next_plan_id"
          class="chip"
          @click="a.open('plan', { place: p, source: x.p })"
        >
          留给下次 · 安排
        </button>
      </div></template
    >
  </template>
  <template v-else>
    <label class="field"
      >地点名称<input v-model="query" maxlength="80" placeholder="搜索地点或输入自己的地名"
    /></label>
    <MapSearch :query="query" nearby @choose="suggest" />
    <template v-if="!custom">
      <button v-for="m in matches.slice(0, 8)" :key="m.id" class="between" @click="add(m.id)">
        {{ m.name }}<span class="chip">加入想去</span>
      </button>
      <button class="btn" @click="custom = true">自定义双人地点</button></template
    >
    <template v-else>
      <label>城市（可选）<input v-model="city" maxlength="60" placeholder="例如 武汉" /></label>
      <div style="height: 230px">
        <GeoMap selectable :points="coords ? [{id: 'here',name: query || '所选位置',lat:coords[0],lon:coords[1],symbol:'♥'}] : []" :center="coords" @pick="(point) => (coords = point)" />
      </div>
      <small>{{
        coords
          ? '已选位置 ' + coords.map((x) => x.toFixed(5)).join(', ')
          : '点地图标记位置，也可以只填写地名。仅存入本册。'
      }}</small>
      <button class="btn primary" :disabled="!query.trim() || a.busy" @click="add()">保存到想去</button>
    </template>
  </template>
</template>
