<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Flame,
  Footprints,
  List,
  MapPin,
  Play,
  Plus,
  RotateCw,
  Route,
  PanelsTopLeft,
} from 'lucide-vue-next'
import { api, ApiError, mediaUrl } from '@/api/client'
import { useApp } from '@/store'
import { isDay, localInput, shiftDay } from '@/time'
import GeoMap from '@/components/GeoMap.vue'
import Modal from '@/components/Modal.vue'
import { buildTrail, frequencyColors, type FootprintData, type RouteMode } from '@/components/footprints'
import { reactions } from './shared'
import { hasExpired, useExpiry } from './expiry'
import ReactionBar from './ReactionBar.vue'
import DiaryDays from './DiaryDays.vue'
import DiaryCalendar from './DiaryCalendar.vue'

// Omit authorId for my own map. A friend's map uses only what they shared with me.
const props = defineProps<{ authorId?: string }>()
const emit = defineEmits<{ accessLost: [] }>()
const app = useApp()
const route = useRoute()
const router = useRouter()
const listPath = computed(() => (props.authorId ? '/day/' + props.authorId : '/me/records'))
const title = computed(() => (props.authorId ? '分享给我' : '我的足迹'))
const mode = ref<RouteMode>('today')
const presets = [7, 30, 90]
const days = ref(30)
const currentDay = () => localInput(new Date(), app.me?.timezone).slice(0, 10)
const today = ref(currentDay())
const latestDay = ref('')
const chosenDay = computed(() => {
  const date = route.query.date
  return !props.authorId && isDay(date) && date <= today.value ? date : ''
})
const displayedDay = computed(() => chosenDay.value || latestDay.value || today.value)
const replayLink = computed(() => ({
  path: '/me/day',
  query: { date: displayedDay.value },
  state: { playDiary: true },
}))
const weekStart = computed(() => {
  const day = displayedDay.value
  const recent = shiftDay(today.value, -6)
  if (day >= recent) return recent
  return shiftDay(day, -((new Date(day).getUTCDay() + 6) % 7))
})
function chooseDay(day: string) {
  if (day > today.value || chosenDay.value === day) return
  router.replace({ query: { ...route.query, date: day } })
}
const datedList = computed(() =>
  chosenDay.value && mode.value === 'today'
    ? { path: listPath.value, query: { date: chosenDay.value } }
    : listPath.value,
)
const modeIcons = { today: MapPin, frequent: Flame, all: Route }
const modes = computed(() => ({
  today: displayedDay.value === today.value ? '今日足迹' : chosenDay.value ? '当日足迹' : '最近一天',
  frequent: '高频路线',
  all: '全部路线',
}))
const custom = ref({ since: '', until: '' })
const choosing = ref(false)
const draft = ref({ since: '', until: '' })
const rangeError = ref('')
const range = computed(() => {
  if (mode.value === 'today') {
    const day = chosenDay.value || today.value
    return { since: day, until: day }
  }
  if (!days.value) return custom.value
  const start = new Date(today.value + 'T00:00:00Z')
  start.setUTCDate(start.getUTCDate() - days.value + 1)
  return { since: start.toISOString().slice(0, 10), until: today.value }
})
function chooseDates() {
  draft.value = { ...range.value }
  rangeError.value = ''
  choosing.value = true
}
function applyDates() {
  const { since, until } = draft.value
  if (!since || !until || since > until || until > today.value) {
    rangeError.value = since > until ? '开始日期不能晚于结束日期' : '请选择截至今天的完整日期范围'
    return
  }
  custom.value = { since, until }
  days.value = 0
  choosing.value = false
}

