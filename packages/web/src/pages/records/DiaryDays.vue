<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { AudioLines, ChevronRight, PencilLine, RotateCw } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, mediaUrl } from '@/api/client'
import { shiftDay } from '@/time'
import { useExpiry } from './expiry'

type CalendarDay = components['schemas']['CalendarDay']
type PairDay = components['schemas']['PairCalendarDay']
type Tile = CalendarDay & { pair?: PairDay }
const props = defineProps<{
  start: string
  size: number
  selected: string
  today: string
  month?: boolean
  partner?: { id: string; display_name: string }
}>()
const emit = defineEmits<{ choose: [day: string] }>()
const entries = ref<Tile[]>([])
const error = ref('')
const loading = ref(false)
const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const offset = computed(() => (new Date(props.start + 'T00:00:00Z').getUTCDay() + 6) % 7)
const labels = computed(() =>
  props.month ? weekdays : weekdays.map((_, i) => weekdays[(offset.value + i) % 7]),
)
const count = computed(() => entries.value.reduce((total, entry) => total + entry.count, 0))
const together = computed(() => entries.value.filter((e) => e.pair?.own_count && e.pair.friend_count))
const suggestion = computed(() => {
  const candidates = props.partner ? together.value : entries.value
  const most = [...candidates].sort((a, b) => b.count - a.count || b.day.localeCompare(a.day))[0]
  if (!most || most.day === props.selected || most.count < 2) return
  const selected = entries.value.find((e) => e.day === props.selected)
  if (!props.month && (selected?.count ?? 0) >= 2) return
  return most
})
function describe(day: string, entry?: Tile) {
  if (day > props.today || loading.value || error.value) return day
  if (!props.partner) return day + '，' + (entry?.count || 0) + ' 条足迹'
  return (
    day +
    '，我 ' +
    (entry?.pair?.own_count || 0) +
    ' 条，' +
    props.partner.display_name +
    ' ' +
    (entry?.pair?.friend_count || 0) +
    ' 条'
  )
}
const dates = computed(() => {
  const byDate = new Map(entries.value.map((entry) => [entry.day, entry]))
  return Array.from({ length: props.size }, (_, i) => {
    const day = shiftDay(props.start, i)
    return { day, entry: byDate.get(day), number: Number(day.slice(8)) }
  })
})
let request: AbortController | undefined
let timer = 0
async function load(background = false) {
  request?.abort()
  const controller = new AbortController()
  request = controller
  if (!background) loading.value = true
  error.value = ''
  const query = new URLSearchParams({ since: props.start, until: shiftDay(props.start, props.size - 1) })
  try {
    let result: Tile[]
    if (props.partner) {
      const rows = await api<PairDay[]>('/pair-days/' + props.partner.id + '/calendar?' + query, {
        signal: controller.signal,
      })
      result = rows.map((pair) => ({
        day: pair.day,
        count: pair.own_count + pair.friend_count,
        cover_id: pair.own_photo ?? pair.friend_photo ?? null,
        has_voice: false,
        pair,
      }))
    } else {
      result = await api<CalendarDay[]>('/me/calendar?' + query, { signal: controller.signal })
    }
    if (!controller.signal.aborted) entries.value = result
  } catch (e) {
    if (!controller.signal.aborted) {
      entries.value = []
      error.value = (e as Error).message
    }
  } finally {
    if (request === controller) {
      loading.value = false
      request = undefined
    }
  }
}
function refresh() {
  if (!document.hidden && !request) void load(true)
}
function reset() {
  entries.value = []
  void load()
}
watch([() => props.start, () => props.partner?.id], reset, { immediate: true })
useExpiry(() => entries.value.flatMap((e) => (e.pair ? [e.pair] : [])), reset)
onMounted(() => {
  window.addEventListener('focus', refresh)
  if (props.partner) timer = window.setInterval(refresh, 20000)
})
onBeforeUnmount(() => {
  request?.abort()
  window.clearInterval(timer)
  window.removeEventListener('focus', refresh)
})
</script>

