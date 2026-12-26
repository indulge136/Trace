<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  Footprints,
  List,
  Pause,
  Play,
  Plus,
  RotateCcw,
  SkipBack,
  SkipForward,
  Ticket,
} from 'lucide-vue-next'
import { api } from '@/api/client'
import { useApp } from '@/store'
import { isDay, localInput, shiftDay } from '@/time'
import type { FeedRecord } from '@/types'
import { buildDayTrail, trailThrough } from '@/components/footprints'
import { usePlayback } from './usePlayback'
import { useExpiry } from './expiry'
import ReplayMap from './ReplayMap.vue'
import DiaryEntry from './DiaryEntry.vue'
import DiaryCalendar from './DiaryCalendar.vue'
import DayTicket from '../life/DayTicket.vue'

type Day = { items: FeedRecord[]; segments: string[][] }
const route = useRoute()
const router = useRouter()
const app = useApp()
const today = localInput(new Date(), app.me?.timezone).slice(0, 10)
const date = computed(() => {
  const requested = route.query.date
  return isDay(requested) && requested <= shiftDay(today, 1) ? requested : today
})
const day = shallowRef<Day>()
const makingTicket = ref(false)
const error = ref('')
const entries = computed(() => day.value?.items ?? [])
const { cursor, max, playhead, playing, progress, elapsed, reduced, start, pause, seek, stepBack } =
  usePlayback(() => entries.value.length, 2800)
const active = computed(() => entries.value[cursor.value])
const trail = computed(() => buildDayTrail(entries.value, day.value?.segments ?? []))
const arrived = computed(() =>
  trailThrough(trail.value, new Set(entries.value.slice(0, cursor.value + 1).map((item) => item.id))),
)
const mapped = computed(() => arrived.value.points.some((p) => p.id === active.value?.id))
const nextLeg = computed(() =>
  trail.value.legs.find((leg) => leg.to.id === entries.value[cursor.value + 1]?.id),
)
let request: AbortController | undefined

function back() {
  if (history.state?.back) router.back()
  else router.replace({ path: '/me', query: { date: date.value } })
}
function select(id: string) {
  const index = entries.value.findIndex((item) => item.id === id)
  if (index >= 0) seek(index)
}
function choose(day: string) {
  pause()
  router.replace({ query: { date: day } })
}
function makeTicket() {
  pause()
  makingTicket.value = true
}
async function load(quiet = false) {
  request?.abort()
  const controller = new AbortController()
  request = controller
  const saved = history.state
  const current = quiet ? active.value?.id : saved?.diaryDate === date.value ? saved.diaryId : undefined
  if (!quiet) {
    pause()
    day.value = undefined
    error.value = ''
  }
  try {
    const result = await api<Day>('/records/day?scope=mine&date=' + date.value, { signal: controller.signal })
    if (controller.signal.aborted) return
    if (quiet && JSON.stringify(day.value) === JSON.stringify(result)) return
    day.value = result
    seek(result.items.findIndex((item) => item.id === current))
    if (!quiet && saved?.playDiary && !reduced.value && max.value) start()
  } catch (e) {
    if (controller.signal.aborted) return
    pause()
    error.value = (e as Error).message
    day.value = undefined
  } finally {
    if (request === controller) request = undefined
  }
}
function refresh() {
  if (!document.hidden && !request && day.value) load(true)
}
watch(date, () => load(), { immediate: true })
watch(
  () => active.value?.id,
  (id) => {
    if (!id || route.path !== '/me/day') return
    history.replaceState({ ...history.state, playDiary: false, diaryDate: date.value, diaryId: id }, '')
  },
)
useExpiry(() => entries.value, refresh)
onMounted(() => window.addEventListener('focus', refresh))
onBeforeUnmount(() => {
  request?.abort()
  window.removeEventListener('focus', refresh)
})
</script>