const data = shallowRef<FootprintData>()
const error = ref('')
const active = ref('')
// Sample records keep their real creation dates across restarts, including after midnight.
const useLatestDay = computed(
  () => !!props.authorId || (!chosenDay.value && app.config.demo_enabled && app.me?.handle === 'trace_demo'),
)
const query = computed(() => {
  const params = new URLSearchParams(range.value)
  if (props.authorId) params.set('author_id', props.authorId)
  if (useLatestDay.value && mode.value === 'today') {
    // The latest share may already be tomorrow in the author's time zone.
    params.set('since', '0001-01-01')
    params.set('until', '9999-12-31')
    params.set('latest', 'true')
  }
  return params.toString()
})
const trail = computed(() => (data.value ? buildTrail(data.value, mode.value) : undefined))
const selectedIndex = computed(() => {
  const points = trail.value?.points ?? []
  const index = points.findIndex((p) => p.id === active.value)
  return index < 0 ? points.length - 1 : index
})
const selected = computed(() => trail.value?.points[selectedIndex.value])
const highlighted = computed(() => {
  if (mode.value === 'today') return selected.value?.id
  return trail.value?.stops.find((p) => p.place_id === selected.value?.place_id)?.id
})
const summary = computed(() => {
  if (!trail.value || !data.value) return ''
  if (mode.value === 'today') {
    if (props.authorId && !latestDay.value) return ''
    const day = displayedDay.value
    const label =
      day.slice(0, 4) === today.value.slice(0, 4) ? day.slice(5).replace('-', ' 月 ') + ' 日' : day
    return label + ' · ' + data.value.total + ' 条'
  }
  if (mode.value === 'frequent') return trail.value.stops.length + ' 个常去地点'
  return trail.value.dayCount + ' 天 · ' + trail.value.points.length + ' 条'
})
const emptyText = computed(() => {
  if (mode.value === 'frequent' && data.value?.points.length) return '这段时间还没有到访满 2 天的地点'
  if (props.authorId)
    return mode.value === 'today' ? '还没有收到带具体位置的分享' : '这段时间没有可显示的分享地点'
  if (mode.value === 'today') {
    if (data.value?.total) return '这天的 ' + data.value.total + ' 条足迹都没有标记地点'
    return displayedDay.value === today.value ? '今天还没有足迹' : '这天还没有足迹'
  }
  if (data.value?.total) return '这段时间的足迹还没有标记具体位置'
  return '这段时间还没有足迹'
})
let request: AbortController | undefined
async function load(background = false) {
  request?.abort()
  const controller = new AbortController()
  request = controller
  error.value = ''
  if (!background) {
    data.value = undefined
    active.value = ''
  }
  try {
    const result = await api<FootprintData>('/records/routes?' + query.value, {
      signal: controller.signal,
    })
    if (controller.signal.aborted) return
    if (useLatestDay.value && mode.value === 'today')
      latestDay.value = result.points[0]?.occurred_at.slice(0, 10) || ''
    // Keep the current zoom and selection if a background check found no changes.
    if (!background || JSON.stringify(result) !== JSON.stringify(data.value)) data.value = result
  } catch (e) {
    if (controller.signal.aborted) return
    data.value = undefined
    if (props.authorId && e instanceof ApiError && e.status === 404) emit('accessLost')
    error.value = (e as Error).message
  } finally {
    if (request === controller) request = undefined
  }
}
function move(step: number) {
  const point = trail.value?.points[selectedIndex.value + step]
  if (point) active.value = point.id
}
function refreshDay() {
  const day = currentDay()
  today.value = day
  if (!document.hidden && !request) load(true)
}
useExpiry(
  () => data.value?.points ?? [],
  () => {
    if (!data.value) return
    if (props.authorId) data.value = undefined
    else
      data.value = {
        ...data.value,
        points: data.value.points.map((p) => (hasExpired(p) ? { ...p, expires_at: null, reactions: [] } : p)),
      }
    void load(true)
  },
)
watch(mode, () => {
  active.value = ''
})
watch(query, () => load(), { immediate: true })
let timer = 0
onMounted(() => {
  window.addEventListener('focus', refreshDay)
  timer = window.setInterval(refreshDay, props.authorId ? 20000 : 60000)
})
onBeforeUnmount(() => {
  request?.abort()
  window.removeEventListener('focus', refreshDay)
  clearInterval(timer)
})
</script>