<template>
  <div v-if="partner" class="calendar-key small">
    <span><i />我的足迹</span>
    <span><i class="friend" />{{ partner.display_name }}分享给我</span>
  </div>
  <div
    class="diary-days"
    :class="{ month, 'paired-month': partner }"
    role="group"
    :aria-label="month ? '本月足迹' : '一周足迹'"
    :aria-busy="loading"
  >
    <span v-for="label in labels" :key="label" class="weekday" aria-hidden="true">{{ label }}</span>
    <button
      v-for="({ day, entry, number }, index) in dates"
      :key="day"
      class="day"
      type="button"
      :style="month && index === 0 ? { gridColumnStart: offset + 1 } : undefined"
      :class="{ filled: !!entry, image: entry?.cover_id, voice: entry?.has_voice }"
      :disabled="day > today"
      :aria-label="describe(day, entry)"
      :aria-current="day === today ? 'date' : undefined"
      :aria-pressed="day === selected"
      @click="emit('choose', day)"
    >
      <span class="tile">
        <template v-if="entry?.pair">
          <img
            v-if="entry.pair.own_photo"
            :class="{ left: entry.pair.friend_photo }"
            :src="mediaUrl(entry.pair.own_photo, true)"
            alt=""
            @error="entry.pair.own_photo = null"
          />
          <img
            v-if="entry.pair.friend_photo"
            :class="{ right: entry.pair.own_photo }"
            :src="mediaUrl(entry.pair.friend_photo, true)"
            alt=""
            @error="entry.pair.friend_photo = null"
          />
          <span class="pair-dots"
            ><i v-if="entry.pair.own_count" /><i v-if="entry.pair.friend_count" class="friend"
          /></span>
        </template>
        <img
          v-else-if="entry?.cover_id"
          :src="mediaUrl(entry.cover_id, true)"
          alt=""
          @error="entry.cover_id = null"
        />
        <b>{{ day === today && !month ? '今' : number }}</b>
        <component
          v-if="entry && !entry.cover_id && !partner"
          :is="entry.has_voice ? AudioLines : PencilLine"
          :size="13"
        />
      </span>
    </button>
  </div>
  <button v-if="error" class="retry" type="button" :title="error" @click="load()">
    <RotateCw :size="14" />重新加载日历
  </button>
  <p v-else-if="month" class="month-summary" aria-live="polite">
    <template v-if="loading">正在整理足迹…</template>
    <template v-else-if="!count">这个月还没有记录</template>
    <template v-else-if="partner"
      >{{ entries.length }} 天有足迹，其中 {{ together.length }} 天两人都有记录</template
    >
    <template v-else>记录了 {{ entries.length }} 天，共 {{ count }} 条足迹</template>
  </p>
  <button
    v-if="suggestion && !error && !loading"
    type="button"
    class="featured"
    :class="{ compact: !month }"
    @click="emit('choose', suggestion.day)"
  >
    <span>{{ Number(suggestion.day.slice(5, 7)) }} 月 {{ Number(suggestion.day.slice(8)) }} 日</span>
    <span v-if="suggestion.pair" class="small"
      >我 {{ suggestion.pair.own_count }} 条 · {{ partner?.display_name }}
      {{ suggestion.pair.friend_count }} 条</span
    >
    <span v-else class="small">{{ suggestion.count }} 条足迹</span>
    <strong>{{ month ? '查看这天' : '看看这天' }}<ChevronRight :size="14" /></strong>
  </button>
</template>