<template>
  <section class="day-replay" :class="{ mapped }" aria-label="日记回放">
    <header class="diary-nav">
      <button type="button" aria-label="返回" class="icon-btn" @click="back"><ArrowLeft :size="21" /></button>
      <div class="title" @click.capture="pause">
        <h1>这一天</h1>
        <DiaryCalendar :day="date" :today="today > date ? today : date" @choose="choose" />
      </div>
      <button
        v-if="active"
        type="button"
        class="make-ticket"
        :class="{ complete: cursor === max }"
        aria-label="生成足迹票根"
        @click="makeTicket"
      >
        <Ticket :size="18" />票根
      </button>
      <span v-else class="nav-space" />
    </header>
    <div v-if="error" class="empty" role="alert">
      {{ error }}<button type="button" class="btn" @click="load()">重试</button>
    </div>
    <div v-else-if="!day" class="empty" role="status">正在读取这天的足迹…</div>
    <div v-else-if="!active" class="empty">
      <Footprints :size="32" />
      <h2>这天还没有足迹</h2>
      <RouterLink :to="{ path: '/record', query: { date } }" class="btn primary"
        ><Plus :size="18" />{{ date < today ? '补记这天' : '记一条' }}</RouterLink
      >
    </div>
    <template v-else>
      <div v-if="mapped" class="replay-map" @pointerdown.capture="pause" @keydown.capture="pause">
        <ReplayMap
          own
          :trail="arrived"
          :active="active.id"
          :next-leg="nextLeg"
          :progress="progress"
          :playing="playing"
          :paused="!playing && elapsed > 0"
          :reduced="reduced"
          :overview="cursor === max"
          @select="select"
        />
      </div>
      <DiaryEntry :item="active" :key="active.id" :stop-voice="playing || makingTicket" @pause="pause" />
      <DayTicket
        v-if="makingTicket"
        :day="date"
        :entries="entries"
        :trail="trail"
        @close="makingTicket = false"
      />
      <footer class="diary-controls">
        <RouterLink :to="{ path: '/me/records', query: { date } }" aria-label="足迹列表" class="counter">
          <List :size="17" /><span aria-live="polite">{{ cursor + 1 }} / {{ entries.length }}</span>
        </RouterLink>
        <template v-if="max">
          <label class="scrub">
            <input
              type="range"
              aria-label="足迹进度"
              min="0"
              :max="max"
              step="any"
              :value="playhead"
              :aria-valuetext="'第 ' + (cursor + 1) + ' 条，' + active.occurred_at.slice(11, 16)"
              :style="{ '--played': (playhead / max) * 100 + '%' }"
              @pointerdown="pause"
              @input="seek(($event.target as HTMLInputElement).valueAsNumber)"
              @change="seek(Math.round(($event.target as HTMLInputElement).valueAsNumber))"
              @keydown.left.prevent="stepBack"
              @keydown.right.prevent="seek(cursor + 1)"
            />
          </label>
          <button
            type="button"
            class="icon-btn"
            aria-label="上一条足迹"
            :disabled="playhead === 0"
            @click="stepBack"
          >
            <SkipBack :size="19" />
          </button>
          <button
            type="button"
            class="play"
            :aria-label="playing ? '暂停回看' : '播放回看'"
            @click="playing ? pause() : start()"
          >
            <component
              :is="playing ? Pause : cursor === max ? RotateCcw : Play"
              :size="19"
              :fill="cursor === max ? 'none' : 'currentColor'"
            />
          </button>
          <button
            type="button"
            class="icon-btn"
            aria-label="下一条足迹"
            :disabled="cursor === max"
            @click="seek(cursor + 1)"
          >
            <SkipForward :size="19" />
          </button>
        </template>
        <RouterLink v-else class="btn" :to="{ path: '/record', query: { date } }"
          ><Plus :size="16" />再记一条</RouterLink
        >
      </footer>
    </template>
  </section>
</template>

