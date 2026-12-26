<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { AudioLines, PencilLine, RotateCw } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, mediaUrl } from '@/api/client'
import { shiftDay } from '@/time'

type CalendarDay = components['schemas']['CalendarDay']
const props = defineProps<{
  start: string
  size: number
  selected: string
  today: string
  month?: boolean
}>()
const emit = defineEmits<{ choose: [day: string] }>()
const entries = ref<CalendarDay[]>([])
const error = ref('')
const loading = ref(false)
const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const offset = computed(() => (new Date(props.start + 'T00:00:00Z').getUTCDay() + 6) % 7)
const labels = computed(() =>
  props.month ? weekdays : weekdays.map((_, i) => weekdays[(offset.value + i) % 7]),
)
const count = computed(() => entries.value.reduce((total, entry) => total + entry.count, 0))
const dates = computed(() => {
  const byDate = new Map(entries.value.map((entry) => [entry.day, entry]))
  return Array.from({ length: props.size }, (_, i) => {
    const day = shiftDay(props.start, i)
    return { day, entry: byDate.get(day), number: Number(day.slice(8)) }
  })
})
let request: AbortController | undefined
async function load() {
  request?.abort()
  const controller = new AbortController()
  request = controller
  loading.value = true
  error.value = ''
  const query = new URLSearchParams({ since: props.start, until: shiftDay(props.start, props.size - 1) })
  try {
    const result = await api<CalendarDay[]>('/me/calendar?' + query, { signal: controller.signal })
    if (!controller.signal.aborted) entries.value = result
  } catch (e) {
    if (!controller.signal.aborted) error.value = (e as Error).message
  } finally {
    if (request === controller) loading.value = false
  }
}
watch(
  () => props.start,
  () => {
    entries.value = []
    load()
  },
  { immediate: true },
)
onMounted(() => window.addEventListener('focus', load))
onBeforeUnmount(() => {
  request?.abort()
  window.removeEventListener('focus', load)
})
</script>

<template>
  <div
    class="diary-days"
    :class="{ month }"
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
      :aria-label="day + (day > today || loading || error ? '' : '，' + (entry?.count || 0) + ' 条足迹')"
      :aria-current="day === today ? 'date' : undefined"
      :aria-pressed="day === selected"
      @click="emit('choose', day)"
    >
      <span class="tile">
        <img
          v-if="entry?.cover_id"
          :src="mediaUrl(entry.cover_id, true)"
          alt=""
          @error="entry.cover_id = null"
        />
        <b>{{ day === today && !month ? '今' : number }}</b>
        <component
          v-if="entry && !entry.cover_id"
          :is="entry.has_voice ? AudioLines : PencilLine"
          :size="13"
        />
      </span>
    </button>
  </div>
  <button v-if="error" class="retry" type="button" :title="error" @click="load">
    <RotateCw :size="14" />重新加载日历
  </button>
  <p v-else-if="month" class="month-summary" aria-live="polite">
    {{
      loading
        ? '正在整理足迹…'
        : count
          ? '记录了 ' + entries.length + ' 天，共 ' + count + ' 条足迹'
          : '这个月还没有记录'
    }}
  </p>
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
</style>
