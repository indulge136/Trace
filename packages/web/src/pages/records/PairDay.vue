<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  BookHeart,
  ChevronLeft,
  ChevronRight,
  CirclePause,
  CirclePlay,
  RotateCcw,
  SkipBack,
  SkipForward,
  UsersRound,
} from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, post, ApiError, serverNow } from '@/api/client'
import { useApp } from '@/store'
import { localInput } from '@/time'
import { reactions } from './shared'
import { useExpiry } from './expiry'
import PairLane from './PairLane.vue'

type PairDay = components['schemas']['PairDay']
type Moment = components['schemas']['SharedMoment']
const route = useRoute()
const router = useRouter()
const app = useApp()
const me = app.me!
const uid = String(route.params.id)
const replay = ref<PairDay>()
const cursor = ref(0)
const active = computed(() => replay.value?.moments[cursor.value])
const max = computed(() => Math.max(0, (replay.value?.moments.length ?? 0) - 1))
const playing = ref(false)
const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
const reduced = ref(motion.matches)
const saving = ref(false)
const error = ref('')
const today = () => localInput(new Date(serverNow()), me.timezone).slice(0, 10)
// Give every stop some reading time, even if two records have identical timestamps.
// One playhead drives the clock, range input, both routes and their little hikers.
const dwell = 760
const travel = 1540
const elapsed = ref(0)
const progress = computed(() => Math.max(0, (elapsed.value - dwell) / travel))
const playhead = computed(() => cursor.value + progress.value)
const instant = computed(() => {
  if (!active.value) return 0
  const from = Date.parse(active.value.occurred_at)
  const next = replay.value?.moments[cursor.value + 1]
  return next ? from + (Date.parse(next.occurred_at) - from) * progress.value : from
})
const formatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: me.timezone,
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})
const clock = computed(() => formatter.format(instant.value))
const bounds = computed(() => {
  const moments = replay.value?.moments
  if (!moments?.length) return
  return {
    first: formatter.format(Date.parse(moments[0].occurred_at)),
    last: formatter.format(Date.parse(moments[moments.length - 1].occurred_at)),
  }
})
const percent = computed(() => (max.value ? (playhead.value / max.value) * 100 + '%' : '0%'))
let singleStep = false
let playback = 0
let started = 0
let poll = 0
let request: AbortController | undefined

