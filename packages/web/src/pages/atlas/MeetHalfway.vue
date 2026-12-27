<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeftRight,
  CalendarPlus,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Heart,
  LocateFixed,
  MapPin,
  Search,
  X,
} from 'lucide-vue-next'
import { api, mediaUrl } from '@/api/client'
import type { Page, Place } from '@/types'
import PlacePicker from '@/components/PlacePicker.vue'
import { postDistance } from '../places/shared'
import { useExpiry } from '../records/expiry'
import { useAtlas } from './state'
import MeetingRoute from './MeetingRoute.vue'
import {
  landmark,
  rankSites,
  searchArea,
  type Landmark,
  type Origins,
  type PlaceResult,
  type Site,
  type Source,
} from './meeting'

const atlas = useAtlas()
const router = useRouter()
// Keep the current choice on this history entry when navigating to a place.
// The pair can share the destination, while each device chooses its own origins.
const previous = history.state?.traceMeeting
const restored = previous?.user === atlas.uid && previous?.album === atlas.member?.id ? previous : undefined
const picker = ref<InstanceType<typeof PlacePicker>>()
const editing = ref(0)
const departures = ref<(Landmark | undefined)[]>(restored?.starts || [])
const origins = computed<Origins | undefined>(() => {
  const [mine, theirs] = departures.value
  return mine && theirs ? [mine, theirs] : undefined
})
const publicStops = computed(() =>
  atlas.state.places.flatMap((spot) => {
    const item = landmark(spot)
    return item && spot.public_id ? [{ ...item, id: spot.public_id }] : []
  }),
)
const sample = ref<boolean>(restored?.sample ?? !!atlas.member?.demo)
// Start the shared demonstration with two named public landmarks. An actual
// pair always chooses both departures, independently of their diaries.
watch(
  publicStops,
  (stops) => {
    if (!sample.value || origins.value) return
    departures.value = ['汉口江滩北门', '琴台美术馆外广场'].map((name) => stops.find((s) => s.name === name))
  },
  { immediate: true },
)
const prompt = computed(() => (departures.value.some(Boolean) ? '选择另一个起点' : '开始选址'))
function edit(index: number) {
  editing.value = index
  picker.value?.open()
}
function choose(place?: Landmark | Place | null) {
  const at = place && landmark(place)
  if (place && !at) {
    atlas.app.toast('这个地点还没标坐标，请换一个地标', 'error')
    return
  }
  sample.value = false
  departures.value[editing.value] = at || undefined
  picker.value?.close()
}
function swap() {
  departures.value.reverse()
}
const categories: Record<Source, string> = { place: '周边地点', review: '有探店', saved: '想去清单' }
const source = ref<Source>(restored?.source || 'place')
const ratio = ref<number>(restored?.ratio ?? 50)
const preference = computed(() =>
  ratio.value === 50 ? '各走一半' : ratio.value > 50 ? '离对方近些' : '离我近些',
)
const searching = ref(!!restored?.query)
const query = ref<string>(restored?.query || '')
const expanded = ref(!!restored?.expanded)
const reload = ref(0)
const results = ref<PlaceResult[]>([])
const loading = ref(false)
const error = ref('')
const choice = ref<string>(restored?.choice || '')
const area = computed(() => origins.value && searchArea(origins.value, expanded.value))
function toggleSearch() {
  searching.value = !searching.value
  if (!searching.value) query.value = ''
}
watch([origins, source, query], () => {
  expanded.value = false
})
watch([origins, source, query, ratio, expanded], () => {
  choice.value = ''
})
watch(
  [area, source, query, reload],
  ([region, scope, keyword], old, onCleanup) => {
    results.value = []
    loading.value = false
    error.value = ''
    if (!region || scope === 'saved') return
    const controller = new AbortController()
    const { signal } = controller
    loading.value = true
    const timer = window.setTimeout(
      async () => {
        try {
          const found = await api<Page<PlaceResult>>('/discovery/search', {
            method: 'POST',
            signal,
            body: JSON.stringify({ ...region, kind: scope, q: keyword.trim(), sort: 'distance', limit: 100 }),
          })
          if (!signal.aborted) results.value = found.items
        } catch (e) {
          if (!signal.aborted) error.value = (e as Error).message
        } finally {
          if (!signal.aborted) loading.value = false
        }
      },
      old[2] !== keyword && keyword ? 280 : 0,
    )
    onCleanup(() => {
      clearTimeout(timer)
      controller.abort()
    })
  },
  { immediate: true },
)
useExpiry(
  () => results.value.flatMap((p) => (p.cover ? [p.cover] : [])),
  () => reload.value++,
)
const sites = computed<Site[]>(() => {
  if (source.value === 'saved') {
    const keyword = query.value.trim().toLowerCase()
    return atlas.state.places.flatMap((spot) => {
      const point = landmark(spot)
      if (!point || !spot.wishes.length || !spot.name.toLowerCase().includes(keyword)) return []
      return [{ ...point, publicId: spot.public_id || undefined, spot }]
    })
  }
  const known = new Map(atlas.state.places.map((s) => [s.public_id, s]))
  return results.value.flatMap((place) => {
    const point = landmark(place)
    if (!point) return []
    return [{ ...point, publicId: place.id, spot: known.get(place.id), photo: place.cover?.media_ids[0] }]
  })
})
const ranked = computed(() =>
  origins.value ? rankSites(sites.value, origins.value, ratio.value).slice(0, 8) : [],
)
const index = computed(() =>
  Math.max(
    0,
    ranked.value.findIndex((r) => r.site.id === choice.value),
  ),
)
const current = computed(() => ranked.value[index.value])
const target = computed(() => current.value?.site)
const wanted = computed(() => !!target.value?.spot?.wishes.includes(atlas.uid))
const wishTitle = computed(() => {
  const wishes = target.value?.spot?.wishes
  if (wanted.value) return wishes?.length === 2 ? '都想去' : '已想去'
  return wishes?.length ? '我也想去' : '加入想去'
})
function changeSite(offset: number) {
  const list = ranked.value
  if (list.length) choice.value = list[(index.value + offset + list.length) % list.length].site.id
}
function details() {
  const item = target.value
  if (!item?.publicId) {
    if (item?.spot) atlas.open('placeInfo', { place: item.spot })
    return
  }
  history.replaceState(
    {
      ...history.state,
      traceMeeting: {
        user: atlas.uid,
        album: atlas.member?.id,
        starts: origins.value?.map((p) => ({ ...p })),
        sample: sample.value,
        source: source.value,
        ratio: ratio.value,
        expanded: expanded.value,
        query: query.value,
        choice: item.id,
      },
    },
    '',
  )
  router.push('/places/' + item.publicId)
}
function wish() {
  const item = target.value
  if (!item || atlas.busy) return
  const add = !wanted.value
  function onSaved() {
    atlas.app.toast(add ? '已标记想去 · 共同地图册可见' : '已取消我的想去')
  }
  if (item.spot) {
    atlas.send(
      atlas.root + '/places/' + item.spot.id + '/interest',
      { wanted: add },
      'PUT',
      undefined,
      onSaved,
    )
  } else if (item.publicId) {
    atlas.send(atlas.root + '/places', { public_id: item.publicId }, 'POST', undefined, onSaved)
  }
}
</script>
<template>
  <section class="meeting" aria-label="中间见">
    <div class="paper map-column">
      <div class="starts">
        <button
          v-for="(key, i) in ['A', 'B']"
          :key="key"
          type="button"
          class="start"
          :aria-label="
            (i ? '选择对方的起点' : '选择我的起点') + (departures[i] ? ' · ' + departures[i]?.name : '')
          "
          @click="edit(i)"
        >
          <b class="initial">{{ key }}</b>
          <span
            ><small>{{ sample ? '示例 · ' : '' }}{{ i ? '对方的起点' : '我的起点' }}</small>
            <strong>{{ departures[i]?.name || '选一个地标' }}</strong>
          </span>
          <ChevronDown :size="14" />
        </button>
        <button class="swap" type="button" aria-label="交换出发地" :disabled="!origins" @click="swap">
          <ArrowLeftRight :size="17" />
        </button>
      </div>
      <MeetingRoute v-if="origins" :origins="origins" :destination="target" @select="details" />
      <div v-else class="pick-departures">
        <div class="guide" aria-hidden="true">
          <b class="initial">A</b><i /><Heart :size="20" /><i /><b class="initial">B</b>
        </div>
        <h2>在哪儿碰面，两个人都方便？</h2>
        <p>选两个方便出发的公共地标，比较各自到见面地点的距离。</p>
        <button class="btn primary" @click="edit(departures[0] ? 1 : 0)">
          <LocateFixed :size="16" />{{ prompt }}
        </button>
      </div>
    </div>
    <div class="paper plan-column" v-if="origins">
      <div class="weight">
        <div class="moods">
          <button
            v-for="(option, i) in ['离我近些', '各走一半', '离对方近些']"
            :key="option"
            :aria-pressed="preference === option"
            @click="ratio = 25 * (i + 1)"
          >
            {{ option }}
          </button>
        </div>
        <div class="dial" :style="{ '--share': (ratio - 25) * 2 + '%' }">
          <span class="line"
            ><b><Heart :size="15" fill="currentColor" /></b
          ></span>
          <input
            type="range"
            min="25"
            max="75"
            step="5"
            aria-label="见面地点偏好"
            :aria-valuetext="preference + '，我走约 ' + ratio + '%'"
            v-model.number="ratio"
          />
        </div>
      </div>
      <div class="categories" role="group" aria-label="推荐范围">
        <button
          v-for="(title, key) in categories"
          :key="key"
          type="button"
          :aria-pressed="source === key"
          @click="source = key"
        >
          {{ title }}
        </button>
        <button
          type="button"
          class="search-toggle"
          :aria-expanded="searching"
          :aria-label="searching ? '关闭搜索' : '搜索推荐地点'"
          @click="toggleSearch"
        >
          <component :is="searching ? X : Search" :size="17" />
        </button>
      </div>
      <input
        v-if="searching"
        type="search"
        class="meet-search"
        v-model="query"
        maxlength="80"
        aria-label="地点关键词"
        :placeholder="source === 'saved' ? '在想去清单中查找' : '搜地点或关键词，例如咖啡'"
      />
      <div class="choice" :aria-busy="loading">
        <div v-if="loading" role="status" class="feedback">正在找两边都方便的地点…</div>
        <div v-else-if="error" class="feedback" role="alert">
          {{ error }}<button class="btn sm" @click="reload++">重新加载</button>
        </div>
        <template v-else-if="current && target">
          <div class="venue" :key="target.id" aria-live="polite">
            <button type="button" class="place-name" @click="details">
              <img v-if="target.photo" :src="mediaUrl(target.photo, true)" alt="" />
              <span v-else class="place-icon"><MapPin :size="23" /></span>
              <span class="copy">
                <strong>{{ target.name }} <ChevronRight :size="14" /></strong>
                <small
                  >直线距离{{
                    current.mine === current.theirs
                      ? '相同'
                      : '相差 ' + postDistance(Math.abs(current.mine - current.theirs))
                  }}</small
                >
              </span>
            </button>
            <button
              type="button"
              :disabled="atlas.busy"
              class="wish"
              :aria-pressed="wanted"
              :aria-label="wanted ? '取消我的想去' : wishTitle"
              @click="wish"
            >
              <Heart :size="17" :fill="wanted ? 'currentColor' : 'none'" />{{ wishTitle }}
            </button>
            <div class="costs">
              <span v-for="(meters, i) in [current.mine, current.theirs]" :key="i"
                ><b class="initial">{{ i ? 'B' : 'A' }}</b
                ><strong>{{
                  meters >= 1000 && meters < 10000
                    ? (meters / 1000).toFixed(2) + ' 公里'
                    : postDistance(meters)
                }}</strong></span
              >
            </div>
          </div>
          <div class="pages" v-if="ranked.length > 1">
            <button type="button" aria-label="上一处" @click="changeSite(-1)">
              <ChevronLeft :size="17" />上一处
            </button>
            <span>{{ index + 1 }} / {{ ranked.length }}</span>
            <button type="button" aria-label="下一处" @click="changeSite(1)">
              下一处<ChevronRight :size="17" />
            </button>
          </div>
          <button
            v-if="target.spot"
            type="button"
            class="btn sm arrange"
            :disabled="atlas.busy"
            @click="atlas.open('plan', { place: target.spot })"
          >
            <CalendarPlus :size="16" />安排到旅行计划
          </button>
        </template>
        <div v-else class="feedback" role="status">
          <p>{{ source === 'saved' ? '想去清单中暂无匹配的带坐标地点' : '这片区域暂时没有匹配的地点' }}</p>
          <button v-if="query" class="btn sm" @click="query = ''">清空关键词</button>
          <button v-if="source !== 'place'" class="btn sm" @click="source = 'place'">看看周边地点</button>
          <button
            v-if="source !== 'saved' && !expanded && area && area.radius_m < 250000"
            class="btn sm"
            @click="expanded = true"
          >
            扩大搜索范围
          </button>
          <button v-else-if="source === 'place'" class="btn sm" @click="edit(0)">换个起点</button>
        </div>
      </div>
      <p class="privacy">起点仅用于选址。标记想去后，双方都能在共同地图册里看到这个地点。</p>
    </div>
    <PlacePicker
      ref="picker"
      modal-only
      public-only
      place-only
      :model-value="null"
      @update:model-value="choose"
    >
      <template #quick>
        <div class="shortcuts">
          <small>{{ editing ? '对方' : '我' }}从哪里出发？</small>
          <button v-if="departures[editing]" class="chip" @click="choose()">清除起点</button>
          <button
            v-for="point in publicStops.slice(0, 4)"
            :key="point.id"
            class="chip"
            @click="choose(point)"
          >
            {{ point.name }}
          </button>
        </div>
      </template>
    </PlacePicker>
  </section>
