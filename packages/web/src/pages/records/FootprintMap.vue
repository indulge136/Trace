<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Footprints,
  List,
  MapPin,
  Plus,
  RotateCw,
} from 'lucide-vue-next'
import { api, mediaUrl } from '@/api/client'
import { useApp } from '@/store'
import { localInput } from '@/time'
import GeoMap from '@/components/GeoMap.vue'
import Modal from '@/components/Modal.vue'
import { buildTrail, frequencyColors, type FootprintData, type RouteMode } from '@/components/footprints'

const app = useApp()
const modes = { today: '今日足迹', frequent: '高频路线', all: '全部路线' }
const mode = ref<RouteMode>('today')
const presets = [7, 30, 90]
const days = ref(30)
const currentDay = () => localInput(new Date(), app.me?.timezone).slice(0, 10)
const today = ref(currentDay())
const custom = ref({ since: '', until: '' })
const choosing = ref(false)
const draft = ref({ since: '', until: '' })
const rangeError = ref('')
const range = computed(() => {
  if (mode.value === 'today') return { since: today.value, until: today.value }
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
const query = computed(() => new URLSearchParams(range.value).toString())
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
  if (mode.value === 'today')
    return today.value.slice(5).replace('-', ' 月 ') + ' 日 · ' + data.value.total + ' 条'
  if (mode.value === 'frequent') return trail.value.stops.length + ' 个常去地点'
  return trail.value.dayCount + ' 天 · ' + trail.value.points.length + ' 条'
})
const emptyText = computed(() => {
  if (mode.value === 'frequent' && data.value?.points.length) return '这段时间还没有到访满 2 天的地点'
  if (data.value?.total) return '这段时间的足迹还没有标记具体位置'
  return mode.value === 'today' ? '今天还没有足迹' : '这段时间还没有足迹'
})
let request: AbortController | undefined
async function load() {
  request?.abort()
  const controller = new AbortController()
  request = controller
  error.value = ''
  data.value = undefined
  active.value = ''
  try {
    const result = await api<FootprintData>('/records/routes?' + query.value, { signal: controller.signal })
    if (!controller.signal.aborted) data.value = result
  } catch (e) {
    if (!controller.signal.aborted) error.value = (e as Error).message
  }
}
function move(step: number) {
  const point = trail.value?.points[selectedIndex.value + step]
  if (point) active.value = point.id
}
function refreshDay() {
  today.value = currentDay()
}
watch(mode, () => {
  active.value = ''
})
watch(query, load, { immediate: true })
let timer = 0
onMounted(() => {
  window.addEventListener('focus', refreshDay)
  timer = window.setInterval(refreshDay, 60000)
})
onBeforeUnmount(() => {
  request?.abort()
  window.removeEventListener('focus', refreshDay)
  clearInterval(timer)
})
</script>

<template>
  <section class="soc-card footprint-map" aria-label="我的足迹地图">
    <header class="heading">
      <h2>
        <RouterLink to="/me/records"><Footprints :size="19" />我的足迹</RouterLink>
      </h2>
      <span class="totals">{{ summary }}</span>
      <RouterLink class="records-link" to="/me/records" aria-label="足迹列表"
        ><List :size="16" />足迹列表<ChevronRight :size="15"
      /></RouterLink>
    </header>
    <div class="modes" role="group" aria-label="路线视图">
      <button
        v-for="(name, key) in modes"
        :key="key"
        type="button"
        :aria-pressed="mode === key"
        @click="mode = key"
      >
        {{ name }}
      </button>
    </div>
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
    <div class="canvas" :aria-busy="!data && !error">
      <GeoMap v-if="trail" :trail="trail" :active="highlighted" @select="active = $event" />
      <div v-if="error" role="alert" class="placeholder">
        <span>{{ error }}</span
        ><button class="btn sm" @click="load"><RotateCw :size="15" />重试</button>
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
        <RouterLink v-else-if="data?.total" class="btn sm" to="/me/records">查看记录</RouterLink>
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
            <span class="excerpt">{{ selected.body || '查看足迹照片' }}</span>
          </span>
        </RouterLink>
        <div v-if="trail.points.length > 1" class="stepper">
          <button type="button" :disabled="selectedIndex === 0" aria-label="上一条足迹" @click="move(-1)">
            <ChevronLeft :size="18" />
          </button>
          <button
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
  padding: 5px var(--gutter) 3px;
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
}
.heading svg,
.records-link {
  color: var(--brand);
}
.records-link {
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
  color: var(--soc-muted);
  font-size: 12px;
}
.totals {
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
}
.modes {
  margin: 0 var(--gutter) 13px;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 3px;
  border-radius: 13px;
  background: #f0f4f2;
}
.modes button {
  border-radius: 10px;
  min-height: 38px;
  font-size: 14px;
  color: #4f6b63;
  font-weight: 550;
  transition:
    background 0.2s,
    color 0.2s,
    box-shadow 0.2s;
}
.modes button[aria-pressed='true'] {
  background: var(--brand);
  color: white;
  font-weight: 650;
  box-shadow: 0 2px 5px #0e695125;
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
  color: var(--soc-muted);
  border-radius: 10px;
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
  background: #edf2ee;
  overflow: hidden;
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
  color: var(--soc-muted);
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
  background: #f7faf8;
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
  width: 44px;
  height: 44px;
  border-radius: 12px;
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
  font-variant-numeric: tabular-nums;
}
.excerpt {
  font-size: 13px;
}
.stepper button {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 12px;
  color: var(--brand);
}
.stepper button:enabled {
  background: var(--bg);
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
  .stepper button {
    width: 40px;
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
@media (max-width: 359px) {
  .records-link svg:first-child,
  .heading h2 svg {
    display: none;
  }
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