function pause() {
  cancelAnimationFrame(playback)
  playing.value = false
}
function seek(position: number) {
  pause()
  const value = Math.min(max.value, Math.max(0, position))
  cursor.value = Math.floor(value)
  const portion = value - cursor.value
  elapsed.value = portion ? dwell + portion * travel : 0
}
function jump(id: string) {
  seek(replay.value?.moments.findIndex((item) => item.id === id) ?? -1)
}
function tick(now: number) {
  if (!playing.value || document.hidden) return pause()
  const passed = Math.max(0, now - started)
  if (passed >= dwell + travel) {
    elapsed.value = 0
    cursor.value = Math.min(cursor.value + 1, max.value)
    if (singleStep || cursor.value === max.value) return pause()
    started = now
  } else elapsed.value = passed
  playback = requestAnimationFrame(tick)
}
function start(step = false) {
  pause()
  if (cursor.value === max.value) seek(0)
  singleStep = step
  if (step) elapsed.value = Math.max(dwell, elapsed.value)
  started = performance.now() - elapsed.value
  playing.value = true
  playback = requestAnimationFrame(tick)
}
function stepBack() {
  seek(progress.value ? cursor.value : cursor.value - 1)
}
function motionChanged() {
  reduced.value = motion.matches
}
function choose(date: string | null) {
  if (!date) return
  pause()
  router.replace({ query: { date } })
}
function back() {
  if (window.history.state?.back) router.back()
  else router.replace('/home/friends')
}
async function load(quiet = false) {
  request?.abort()
  const controller = new AbortController()
  request = controller
  const date = route.query.date
  const query = date ? '?day=' + encodeURIComponent(String(date)) : ''
  if (!quiet) {
    pause()
    replay.value = undefined
    error.value = ''
  }
  try {
    const data = await api<PairDay>('/pair-days/' + uid + query, {
      signal: controller.signal,
    })
    if (controller.signal.aborted) return
    if (quiet && JSON.stringify(data) === JSON.stringify(replay.value)) return
    const selected = quiet ? active.value?.id : route.query.moment
    const index = data.moments.findIndex((m) => m.id === selected)
    const nextId = replay.value?.moments[cursor.value + 1]?.id
    const keepPosition = quiet && index >= 0 && nextId === data.moments[index + 1]?.id
    replay.value = data
    if (keepPosition) cursor.value = index
    else seek(index < 0 ? 0 : index)
  } catch (e) {
    if (controller.signal.aborted) return
    pause()
    replay.value = undefined
    error.value = (e as Error).message
  } finally {
    if (request === controller) request = undefined
  }
}
async function save(item: Moment) {
  const day = replay.value
  if (!day?.atlas_id || !item.shared_in_pair || saving.value) return
  pause()
  saving.value = true
  try {
    const wanted = !item.saved
    await post('/atlases/' + day.atlas_id + '/moments/' + item.id, { wanted }, 'PUT')
    if (day !== replay.value) return
    item.saved = wanted
    app.toast(wanted ? '已加入共同地图册 · 随原分享一同到期或撤回' : '已从共同地图册移除')
  } catch (e) {
    app.toast((e as Error).message, 'error')
    if (e instanceof ApiError && e.status === 404) void load()
  } finally {
    saving.value = false
  }
}
function reacted(id: string, kind: string | null) {
  const item = replay.value?.moments.find((m) => m.id === id)
  if (!item) return
  item.reaction = kind
  app.toast(kind ? '已回应 · ' + reactions[kind] : '已收回回应')
}
function refresh() {
  if (document.hidden) return pause()
  if (!request && !saving.value && replay.value) void load(true)
}
useExpiry(
  () => replay.value?.moments ?? [],
  () => {
    void load()
  },
)
watch([() => route.query.date, () => route.query.moment], () => load(), { immediate: true })
onMounted(() => {
  motion.addEventListener('change', motionChanged)
  poll = window.setInterval(refresh, 20000)
  window.addEventListener('focus', refresh)
  document.addEventListener('visibilitychange', refresh)
})
onBeforeUnmount(() => {
  pause()
  motion.removeEventListener('change', motionChanged)
  request?.abort()
  clearInterval(poll)
  window.removeEventListener('focus', refresh)
  document.removeEventListener('visibilitychange', refresh)
})
</script>