<template>
  <section class="soc-card footprint-map" :aria-label="authorId ? '分享给我的足迹地图' : '我的足迹地图'">
    <header class="heading">
      <h2>
        <RouterLink :to="listPath"><Footprints :size="19" />{{ title }}</RouterLink>
      </h2>
      <DiaryCalendar
        v-if="!authorId && mode === 'today'"
        :today="today"
        :day="displayedDay"
        @choose="chooseDay"
      />
      <span v-else class="totals">{{ summary }}</span>
      <RouterLink v-if="authorId" class="together" :to="'/me/pair/' + authorId">
        <PanelsTopLeft :size="16" />两人回看
      </RouterLink>
      <slot name="action">
        <RouterLink class="records-link" :to="datedList" aria-label="足迹列表"
          ><List :size="16" />足迹列表<ChevronRight :size="15"
        /></RouterLink>
      </slot>
    </header>
    <div class="modes" role="group" aria-label="路线视图">
      <button
        v-for="(name, key) in modes"
        :key="key"
        type="button"
        :aria-pressed="mode === key"
        @click="mode = key"
      >
        <component :is="modeIcons[key]" :size="16" />{{ name }}
      </button>
    </div>
    <DiaryDays
      v-if="!authorId && mode === 'today'"
      :start="weekStart"
      :size="7"
      :today="today"
      :selected="displayedDay"
      @choose="chooseDay"
    />
    <div v-if="mode !== 'today'" class="period" role="group" aria-label="足迹日期范围">
      <button
        v-for="preset in presets"
        :key="preset"
        type="button"
        :aria-pressed="days === preset"
        @click="days = preset"
      >
        近 {{ preset }} 天
      </button>
      <button type="button" :aria-pressed="!days" @click="chooseDates">
        <CalendarDays :size="14" />自定义
      </button>
      <button v-if="!days" type="button" class="dates" @click="chooseDates">
        {{ custom.since }} 至 {{ custom.until }}
      </button>
    </div>
    <div class="canvas" :class="{ vacant: data && !selected }" :aria-busy="!data && !error">
      <GeoMap
        v-if="trail && selected"
        :trail="trail"
        :active="highlighted"
        :entrance="mode === 'today' ? displayedDay : undefined"
        @select="active = $event"
      />
      <div v-if="error" role="alert" class="placeholder">
        <span>{{ error }}</span
        ><button class="btn sm" @click="load()"><RotateCw :size="15" />重试</button>
      </div>
      <div v-else-if="!trail" role="status" class="placeholder loading">正在加载足迹…</div>
      <div v-else-if="!selected" class="placeholder" role="status">
        <span>{{ emptyText }}</span>
        <button
          v-if="mode === 'frequent' && data?.points.length"
          type="button"
          class="btn sm"
          @click="mode = 'all'"
        >
          查看全部路线
        </button>
        <RouterLink
          v-else-if="!authorId && mode === 'today' && data?.total"
          class="btn sm primary"
          :to="replayLink"
          ><Play :size="14" fill="currentColor" /> 回看这天</RouterLink
        >
        <RouterLink v-else-if="authorId || data?.total" class="btn sm" :to="datedList">查看记录</RouterLink>
        <RouterLink
          v-else-if="mode === 'today' && displayedDay < today"
          class="btn sm primary"
          :to="{ path: '/record', query: { date: displayedDay } }"
          ><Plus :size="16" />补记这天</RouterLink
        >
        <RouterLink v-else class="btn sm primary" to="/record"><Plus :size="16" />记一条</RouterLink>
      </div>
    </div>
    <template v-if="selected && trail">
      <div v-if="mode === 'frequent'" class="legend">
        <span>数字表示到访天数（≥2）</span>
        <span class="scale" v-if="trail.legs.length" aria-label="相同方向经过次数">
          <span v-for="(color, i) in frequencyColors" :key="color"
            ><i :style="{ backgroundColor: color, height: i + 2 + 'px' }" />{{
              ['1 次', '2 次', '≥3 次'][i]
            }}</span
          >
        </span>
        <span v-else>暂无同日连线</span>
      </div>
      <div v-else-if="mode === 'all' && trail.legs.length" class="legend">
        <span>按天分色 · 箭头表示行进方向</span>
        <span>{{ trail.stops.length }} 个地点</span>
      </div>
      <footer class="selection" aria-live="polite">
        <RouterLink :key="selected.id" :to="'/records/' + selected.id" class="preview">
          <img v-if="selected.media_id" alt="" :src="mediaUrl(selected.media_id, true)" />
          <span v-else class="pin"><MapPin :size="19" /></span>
          <span class="copy">
            <span class="label"
              ><b>{{ selected.name }}</b
              ><time :datetime="selected.occurred_at">{{
                selected.occurred_at.slice(mode === 'today' ? 11 : 5, 16).replace('T', ' ')
              }}</time></span
            >
            <span class="excerpt">{{
              selected.body || (selected.media_id ? '查看足迹照片' : '已到访')
            }}</span>
          </span>
        </RouterLink>
        <div v-if="trail.points.length > 1 || (!authorId && mode === 'today')" class="stepper">
          <button
            v-if="trail.points.length > 1"
            type="button"
            :disabled="selectedIndex === 0"
            aria-label="上一条足迹"
            @click="move(-1)"
          >
            <ChevronLeft :size="18" />
          </button>
          <RouterLink
            v-if="!authorId && mode === 'today'"
            :to="replayLink"
            class="replay"
            aria-label="回看这天"
            title="回看这天"
            ><Play :size="16" fill="currentColor"
          /></RouterLink>
          <button
            v-if="trail.points.length > 1"
            type="button"
            :disabled="selectedIndex === trail.points.length - 1"
            aria-label="下一条足迹"
            @click="move(1)"
          >
            <ChevronRight :size="18" />
          </button>
        </div>
      </footer>
    </template>
    <div v-if="authorId && selected" class="pair-tools">
      <ReactionBar
        :id="selected.id"
        :value="selected.reactions?.[0]"
        compact
        @change="load(true)"
        @unavailable="load()"
      />
    </div>
    <RouterLink v-else-if="selected?.reactions?.length" :to="'/records/' + selected.id" class="feedback">
      好友回应 ·
      {{ [...new Set(selected.reactions.map((name) => reactions[name]))].join('、')
      }}<ChevronRight :size="15" />
    </RouterLink>
    <Modal v-model="choosing" title="自定义时间范围">
      <form class="date-form" @submit.prevent="applyDates">
        <label class="field"
          >开始日期<input v-model="draft.since" type="date" aria-label="开始日期" :max="today" required
        /></label>
        <label class="field"
          >结束日期<input v-model="draft.until" type="date" aria-label="结束日期" :max="today" required
        /></label>
        <p class="error" role="alert" v-if="rangeError">{{ rangeError }}</p>
        <button type="submit" class="btn primary">应用</button>
      </form>
    </Modal>
  </section>