<style scoped>
.diary-days {
  --size: 41px;
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  text-align: center;
  gap: 1px;
  margin: -3px var(--gutter) 10px;
  font-variant-numeric: tabular-nums;
}
.month {
  --size: clamp(36px, 11vw, 56px);
  margin: 5px -4px 10px;
  row-gap: 5px;
}
.weekday {
  font-size: 11px;
  color: var(--muted);
}
.month .weekday {
  font-size: 13px;
}
.day {
  min-height: 44px;
  display: grid;
  place-items: center;
  border-radius: 12px;
}
.tile {
  position: relative;
  width: min(calc(100% - 5px), var(--size));
  aspect-ratio: 1;
  border-radius: 11px;
  display: grid;
  align-content: center;
  justify-items: center;
  overflow: hidden;
  font-size: 14px;
  line-height: 1.2;
  color: var(--muted);
  background: var(--bg);
  isolation: isolate;
  transition:
    transform 180ms ease,
    box-shadow 180ms ease;
}
.month .tile {
  font-size: 15px;
}
.day:not(:disabled):hover .tile {
  transform: translateY(-2px);
}
.day:active .tile {
  transform: scale(0.92);
}
.day:disabled {
  opacity: 0.35;
}
.filled .tile {
  color: var(--brand-strong);
  background: var(--soft);
}
.filled.voice .tile {
  color: #8c4b13;
  background: #ffefcc;
}
.day[aria-current] .tile {
  color: var(--brand);
  background: #e6f8d6;
}
.day[aria-pressed='true'] .tile {
  color: white;
  background: var(--brand);
  box-shadow:
    0 0 0 2px white,
    0 0 0 4px var(--leaf);
}
.day.image .tile {
  color: white;
  background: #0b211a;
  text-shadow: 0 1px 4px #09190a;
}
.tile img {
  position: absolute;
  z-index: -1;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0.72;
}
.month-summary,
.retry {
  text-align: center;
  color: var(--muted);
  font-size: 13px;
}
.retry {
  display: flex;
  gap: 6px;
  align-items: center;
  margin: 0 auto;
  min-height: 40px;
}
@media (max-width: 360px) {
  .tile,
  .month .tile {
    font-size: 13px;
    border-radius: 9px;
  }
  .tile svg {
    width: 11px;
    height: 11px;
  }
}
.calendar-key,
.calendar-key span,
.pair-dots,
.featured,
.featured strong {
  display: flex;
  align-items: center;
  gap: 6px;
}
.calendar-key {
  justify-content: center;
  color: var(--muted);
  gap: 14px;
  margin-bottom: 12px;
}
.calendar-key span {
  overflow-wrap: anywhere;
}
.calendar-key span:first-child {
  flex: none;
}
.calendar-key i,
.pair-dots i {
  background: #179357;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex: none;
}
.calendar-key .friend,
.pair-dots .friend {
  background: #d35580;
}
.pair-dots {
  position: absolute;
  bottom: 4px;
  left: 50%;
  transform: translateX(-50%);
  gap: 2px;
}
.pair-dots i {
  border: 1px solid white;
  box-shadow: 0 1px 4px #23312324;
}
.paired-month .filled b {
  transform: translateY(-3px);
}
.day.image .tile img.left,
.day.image .tile img.right {
  width: 50%;
}
.day.image .tile img.right {
  left: 50%;
  border-left: 1px solid #fff8;
}
.featured {
  background: linear-gradient(110deg, #e8f8ea, #f4faf2);
  border-radius: 14px;
  padding: 11px 12px;
  width: 100%;
  margin-top: 12px;
  font-size: 14px;
  color: var(--brand-strong);
}
.featured span:first-child {
  font-weight: 700;
  white-space: nowrap;
}
.featured span.small {
  color: var(--muted);
  text-overflow: ellipsis;
  white-space: nowrap;
  overflow: hidden;
}
.featured strong {
  margin-left: auto;
  gap: 2px;
  white-space: nowrap;
  font-size: 13px;
}
.featured.compact {
  padding: 5px 11px;
  margin: -2px var(--gutter) 10px;
  width: calc(100% - var(--gutter) * 2);
  min-height: 36px;
  font-size: 13px;
}
@media (max-width: 370px) {
  .pair-dots {
    bottom: 2px;
  }
  .featured {
    padding-inline: 8px;
  }
  .featured,
  .featured strong,
  .featured .small {
    font-size: 12px;
  }
}
</style>