</template>
<style scoped>
.meeting {
  --berry: #a43158;
  --rose: #ffedf3;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}
.map-column {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.map-column:only-child {
  grid-column: 1/-1;
  width: min(100%, 670px);
  justify-self: center;
}
.map-column :deep(.roadbook) {
  flex: 1;
}
.starts {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 42px minmax(0, 1fr);
  padding: 9px;
  align-items: center;
}
.start,
.swap,
.categories,
.guide,
.pages,
.place-name,
.wish,
.costs span,
.feedback,
.shortcuts,
.moods,
.line b {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}
.start {
  background: var(--soft);
  color: var(--brand-strong);
  text-align: left;
  min-width: 0;
  padding: 9px 10px;
  border-radius: 14px;
}
.start:nth-child(2),
.costs span:nth-child(2) {
  background: var(--rose);
  color: var(--berry);
}
.initial {
  display: grid;
  place-items: center;
  flex: none;
  width: 23px;
  height: 23px;
  background: var(--brand);
  border-radius: 50%;
  color: white;
  font-size: 13px;
}
.start:nth-child(2) .initial,
.costs span:nth-child(2) .initial,
.guide .initial:last-child {
  background: #bb3e67;
}
.start > span {
  display: grid;
  min-width: 0;
  flex: 1;
}
.start strong,
.copy strong,
.copy small {
  display: block;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.start strong {
  font-size: 14px;
}
.start svg {
  flex: none;
}
.start small {
  font-size: 11px;
}
.swap {
  grid-area: 1/2;
  width: 100%;
  min-height: 44px;
  color: var(--muted);
}
.swap:hover {
  color: var(--brand);
}
.start:hover {
  filter: brightness(0.97);
}
.start:active,
.swap:active,
.wish:active {
  transform: scale(0.96);
}
.pick-departures {
  padding: clamp(25px, 7dvh, 60px) 18px;
  text-align: center;
  background: linear-gradient(150deg, #f0fbf2, #fff 52%, #fff4f6);
}
.guide {
  gap: 12px;
  color: #d64b70;
}
.guide .initial {
  width: 38px;
  height: 38px;
  box-shadow:
    0 0 0 5px white,
    0 6px 16px #25412d24;
}
.guide i {
  width: 13%;
  border-bottom: 2px dashed #c0cec3;
}
.pick-departures h2 {
  margin: 22px 0 6px;
  font-size: 18px;
}
.pick-departures p {
  max-width: 25em;
  margin: 0 auto 22px;
  font-size: 14px;
  color: var(--muted);
}
.plan-column {
  padding: 14px 19px 16px;
  min-width: 0;
}
.weight {
  padding-inline: 4px;
}
.moods,
.pages {
  justify-content: space-between;
}
.moods button,
.categories button,
.pages button {
  min-height: 36px;
  color: var(--muted);
  font-size: 14px;
  font-weight: 600;
}
.moods button[aria-pressed='true'] {
  color: var(--ink);
  font-weight: 800;
}
.moods button:first-child[aria-pressed='true'] {
  color: var(--brand);
}
.moods button:last-child[aria-pressed='true'] {
  color: var(--berry);
}
.dial {
  height: 42px;
  position: relative;
  display: flex;
  align-items: center;
}
.line {
  position: relative;
  height: 6px;
  border-radius: 10px;
  flex: 1;
  margin: 0 14px;
  background: linear-gradient(90deg, #39b46b, #89ccb0 37%, #f7a5b5 63%, #d44670);
}
.line b {
  position: absolute;
  left: var(--share);
  top: 50%;
  transform: translate(-50%, -50%);
  width: 29px;
  height: 29px;
  border-radius: 50%;
  color: #ca3560;
  background: white;
  box-shadow:
    0 1px 4px #195f322b,
    0 3px 14px #83283b24;
  border: 1px solid #f8d2db;
  transition: box-shadow 0.15s;
}
.dial:focus-within .line b {
  box-shadow: 0 0 0 3px #f7c7d388;
}
.dial:has(input:focus-visible) .line b {
  outline: 2px solid var(--ink);
  outline-offset: 2px;
}
.dial input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  cursor: pointer;
  opacity: 0;
  padding: 0;
  border: 0;
  touch-action: pan-y;
}
.dial input::-webkit-slider-thumb {
  width: 29px;
}
.dial input::-moz-range-thumb {
  width: 29px;
}
.categories {
  justify-content: flex-start;
  margin: 6px 0 12px;
  gap: 4px;
}
.categories button:not(.search-toggle) {
  white-space: nowrap;
  padding: 0 12px;
  font-size: 13px;
  border-radius: 14px;
}
.categories button[aria-pressed='true'] {
  color: var(--brand-strong);
  background: var(--soft);
}
.categories button:hover,
.categories button[aria-expanded='true'] {
  color: var(--brand);
}
.search-toggle {
  display: grid;
  place-items: center;
  margin-left: auto;
  width: 36px;
}
.meet-search {
  width: 100%;
  margin-bottom: 12px;
}
.choice {
  min-width: 0;
}
.feedback {
  text-align: center;
  flex-wrap: wrap;
  color: var(--muted);
  padding: 18px 0;
  min-height: 126px;
}
.feedback p {
  width: 100%;
  margin-bottom: 6px;
}
.venue {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 12px 6px;
  align-items: center;
  animation: settle 0.26s ease-out;
}
.place-name {
  justify-content: flex-start;
  text-align: left;
  min-width: 0;
  gap: 10px;
}
.place-name img,
.place-icon {
  width: 56px;
  height: 56px;
  flex: none;
  object-fit: cover;
  border-radius: 14px;
}
.place-icon {
  display: grid;
  place-items: center;
  color: var(--brand);
  background: var(--soft);
}
.copy {
  min-width: 0;
}
.copy strong {
  font-size: 17px;
}
.copy svg {
  vertical-align: middle;
}
.copy small {
  font-size: 13px;
  color: var(--muted);
}
.place-name:hover strong {
  color: var(--brand);
}
.wish {
  flex-direction: column;
  gap: 2px;
  min-width: 56px;
  min-height: 50px;
  color: var(--berry);
  font-size: 12px;
  font-weight: 650;
}
.costs {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.costs span {
  border-radius: 13px;
  min-height: 42px;
  background: var(--soft);
  color: var(--brand-strong);
  font-variant-numeric: tabular-nums;
}
.costs strong {
  font-size: 15px;
}
.costs .initial {
  width: 20px;
  height: 20px;
  font-size: 12px;
}
.pages {
  margin-top: 4px;
}
.pages button {
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 44px;
  color: var(--brand);
  font-size: 13px;
}
.pages button:hover {
  text-decoration: underline;
}
.pages span {
  font-size: 13px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.arrange {
  width: 100%;
  margin-top: 7px;
}
.privacy {
  font-size: 12px;
  color: var(--muted);
  border-top: 1px solid var(--line);
  padding-top: 10px;
  margin-top: 8px;
}
.shortcuts {
  flex-wrap: wrap;
  justify-content: flex-start;
}
.shortcuts small {
  color: var(--muted);
}
@keyframes settle {
  from {
    opacity: 0.6;
    transform: translateY(4px);
  }
}
@media (min-width: 1050px), (min-width: 695px) and (max-height: 520px) {
  .meeting {
    grid-template-columns: minmax(0, 1fr) clamp(315px, 31vw, 414px);
  }
  .plan-column {
    min-height: 434px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .privacy {
    margin-top: auto;
  }
}
@media (max-width: 680px) {
  .meeting {
    gap: 10px;
  }
  .starts {
    padding: 8px;
    grid-template-columns: minmax(0, 1fr) 36px minmax(0, 1fr);
  }
  .start {
    display: grid;
    grid-template-columns: 18px minmax(0, 1fr) 14px;
    padding: 6px 8px;
    gap: 2px 5px;
  }
  .start > span {
    display: contents;
  }
  .start small {
    white-space: nowrap;
  }
  .start .initial {
    width: 18px;
    height: 18px;
    font-size: 11px;
  }
  .start svg {
    grid-column: 3;
    grid-row: 1;
  }
  .start strong {
    grid-column: 1/-1;
  }
  .start strong {
    font-size: 13px;
  }
  .plan-column {
    padding: 7px 14px 12px;
  }
  .categories {
    margin: 2px 0 10px;
  }
  .categories button:not(.search-toggle) {
    padding-inline: 9px;
  }
  .dial {
    height: 36px;
  }
  .costs strong {
    font-size: 14px;
  }
  .venue {
    row-gap: 9px;
  }
  .copy strong {
    font-size: 16px;
  }
}
@media (max-width: 370px) {
  .start {
    grid-template-columns: 18px minmax(0, 1fr);
    padding: 6px;
  }
  .start svg {
    display: none;
  }
  .start small {
    font-size: 10px;
  }
  .moods button {
    font-size: 13px;
  }
  .categories {
    gap: 2px;
  }
  .categories button:not(.search-toggle) {
    padding-inline: 6px;
    font-size: 12px;
  }
  .costs strong {
    font-size: 13px;
  }
}
@media (min-width: 695px) and (max-height: 520px) {
  .meeting {
    align-items: stretch;
    gap: 10px;
  }
  .plan-column {
    min-height: 0;
    padding: 8px 12px;
    gap: 0;
  }
  .categories button:not(.search-toggle) {
    padding-inline: 7px;
  }
}
</style>
