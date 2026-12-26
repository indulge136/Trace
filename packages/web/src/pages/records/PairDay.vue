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
  SkipBack,
  SkipForward,
  UsersRound,
} from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, post, ApiError } from '@/api/client'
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
const clock = computed(() => active.value?.occurred_at.slice(11, 16))
const max = computed(() => Math.max(0, (replay.value?.moments.length ?? 0) - 1))
const playing = ref(false)
const saving = ref(false)
const error = ref('')
const today = () => localInput(new Date(), me.timezone).slice(0, 10)
let playback = 0
let poll = 0
let request: AbortController | undefined

function pause() {
  clearInterval(playback)
  playing.value = false
}
function seek(index: number) {
  pause()
  if (index >= 0 && index <= max.value) cursor.value = index
}
function jump(id: string) {
  seek(replay.value?.moments.findIndex((item) => item.id === id) ?? -1)
}
function play() {
  if (playing.value) return pause()
  if (!max.value) return
  if (cursor.value === max.value) cursor.value = 0
  playing.value = true
  playback = window.setInterval(() => {
    if (cursor.value < max.value) cursor.value++
    if (cursor.value === max.value) pause()
  }, 2450)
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
    replay.value = data
    cursor.value = index < 0 ? max.value : index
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
  if (!day?.atlas_id || saving.value) return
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
watch(
  () => route.query.date,
  () => load(),
  { immediate: true },
)
onMounted(() => {
  poll = window.setInterval(refresh, 20000)
  window.addEventListener('focus', refresh)
  document.addEventListener('visibilitychange', refresh)
})
onBeforeUnmount(() => {
  pause()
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
      <h1>两个人的今天</h1>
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
              aria-label="上一个有分享的日期"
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
              aria-label="下一个有分享的日期"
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
        <div v-if="active" class="play-controls">
          <button class="play" :disabled="!max" :aria-label="playing ? '暂停回看' : '播放回看'" @click="play">
            <component :is="playing ? CirclePause : CirclePlay" :size="22" />
          </button>
          <time :datetime="active.occurred_at">{{ clock }}</time>
          <input
            v-if="max"
            type="range"
            aria-label="双人时间轴"
            :aria-valuetext="clock"
            min="0"
            :max="max"
            :value="cursor"
            @input="seek(($event.target as HTMLInputElement).valueAsNumber)"
          />
          <small v-else class="grow muted">1 条分享</small>
          <button aria-label="上一条分享" :disabled="!cursor" @click="seek(cursor - 1)">
            <SkipBack :size="18" />
          </button>
          <button aria-label="下一条分享" :disabled="cursor === max" @click="seek(cursor + 1)">
            <SkipForward :size="18" />
          </button>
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
        <h2>这天还没有彼此分享的足迹</h2>
        <button v-if="replay.previous" class="btn" @click="choose(replay.previous)">上一天的分享</button>
        <RouterLink class="btn primary" to="/record">记一条足迹</RouterLink>
      </div>
      <small class="policy">仅展示相互指定分享的内容 · {{ me.timezone }}</small>
    </template>
    <div v-else class="empty" role="status">正在读取双方的分享…</div>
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
}
.play-controls time {
  font-size: 18px;
  font-weight: 800;
  color: var(--brand-strong);
  font-variant-numeric: tabular-nums;
  min-width: 58px;
  text-align: center;
}
.play-controls input {
  accent-color: var(--brand);
  min-width: 0;
  flex: 1;
  min-height: 44px;
  cursor: pointer;
  margin: 0;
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