<template>
  <section class="page paired">
    <header class="page-title">
      <button type="button" class="icon-btn" aria-label="返回" @click="back">
        <ArrowLeft />
      </button>
      <h1>两人回看</h1>
    </header>
    <div class="card empty" v-if="error" role="alert">
      {{ error }}
      <button class="btn" @click="load()">重试</button>
      <button class="btn" @click="choose(today())">查看今天</button>
    </div>
    <template v-else-if="replay">
      <section class="player card">
        <div class="bar">
          <div class="date">
            <button
              :disabled="!replay.previous"
              aria-label="上一个有足迹的日期"
              @click="choose(replay.previous)"
            >
              <ChevronLeft :size="18" />
            </button>
            <input
              type="date"
              :value="replay.day"
              :max="today()"
              aria-label="选择回看日期"
              @change="choose(($event.target as HTMLInputElement).value)"
            />
            <button
              :disabled="!replay.following"
              aria-label="下一个有足迹的日期"
              @click="choose(replay.following)"
            >
              <ChevronRight :size="18" />
            </button>
          </div>
          <RouterLink
            v-if="replay.atlas_id"
            class="album"
            :to="{ path: '/me/atlas', query: { space: replay.atlas_id } }"
            ><BookHeart :size="18" />共同地图册</RouterLink
          >
          <RouterLink
            v-else-if="!app.config.demo_enabled || me.handle !== 'trace_demo'"
            class="album"
            :to="{ path: '/me/atlas', query: { invite: uid } }"
            ><BookHeart :size="18" />共建地图册</RouterLink
          >
        </div>
        <div v-if="active" class="play-controls" :class="{ running: playing }">
          <button
            v-if="max"
            type="button"
            class="play"
            :aria-label="playing ? '暂停回看' : '播放回看'"
            :title="playing ? '暂停回看' : cursor === max ? '从头回看' : '播放回看'"
            @click="playing ? pause() : start()"
          >
            <component :is="playing ? CirclePause : cursor === max ? RotateCcw : CirclePlay" :size="24" />
          </button>
          <time :datetime="new Date(instant).toISOString()">{{ clock }}</time>
          <template v-if="max">
            <div class="timeline" :style="{ '--played': percent }">
              <input
                type="range"
                aria-label="双人时间轴"
                :aria-valuetext="clock + '，第 ' + (cursor + 1) + ' 条，共 ' + (max + 1) + ' 条'"
                min="0"
                :max="max"
                step="any"
                :value="playhead"
                @pointerdown="pause"
                @input="seek(($event.target as HTMLInputElement).valueAsNumber)"
                @change="seek(Math.round(($event.target as HTMLInputElement).valueAsNumber))"
                @keydown.left.prevent="stepBack"
                @keydown.right.prevent="seek(cursor + 1)"
              />
              <div class="ticks" aria-hidden="true" v-if="max <= 16">
                <i v-for="n in max + 1" :key="n" :class="{ reached: n <= cursor + 1 }" />
              </div>
              <div class="bounds" v-if="bounds">
                <span>{{ bounds.first }}</span
                ><span>{{ bounds.last }}</span>
              </div>
            </div>
            <button aria-label="上一条足迹" :disabled="!playhead" @click="stepBack">
              <SkipBack :size="18" />
            </button>
            <button aria-label="下一条足迹" :disabled="cursor === max" @click="start(true)">
              <SkipForward :size="18" />
            </button>
          </template>
          <small v-else class="grow muted">这一天有 1 条足迹</small>
        </div>
      </section>
      <div v-if="active" class="split" :key="replay.day">
        <PairLane
          v-for="user in [me, replay.partner]"
          :key="user.id"
          :user="user"
          :own="user.id === me.id"
          :day="replay"
          :index="cursor"
          :instant="instant"
          :progress="progress"
          :playing="playing"
          :paused="!playing && elapsed > 0"
          :reduced="reduced"
          :saving="saving"
          @select="jump"
          @pause="pause"
          @save="save"
          @reacted="reacted"
          @unavailable="load()"
        />
      </div>
      <div v-else class="card empty">
        <UsersRound :size="34" />
        <h2>这天没有可回看的足迹</h2>
        <button v-if="replay.previous" class="btn" @click="choose(replay.previous)">上一次足迹</button>
        <RouterLink class="btn primary" to="/record">记一条足迹</RouterLink>
      </div>
      <small class="policy">我的全部足迹和好友分享给我的足迹 · {{ me.timezone }}</small>
    </template>
    <div v-else class="empty" role="status">正在读取足迹…</div>
  </section>
</template>

