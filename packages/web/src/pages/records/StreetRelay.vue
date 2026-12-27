<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowUpRight,
  Camera,
  ChevronLeft,
  ChevronRight,
  Ellipsis,
  Film,
  MapPin,
  Maximize2,
  Pause,
  Play,
  RotateCw,
} from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, ApiError, mediaUrl } from '@/api/client'
import Avatar from '@/components/Avatar.vue'
import Modal from '@/components/Modal.vue'
import PhotoViewer from '@/components/PhotoViewer.vue'
import { useApp } from '@/store'
import { localInput } from '@/time'
import { hasExpired, useExpiry } from './expiry'
import RelayJoin from './RelayJoin.vue'
import { usePlayback } from './usePlayback'

type Album = components['schemas']['RelayAlbum']
type Frame = components['schemas']['RelayPicture']
const app = useApp()
const route = useRoute()
const router = useRouter()
const path = '/relays/' + encodeURIComponent(String(route.params.id))
const relay = ref<Album>()
const frames = computed(() => relay.value?.items ?? [])
const { cursor, playing, reduced, max, pause, seek, start } = usePlayback(() => frames.value.length, 1350)
const active = computed(() => frames.value[cursor.value])
const owner = computed(() => !!app.me && frames.value[0]?.author.id === app.me.id)
const manage = computed(() => owner.value || (!!app.me && active.value?.author.id === app.me.id))
const strip = ref<HTMLElement>()
const viewer = ref('')
const joining = ref<Frame>()
const menu = ref(false)
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const failed = ref(false)
const retry = ref(0)
const date = (s: string) => localInput(s).replace('T', ' ')
let generation = 0
let timer = 0
let stopped = false
function back() {
  if (history.state?.back) router.back()
  else router.replace('/home/discover')
}
function clear() {
  pause()
  viewer.value = ''
  joining.value = undefined
  menu.value = false
  relay.value = undefined
}
function focus(id?: string) {
  const index = frames.value.findIndex((c) => c.id === id)
  const next = index === -1 ? 0 : index
  if (cursor.value !== next) seek(next)
  if (viewer.value && !frames.value.some((c) => c.image_id === viewer.value)) viewer.value = ''
  if (joining.value && !frames.value.some((c) => c.image_id === joining.value?.image_id))
    joining.value = undefined
  if (!manage.value) menu.value = false
}
async function load(target?: string, more = false) {
  if (stopped) return
  const revision = ++generation
  loading.value = true
  const wanted = frames.value.length + (more ? 40 : 0)
  try {
    // Rebuild the visible window so withdrawn photos disappear across page boundaries.
    const result = await api<Album>(path + '?limit=40')
    const seen = new Set(result.items.map((c) => c.id))
    while (result.next_cursor && (result.items.length < wanted || (target && !seen.has(target)))) {
      if (revision !== generation) return
      const next = await api<Album>(path + '?limit=40&cursor=' + encodeURIComponent(result.next_cursor))
      const fresh = next.items.filter((c) => !seen.has(c.id))
      if (!fresh.length) break
      for (const frame of fresh) seen.add(frame.id)
      result.items.push(...fresh)
      result.next_cursor = next.next_cursor
    }
    if (revision !== generation) return
    const keep = target || active.value?.id
    relay.value = result
    focus(keep)
    error.value = ''
    if (target && !seen.has(target)) app.toast('这张接拍已不可用，已回到第一张')
  } catch (e) {
    if (revision !== generation) return
    if (e instanceof ApiError && [401, 403, 404].includes(e.status)) clear()
    error.value = (e as Error).message
  } finally {
    if (revision === generation) loading.value = false
  }
}
function refresh() {
  if (!document.hidden && !loading.value && !busy.value && relay.value) load()
}
useExpiry(
  () => frames.value,
  () => {
    const current = relay.value
    if (!current) return
    const keep = active.value?.id
    if (hasExpired(current)) clear()
    else {
      current.items = current.items.filter((c) => !hasExpired(c))
      current.photos = current.items.length
      current.contributors = new Set(current.items.map((c) => c.author.id)).size
      focus(keep)
    }
    load()
  },
)
watch(
  () => route.query.photo,
  (id) => load(typeof id === 'string' ? id : undefined),
  { immediate: true },
)
watch(viewer, (id) => {
  if (!id) return
  pause()
  const index = frames.value.findIndex((c) => c.image_id === id)
  if (index >= 0) seek(index)
})
watch(
  () => active.value?.id,
  async () => {
    failed.value = false
    await nextTick()
    const row = strip.value
    const item = row?.querySelector<HTMLElement>('[aria-current="true"]')
    if (!item || !row) return
    row.scrollTo({
      left: item.offsetLeft - (row.clientWidth - item.offsetWidth) / 2,
      behavior: reduced.value ? 'instant' : 'smooth',
    })
  },
)
onMounted(() => {
  document.addEventListener('visibilitychange', refresh)
  window.addEventListener('focus', refresh)
  timer = window.setInterval(refresh, 20000)
})
onBeforeUnmount(() => {
  generation++
  stopped = true
  window.clearInterval(timer)
  document.removeEventListener('visibilitychange', refresh)
  window.removeEventListener('focus', refresh)
})
function openMenu() {
  pause()
  menu.value = true
}
function retryPhoto() {
  failed.value = false
  retry.value++
}
function failedPhoto() {
  failed.value = true
  pause()
}
function morePhotos() {
  pause()
  load(undefined, true)
}
function toggle() {
  if (playing.value) pause()
  else start()
}
let press: { x: number; y: number } | undefined
let swiped = false
function begin(event: PointerEvent) {
  if (!event.isPrimary || event.button !== 0) return
  press = { x: event.clientX, y: event.clientY }
  swiped = false
  const button = event.currentTarget as HTMLElement
  button.setPointerCapture(event.pointerId)
}
function end(event: PointerEvent) {
  if (!press || !event.isPrimary) return
  const dx = event.clientX - press.x
  const dy = event.clientY - press.y
  press = undefined
  swiped = Math.abs(dx) > 34 && Math.abs(dx) > Math.abs(dy) * 1.25
  if (swiped) seek(cursor.value + (dx < 0 ? 1 : -1))
}
function inspect(event: MouseEvent) {
  if (swiped && event.detail) return
  pause()
  viewer.value = active.value.image_id
}
function join() {
  pause()
  if (app.requireLogin()) joining.value = active.value
}
function published(id: string) {
  joining.value = undefined
  app.toast('接力成功，已记到我的足迹')
  load(id)
}
async function remove(id: string) {
  const group = relay.value
  if (!group || busy.value) return
  menu.value = false
  const ending = id === group.source_id
  const question = ending
    ? '结束这场接力？参与者各自发布的足迹仍然保留。'
    : '把这张照片移出接力？原足迹仍会公开展示。'
  if (!(await app.confirm(question)) || stopped) return
  busy.value = true
  try {
    await api(path + '/frames/' + encodeURIComponent(id), { method: 'DELETE' })
    app.toast(ending ? '接力已结束' : '已移出接力')
    if (ending) {
      clear()
      await router.replace('/records/' + id)
    } else {
      await load()
    }
  } catch (e) {
    app.toast((e as Error).message, 'error')
    await load()
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="page stack relay-page">
    <header class="mobile-toolbar between">
      <button class="btn sm only-desktop" @click="back"><ChevronLeft :size="16" />返回</button>
      <h1>街角接力</h1>
      <button v-if="manage" class="icon-btn" aria-label="管理接力" :disabled="busy" @click="openMenu">
        <Ellipsis :size="22" />
      </button>
      <button v-else class="icon-btn" aria-label="刷新接力" :disabled="loading" @click="load()">
        <RotateCw :size="17" />
      </button>
    </header>
    <div v-if="error" class="row wrap status" role="alert">
      {{ error }} <button class="btn sm" @click="load()">重试</button
      ><RouterLink v-if="!relay" class="btn sm" to="/home/discover">回到发现</RouterLink>
    </div>
    <p v-else-if="loading && !relay" role="status" class="empty">正在展开接力照片…</p>
    <template v-if="relay && active">
      <div class="title">
        <h2>{{ relay.prompt }}</h2>
        <div class="between">
          <RouterLink :to="'/places/' + relay.place_id"
            ><MapPin :size="15" /><span>{{ relay.place_name }}</span
            ><ChevronRight :size="14"
          /></RouterLink>
          <small>{{ relay.contributors }} 人 · {{ relay.photos }} 张</small>
        </div>
      </div>
      <div class="album">
        <section
          class="gallery"
          role="region"
          aria-label="接力照片"
          @keydown.left.prevent="seek(cursor - 1)"
          @keydown.right.prevent="seek(cursor + 1)"
        >
          <div class="stage">
            <button v-if="failed" class="retry" @click="retryPhoto">
              <RotateCw :size="18" />照片加载失败，点此重试
            </button>
            <button
              v-else
              class="photo"
              aria-label="查看接力原图"
              @pointerdown="begin"
              @pointerup="end"
              @pointercancel="press = undefined"
              @click="inspect"
            >
              <img
                :key="active.id + ':' + retry"
                class="foreground"
                :src="mediaUrl(active.image_id)"
                :alt="active.author.display_name + '的接拍'"
                draggable="false"
                @error="failedPhoto"
              />
              <Maximize2 :size="17" />
            </button>
            <span class="counter"><Film :size="14" />{{ cursor + 1 }} / {{ relay.photos }}</span>
            <button v-if="cursor" class="step previous" aria-label="上一张接拍" @click="seek(cursor - 1)">
              <ChevronLeft :size="20" />
            </button>
            <button v-if="cursor < max" class="step next" aria-label="下一张接拍" @click="seek(cursor + 1)">
              <ChevronRight :size="20" />
            </button>
          </div>
          <div v-if="frames.length > 1" class="film">
            <button class="play" :aria-label="playing ? '暂停接力' : '播放接力'" @click="toggle">
              <component :is="playing ? Pause : Play" fill="currentColor" :size="17" />
            </button>
            <div class="strip" ref="strip" role="group" aria-label="按发布顺序选择照片">
              <button
                v-for="(item, index) in frames"
                :key="item.id"
                :aria-label="'第 ' + (index + 1) + ' 张，' + item.author.display_name"
                :aria-current="cursor === index"
                @click="seek(index)"
              >
                <img :src="mediaUrl(item.image_id, true)" loading="lazy" alt="" />
              </button>
              <button v-if="relay.next_cursor" class="more" :disabled="loading" @click="morePhotos">
                更多
              </button>
            </div>
          </div>
        </section>
        <section class="details">
          <div class="row credit">
            <RouterLink class="row grow" :to="'/users/' + active.author.id">
              <Avatar :user="active.author" :size="38" />
              <div class="grow">
                <b>{{ active.author.display_name }}</b>
                <small
                  >{{ date(active.published_at) }}
                  {{ active.id === relay.source_id ? '发起' : '接拍' }}</small
                >
              </div>
            </RouterLink>
            <RouterLink class="original" :to="'/records/' + active.id"
              >看足迹<ArrowUpRight :size="15"
            /></RouterLink>
          </div>
          <RouterLink v-if="active.body" :key="active.id" class="words" :to="'/records/' + active.id">{{
            active.body
          }}</RouterLink>
          <p v-if="active.expires_at" class="small muted">
            {{ date(active.expires_at) }} 后{{
              active.id === relay.source_id ? '接力结束' : '这张照片不再展示'
            }}
          </p>
          <div class="join-bar">
            <button class="btn primary" :disabled="busy" @click="join">
              <Camera :size="19" />我也拍一张
            </button>
          </div>
        </section>
      </div>
      <RelayJoin
        v-if="joining"
        :relay="relay"
        :frame="joining"
        @published="published"
        @close="joining = undefined"
        @refresh="refresh"
      />
      <PhotoViewer
        v-if="viewer"
        v-model="viewer"
        :title="relay.place_name"
        :ids="frames.map((item) => item.image_id)"
        alt="接力原图"
      >
        <p class="photo-caption">
          {{ active.author.display_name }} · {{ active.body || date(active.published_at) }}
        </p>
      </PhotoViewer>
      <Modal v-model="menu" title="管理接力">
        <div class="stack">
          <button v-if="active.id !== relay.source_id && manage" class="btn" @click="remove(active.id)">
            将这张照片移出接力
          </button>
          <button v-if="owner" class="btn danger" @click="remove(relay.source_id)">结束这场接力</button>
          <p class="muted small">这些操作只影响接力相册。要收回或删除自己发布的内容，请打开原足迹。</p>
        </div>
      </Modal>
    </template>
  </section>
</template>

<style scoped>
.relay-page {
  max-width: 680px;
  gap: 17px;
}
.status {
  color: var(--danger);
}
.title h2 {
  font-size: clamp(21px, 5.8vw, 28px);
  line-height: 1.36;
  font-weight: 850;
  text-wrap: balance;
  margin-bottom: 6px;
}
.title a,
.original {
  display: inline-flex;
  align-items: center;
  color: var(--brand);
  font-size: 14px;
  gap: 3px;
  font-weight: 700;
  min-width: 0;
}
.title a span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.title a svg,
.original,
.title small {
  flex: none;
}
.title small,
.credit small {
  font-size: 13px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.album,
.details {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
  min-width: 0;
}
.gallery {
  padding: 7px;
  color: white;
  background: #172f25;
  border-radius: 25px;
  box-shadow: 0 8px 22px #143a2515;
  overflow: hidden;
}
.stage {
  position: relative;
  height: clamp(218px, min(43dvh, 91vw), 490px);
  background: #10221b;
  border-radius: 19px;
  overflow: hidden;
  isolation: isolate;
}
.photo,
.retry {
  width: 100%;
  height: 100%;
  display: grid;
  place-items: center;
  color: white;
}
.photo {
  touch-action: pan-y pinch-zoom;
  user-select: none;
  cursor: zoom-in;
  position: absolute;
  inset: 0;
}
.foreground {
  position: absolute;
  width: 100%;
  height: 100%;
  object-fit: contain;
  pointer-events: none;
  animation: frame-enter 0.32s ease-out;
}
.photo svg,
.counter,
.step {
  position: absolute;
  color: white;
  background: #12201a99;
  backdrop-filter: blur(8px);
}
.photo svg {
  width: 32px;
  height: 32px;
  padding: 8px;
  right: 12px;
  top: 12px;
  border-radius: 10px;
}
.counter {
  top: 12px;
  left: 12px;
  font-weight: 700;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 11px;
  border-radius: 18px;
  pointer-events: none;
}
.counter svg {
  color: var(--sun);
}
.step {
  top: calc(50% - 20px);
  border-radius: 22px;
  width: 36px;
  height: 40px;
  display: grid;
  place-items: center;
  transition:
    transform 0.18s,
    background 0.18s;
}
.step:active {
  transform: scale(0.92);
}
.previous {
  left: 9px;
}
.next {
  right: 9px;
}
.retry {
  display: flex;
  justify-content: center;
  gap: 6px;
  align-items: center;
}
.film,
.strip {
  display: flex;
  gap: 8px;
  align-items: center;
  min-width: 0;
}
.film {
  padding: 11px 4px 3px;
  margin-top: 4px;
  background: repeating-linear-gradient(to right, #537161 0 6px, transparent 6px 13px) 3px 2px /
    calc(100% - 6px) 3px no-repeat;
}
.play {
  width: 42px;
  height: 42px;
  background: white;
  color: var(--brand-strong);
  border-radius: 24px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.strip {
  position: relative;
  overflow-x: auto;
  scrollbar-width: thin;
  scrollbar-color: #84a38a #172f25;
  padding: 2px;
}
.strip button {
  width: 50px;
  height: 50px;
  flex-shrink: 0;
  padding: 2px;
  border: 2px solid transparent;
  border-radius: 13px;
  opacity: 0.75;
  transition:
    border-color 0.15s,
    opacity 0.15s;
}
.strip button:hover,
.strip button[aria-current='true'] {
  opacity: 1;
}
.strip button[aria-current='true'] {
  border-color: var(--sun);
}
.strip img {
  width: 100%;
  height: 100%;
  border-radius: 9px;
  display: block;
  object-fit: cover;
}
.more {
  color: white;
  font-size: 13px;
}
.details {
  align-content: start;
  gap: 11px;
  padding: 2px 4px 0;
}
.credit b {
  font-size: 15px;
}
.credit small {
  display: block;
  font-size: 12px;
}
.original {
  font-size: 13px;
  min-height: 40px;
}
.words,
.photo-caption {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
  line-height: 1.65;
  font-size: 16px;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.words {
  animation: words-in 0.3s ease;
}
.photo-caption {
  font-size: 14px;
  -webkit-line-clamp: 2;
}
.join-bar {
  padding: 6px 0 env(safe-area-inset-bottom);
}
.join-bar button {
  width: 100%;
  min-height: 48px;
  font-size: 16px;
}
@keyframes frame-enter {
  from {
    opacity: 0.35;
    transform: scale(1.035);
  }
}
@keyframes words-in {
  from {
    opacity: 0.5;
    transform: translateY(4px);
  }
}
@media (min-width: 1020px), (min-width: 640px) and (max-height: 560px) {
  .relay-page {
    max-width: 1080px;
  }
  .album {
    grid-template-columns: minmax(0, 1.36fr) minmax(250px, 1fr);
    align-items: start;
    gap: 24px;
  }
  .stage {
    height: auto;
    aspect-ratio: 1.1;
  }
  .details {
    padding: 26px 20px;
    gap: 18px;
    border: 1px solid var(--line);
    background: white;
    border-radius: var(--radius);
  }
  .words {
    -webkit-line-clamp: 9;
  }
}
@media (max-width: 899px) {
  .relay-page {
    padding-top: 16px;
    gap: 13px;
  }
  .album {
    gap: 13px;
  }
}
@media (max-width: 359px), (max-height: 740px) {
  .title h2 {
    font-size: 19px;
  }
  .stage {
    height: clamp(196px, 38dvh, 320px);
  }
  .relay-page,
  .album,
  .details {
    gap: 10px;
  }
  .film,
  .strip {
    gap: 5px;
  }
  .strip button {
    width: 44px;
    height: 44px;
  }
  .words {
    font-size: 15px;
  }
}
</style>