</template>
<style scoped>
.footprint-map {
  --gutter: 18px;
  padding: 0;
  overflow: hidden;
  min-width: 0;
}
.pair-tools,
.feedback,
.together {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  min-height: 44px;
  color: var(--brand-strong);
  font-size: 13px;
  font-weight: 650;
}
.pair-tools,
.feedback {
  margin: 0 var(--gutter);
  padding-block: 5px 9px;
  border-top: 1px solid var(--line);
}
.pair-tools :deep(.replies) {
  flex: 1 1 264px;
}
.together {
  flex: none;
  flex-wrap: nowrap;
  margin-left: auto;
  padding-inline: 10px;
  min-height: 36px;
  background: var(--soft);
  border-radius: 18px;
  justify-content: center;
}
.heading .together + .records-link {
  margin-left: 0;
}
@media (max-width: 370px) {
  .together svg {
    display: none;
  }
}
.heading,
.heading h2,
.records-link,
.period,
.period button,
.preview,
.label,
.selection,
.stepper,
.legend,
.scale,
.scale span {
  display: flex;
  align-items: center;
  min-width: 0;
}
.heading {
  gap: 10px;
  padding: 6px var(--gutter) 4px;
}
.heading h2 a {
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
}
.heading h2 {
  gap: 6px;
  flex: none;
  font-size: 18px;
}
.heading h2 svg {
  width: 28px;
  height: 28px;
  padding: 5px;
  border-radius: 50%;
  color: white;
  background: var(--leaf);
  transform: rotate(-18deg);
}
.records-link {
  color: var(--brand);
  margin-left: auto;
  min-height: 44px;
  gap: 4px;
  font-size: 13px;
  font-weight: 600;
  flex: none;
}
.totals,
.legend,
.excerpt,
time {
  color: var(--muted);
  font-size: 12px;
}
.totals {
  font-family: var(--display);
  font-weight: 600;
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
}
.modes {
  margin: 0 var(--gutter) 12px;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 3px;
  border-radius: 99px;
  background: var(--bg);
}
.modes button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border-radius: inherit;
  min-height: 38px;
  font-size: 14px;
  color: var(--muted);
  font-weight: 600;
  transition:
    background 0.2s,
    color 0.2s,
    box-shadow 0.2s;
}
.modes button:hover {
  color: var(--brand);
}
.modes button[aria-pressed='true'] {
  background: var(--brand);
  color: white;
  box-shadow: 0 3px 6px #14783d22;
}
.period {
  margin: -7px var(--gutter) 6px;
  gap: 6px;
  flex-wrap: wrap;
}
.period button {
  min-height: 38px;
  gap: 4px;
  justify-content: center;
  font-size: 13px;
  flex: 1;
  white-space: nowrap;
  color: var(--muted);
  border-radius: 30px;
}
.period button[aria-pressed='true'],
.period .dates {
  color: var(--brand);
  font-weight: 650;
  background: var(--soft);
}
.period .dates {
  flex-basis: 100%;
  background: none;
  font-size: 13px;
  min-height: 28px;
}
.canvas {
  position: relative;
  isolation: isolate;
  height: 340px;
  background: var(--bg);
  overflow: hidden;
}
.canvas.vacant {
  height: 136px;
  background-image: radial-gradient(var(--line) 1px, transparent 1px);
  background-size: 14px 14px;
}
.vacant .placeholder {
  max-width: calc(100% - 20px);
  background: none;
  box-shadow: none;
}
.placeholder {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  z-index: 1;
  display: grid;
  justify-items: center;
  gap: 12px;
  width: max-content;
  max-width: calc(100% - 94px);
  text-align: center;
  padding: 14px 18px;
  border-radius: 16px;
  background: #fffffff5;
  box-shadow: 0 2px 14px #31584b15;
  font-size: 14px;
}
.placeholder.loading {
  color: var(--muted);
  box-shadow: none;
  background: none;
}
.selection,
.legend {
  padding: 0 var(--gutter);
  justify-content: space-between;
  gap: 8px;
}
.legend {
  min-height: 30px;
  padding-block: 6px;
  gap: 3px;
  flex-wrap: wrap;
  background: var(--bg);
}
.scale {
  gap: 9px;
}
.scale span {
  gap: 4px;
  white-space: nowrap;
}
.scale i {
  display: block;
  width: 15px;
  border-radius: 3px;
}
.selection {
  min-height: 72px;
  padding-block: 10px;
}
.preview {
  gap: 10px;
  flex: 1;
  animation: reveal 0.17s ease-out;
}
.preview:hover b,
.stepper :enabled:hover,
.period button:hover {
  color: var(--brand);
}
.preview img,
.pin {
  width: 48px;
  height: 48px;
  border-radius: 14px;
  flex: none;
  object-fit: cover;
}
.pin {
  display: grid;
  place-items: center;
  background: var(--soft);
  color: var(--brand);
}
.copy {
  min-width: 0;
  display: grid;
  gap: 2px;
}
.label {
  gap: 7px;
  font-size: 14px;
}
.label b,
.excerpt {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
time {
  flex: none;
  font-family: var(--display);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.excerpt {
  font-size: 13px;
}
.stepper {
  gap: 4px;
}
.stepper button,
.stepper .replay {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  color: var(--brand);
  background: var(--bg);
  transition: background 0.16s;
}
.stepper .replay {
  background: var(--brand);
  color: white;
  box-shadow: 0 3px 10px #0f834126;
}
.stepper .replay:hover {
  background: var(--brand-strong);
}
.stepper .replay:active {
  scale: 0.94;
}
.stepper button:enabled {
  background: var(--soft);
}
.stepper button:enabled:hover {
  color: white;
  background: var(--brand);
}
.stepper button:disabled {
  opacity: 0.3;
}
.date-form {
  display: grid;
  gap: 16px;
  grid-template-columns: minmax(0, 1fr);
}
.date-form input {
  min-height: 44px;
  max-width: 100%;
  font-size: 16px;
}
@keyframes reveal {
  from {
    opacity: 0.4;
    transform: translateY(3px);
  }
}
@media (max-width: 899px) {
  .footprint-map {
    --gutter: 13px;
  }
  .heading {
    gap: 8px;
    padding-block: 3px 1px;
  }
  .heading h2 {
    font-size: 16px;
  }
  .canvas {
    height: clamp(235px, 34svh, 320px);
  }
  .modes {
    margin-bottom: 10px;
  }
  .selection {
    min-height: 66px;
    gap: 3px;
    padding-right: 6px;
  }
  .stepper button,
  .stepper .replay {
    width: 40px;
    height: 40px;
  }
  .preview img,
  .pin {
    width: 40px;
    height: 40px;
  }
  .preview {
    gap: 8px;
  }
  .period {
    gap: 3px;
  }
  .legend {
    font-size: 12px;
  }
  .scale {
    gap: 6px;
  }
  .scale i {
    width: 10px;
  }
}
@media (max-width: 389px) {
  .records-link svg:first-child,
  .modes svg,
  .heading h2 svg {
    display: none;
  }
}
@media (max-width: 359px) {
  .footprint-map {
    --gutter: 9px;
  }
  .label {
    flex-wrap: wrap;
    gap: 1px 5px;
  }
  .preview img,
  .pin {
    display: none;
  }
}
</style>