<style scoped>
.paired {
  max-width: 1140px;
  --pair-gap: 16px;
}
.page-title {
  justify-content: flex-start;
}
.player {
  padding: 10px 16px;
  margin-bottom: var(--pair-gap);
}
.bar,
.date,
.album,
.play-controls,
.player button {
  display: flex;
  align-items: center;
  min-width: 0;
}
.bar {
  justify-content: space-between;
  gap: 4px;
  flex-wrap: wrap;
}
.album,
.player button {
  min-height: 44px;
  justify-content: center;
  color: var(--brand-strong);
  border-radius: 17px;
}
.album {
  gap: 6px;
  font-size: 14px;
  font-weight: 650;
  padding: 0 12px;
  background: var(--soft);
}
.player button {
  width: 44px;
  flex: none;
}
.player button:enabled:hover,
.album:hover {
  background: var(--soft);
  color: var(--brand);
}
.date {
  gap: 3px;
}
.date input {
  border: none;
  background: var(--bg);
  border-radius: 14px;
  line-height: 1.3;
  font-size: 16px;
  font-weight: 750;
  width: 152px;
  padding: 5px 9px;
  text-align: center;
}
.play-controls {
  margin-top: 6px;
  gap: 4px;
}
.play-controls .play {
  background: var(--brand);
  color: var(--surface);
  border-radius: 50%;
  box-shadow: 0 3px 10px #11834c24;
  transition:
    transform 0.16s,
    box-shadow 0.18s;
}
.play-controls.running .play {
  background: var(--brand-strong);
  box-shadow: 0 0 0 4px var(--soft);
}
.play-controls .play:active {
  transform: scale(0.94);
}
.play-controls time {
  font-size: 18px;
  font-weight: 800;
  color: var(--brand-strong);
  font-variant-numeric: tabular-nums;
  min-width: 58px;
  text-align: center;
}
.timeline {
  position: relative;
  min-width: 0;
  height: 44px;
  flex: 1;
  margin-inline: 6px;
}
.timeline::before,
.ticks {
  position: absolute;
  inset: 14px 8px 24px;
  pointer-events: none;
}
.bounds {
  position: absolute;
  inset: auto 0 0;
  display: flex;
  justify-content: space-between;
  color: var(--muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  line-height: 15px;
  pointer-events: none;
}
.timeline::before {
  content: '';
  border-radius: 5px;
  background: linear-gradient(90deg, var(--leaf) var(--played), var(--line) var(--played));
}
.ticks {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.ticks i {
  width: 4px;
  height: 4px;
  margin-inline: -2px;
  border-radius: 100%;
  background: #94afa1;
}
.ticks .reached {
  background: var(--surface);
}
.play-controls input {
  position: relative;
  top: -5px;
  display: block;
  z-index: 1;
  appearance: none;
  background: transparent;
  width: 100%;
  height: 44px;
  cursor: pointer;
  margin: 0;
  padding: 0;
  touch-action: pan-y;
}
.play-controls input::-webkit-slider-thumb {
  appearance: none;
  width: 17px;
  height: 17px;
  background: var(--brand);
  border: 2px solid white;
  border-radius: 50%;
  box-shadow: 0 1px 5px #142e2342;
}
.play-controls input::-moz-range-thumb {
  width: 13px;
  height: 13px;
  border: 2px solid white;
  background: var(--brand);
  box-shadow: 0 1px 5px #142e2342;
}
.play-controls input:focus:not(:focus-visible) {
  box-shadow: none;
  outline: 0;
}
.split {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--pair-gap);
  align-items: start;
  animation: paired-in 0.24s ease-out;
}
.policy {
  display: block;
  color: var(--muted);
  margin-block: 12px;
  text-align: center;
  font-size: 12px;
}
@keyframes paired-in {
  from {
    opacity: 0.55;
    transform: translateY(4px);
  }
}
@media (max-width: 899px) {
  .paired {
    --pair-gap: 10px;
    padding: 12px 10px 22px;
  }
  .page-title {
    display: none;
  }
  .player {
    padding: 6px 10px;
  }
  .play-controls {
    gap: 0;
    margin-top: 3px;
  }
  .album {
    font-size: 13px;
    padding-inline: 7px;
  }
}
@media (max-width: 760px) {
  .split {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 399px) {
  .player {
    padding-inline: 5px;
  }
  .date {
    gap: 0;
  }
  .date input {
    width: 134px;
    padding-inline: 4px;
  }
  .album {
    font-size: 12px;
    padding-inline: 6px;
  }
  .album svg {
    display: none;
  }
}
@media (max-width: 339px) {
  .date input {
    width: 127px;
  }
  .album {
    font-size: 12px;
    padding-inline: 3px;
  }
}
</style>