<style scoped>
.day-replay {
  display: grid;
  height: calc(100dvh - env(safe-area-inset-top) - env(safe-area-inset-bottom));
  min-height: 420px;
  background: var(--surface);
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr) auto;
}
.day-replay.mapped {
  grid-template-rows: auto minmax(135px, 42%) minmax(0, 1fr) auto;
}
.diary-nav,
.title,
.diary-controls {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.diary-nav {
  border-bottom: 1px solid var(--line);
  padding: 6px 12px;
}
.title {
  gap: 12px;
}
.make-ticket,
.counter {
  min-height: 44px;
  display: flex;
  gap: 5px;
  align-items: center;
}
.make-ticket {
  font-size: 14px;
  font-weight: 700;
  color: var(--brand-strong);
  padding: 0 10px;
  border-radius: 22px;
  transition: background 0.28s;
  white-space: nowrap;
}
.make-ticket.complete,
.make-ticket:hover {
  background: var(--soft);
}
.make-ticket svg {
  transform: rotate(-15deg);
}
.nav-space {
  width: 44px;
}
h1 {
  font-size: 18px;
  font-weight: 850;
}
.replay-map {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  min-height: 0;
}
.replay-map > :first-child {
  height: 100%;
  width: 100%;
}
.diary-controls {
  border-top: 1px solid var(--line);
  gap: 4px;
  padding: 12px 14px 14px 18px;
  font-variant-numeric: tabular-nums;
  color: var(--brand-strong);
}
.counter {
  font-size: 14px;
  font-weight: 800;
  white-space: nowrap;
}
.play {
  width: 48px;
  height: 48px;
  color: white;
  background: var(--brand);
  border-radius: 50%;
  display: grid;
  place-items: center;
  transition: transform 160ms ease-out;
  box-shadow: 0 3px 12px #0d753328;
}
.play:active {
  transform: scale(0.91);
}
.diary-controls button {
  flex: none;
}
.diary-controls .icon-btn {
  background: none;
  border: 0;
}
.scrub {
  flex: 1;
  min-width: 0;
  height: 44px;
  display: flex;
  align-items: center;
  margin: 0 8px;
}
.scrub input {
  appearance: none;
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  touch-action: pan-y;
  cursor: pointer;
  border: none;
  background: linear-gradient(to right, var(--leaf) var(--played), var(--line) var(--played)) center/100% 5px
    no-repeat;
}
.scrub input::-webkit-slider-thumb {
  appearance: none;
  width: 16px;
  height: 16px;
  background: var(--brand);
  border: 2px solid white;
  border-radius: 50%;
  box-shadow: 0 1px 6px #12482b30;
}
.scrub input::-moz-range-thumb {
  background: var(--brand);
  border: 2px solid white;
  border-radius: 50%;
}
.day-replay:not(.mapped) {
  max-width: 850px;
  margin: auto;
}
@media (max-width: 355px), (max-height: 680px) {
  .make-ticket {
    padding-inline: 6px;
    gap: 3px;
  }
  .title {
    gap: 5px;
  }
  h1 {
    font-size: 16px;
    white-space: nowrap;
  }
  .diary-nav {
    padding: 2px 8px;
  }
  .diary-controls {
    padding: 6px 8px 8px 12px;
    gap: 0;
  }
  .play {
    height: 44px;
    width: 44px;
  }
}
@media (min-width: 900px), (min-width: 540px) and (max-height: 520px) {
  .day-replay.mapped {
    grid-template-columns: minmax(0, 1fr) clamp(360px, 38%, 560px);
    grid-template-rows: auto minmax(0, 1fr) auto;
  }
  .diary-nav {
    grid-column: 1/-1;
  }
  .replay-map {
    grid-row: 2/4;
  }
  .mapped .diary-controls {
    grid-column: 2;
  }
}
@media (min-width: 540px) and (max-height: 520px) {
  .day-replay {
    min-height: 320px;
  }
  .day-replay.mapped {
    grid-template-columns: minmax(0, 1fr) min(52%, 350px);
  }
}
</style>
