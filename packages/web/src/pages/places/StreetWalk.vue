<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  MapPin,
  Pause,
  Play,
  Shuffle,
  AudioLines,
} from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import Avatar from '@/components/Avatar.vue'
import PostKind from '@/components/PostKind.vue'
import RecordActions from '@/components/RecordActions.vue'
import type { Engagement } from '@/types'
import { recordTime } from '../records/shared'
import { postDistance } from './shared'
import type { WalkStop } from './stroll'

const props = defineProps<{ stops: WalkStop[]; current: WalkStop }>()
const emit = defineEmits<{
  visit: [id: string]
  shuffle: []
  change: [id: string, state: Omit<Engagement, 'comment_count'>]
}>()
const index = computed(() => props.stops.indexOf(props.current))
const last = computed(() => index.value === props.stops.length - 1)
const playing = defineModel<boolean>('playing', { required: true })
const backwards = ref(false)
const missing = ref(false)
const photo = computed(() => props.current.media_ids[0])
const target = computed(() => '/records/' + props.current.id)
const distance = computed(() => postDistance(props.current.distance_m))
const duration = 6500
let touch: Touch | null = null

function move(step: number) {
  playing.value = false
  backwards.value = step < 0
  const next = props.stops[index.value + step]
  if (next) emit('visit', next.id)
  else if (step > 0) emit('shuffle')
}
function play() {
  if (props.stops.length < 2) return
  if (!playing.value && last.value) emit('visit', props.stops[0].id)
  playing.value = !playing.value
  backwards.value = false
}
function swipe(e: TouchEvent) {
  if (!touch || e.touches.length) return
  const end = e.changedTouches[0]
  const delta = end.clientX - touch.clientX
  const down = end.clientY - touch.clientY
  touch = null
  if (Math.abs(delta) > Math.max(48, Math.abs(down) * 1.5)) {
    if (e.cancelable) e.preventDefault()
    move(delta > 0 ? -1 : 1)
  }
}
function pause() {
  playing.value = false
}
function keys(e: KeyboardEvent) {
  if (e.defaultPrevented || e.altKey || e.metaKey || e.ctrlKey || document.querySelector('dialog[open]'))
    return
  if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
    e.preventDefault()
    move(e.key === 'ArrowLeft' ? -1 : 1)
  }
}
watch(photo, () => {
  missing.value = false
})
watch(
  () => props.stops.length,
  (count) => {
    if (count < 2) pause()
  },
)
watch([playing, () => props.current.id], ([running], _, cleanup) => {
  if (!running) return
  const handle = window.setTimeout(() => {
    const next = props.stops[index.value + 1]
    if (!next || document.hidden) pause()
    else emit('visit', next.id)
  }, duration)
  cleanup(() => clearTimeout(handle))
})
onMounted(() => {
  document.addEventListener('visibilitychange', pause)
  window.addEventListener('keydown', keys)
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', pause)
  window.removeEventListener('keydown', keys)
})
</script>

<template>
  <section class="walk" aria-label="街角漫游卡片" :style="{ '--duration': duration + 'ms' }">
    <article
      :class="{ backwards }"
      @touchstart.passive="touch = $event.touches.length === 1 ? $event.touches[0] : null"
      @touchend="swipe"
      @touchcancel="touch = null"
      @click.capture="pause"
    >
      <div :key="current.id" class="cover" :class="{ paper: !photo || missing }">
        <RouterLink
          class="illustration"
          :to="target"
          :aria-label="'查看' + current.author.display_name + '的帖子'"
        >
          <img v-if="photo && !missing" :src="mediaUrl(photo)" alt="" @error="missing = true" />
          <span v-else-if="current.body" class="quote">{{ current.body }}</span>
          <span v-else class="quote"
            ><AudioLines v-if="current.voice_ms" />{{
              current.voice_ms ? '听听这里的声音' : current.place.name
            }}</span
          >
        </RouterLink>
        <RouterLink class="place" :to="'/places/' + current.place.id">
          <MapPin :size="17" /><strong>{{ current.place.name }}</strong>
          <small v-if="distance">{{ distance }}</small
          ><ArrowUpRight :size="16" />
        </RouterLink>
        <div class="stamp"><PostKind :kind="current.kind" /></div>
      </div>
      <div class="caption">
        <div class="meta">
          <RouterLink class="byline" :to="'/users/' + current.author.id">
            <Avatar :user="current.author" :size="30" /><b>{{ current.author.display_name }}</b>
          </RouterLink>
          <time>{{ recordTime(current).slice(5, 16) }}</time>
          <RecordActions :record="current" @change="(state, id) => emit('change', id, state)" />
        </div>
        <RouterLink :key="current.id" :to="target" class="copy">
          <span v-if="photo && !missing && current.body">{{ current.body }}</span>
          <span v-else-if="current.voice_ms"
            ><AudioLines :size="16" /> 听语音 · {{ Math.ceil(current.voice_ms / 1000) }} 秒</span
          >
          <span v-else-if="current.topics.length" class="topics">{{
            current.topics
              .slice(0, 3)
              .map((topic) => '#' + topic.name)
              .join('  ')
          }}</span>
          <span v-else>{{
            current.comment_count
              ? '查看 ' + current.comment_count + ' 条评论'
              : '查看完整' + (current.kind === 'note' ? '足迹' : '探店')
          }}</span>
          <ChevronRight :size="18" />
        </RouterLink>
      </div>
    </article>
    <div class="track" :key="current.id" :class="{ playing }" aria-hidden="true">
      <i v-for="(item, i) in stops" :key="item.id" :class="{ done: i < index, current: i === index }"></i>
    </div>
    <footer>
      <button type="button" :disabled="index === 0" @click="move(-1)">
        <ChevronLeft :size="18" />上一站
      </button>
      <button
        class="play"
        type="button"
        :aria-label="playing ? '暂停漫游' : '自动漫游'"
        :disabled="stops.length < 2"
        :aria-pressed="playing"
        @click="play"
      >
        <component :is="playing ? Pause : Play" :size="16" fill="currentColor" />
        <span aria-live="polite">第 {{ index + 1 }} / {{ stops.length }} 站</span>
      </button>
      <button type="button" @click="move(1)">
        {{ last ? '再逛一组' : '下一站' }}<component :is="last ? Shuffle : ChevronRight" :size="18" />
      </button>
    </footer>
  </section>
</template>

<style scoped>
.walk {
  display: grid;
  grid-template-rows: minmax(0, 1fr) auto auto;
  gap: 7px;
  padding: 12px 14px 6px;
  height: 100%;
  min-height: 302px;
  background: var(--surface);
  overflow: hidden;
}
article {
  display: grid;
  min-width: 0;
  grid-template-rows: minmax(86px, 1fr) auto;
  gap: 9px;
  touch-action: pan-y pinch-zoom;
  --slide: 15px;
}
.cover,
.copy {
  animation: flip 0.27s cubic-bezier(0.2, 0.75, 0.2, 1);
}
article.backwards {
  --slide: -15px;
}
@keyframes flip {
  from {
    opacity: 0;
    transform: translateX(var(--slide)) rotate(0.6deg);
  }
}
.cover,
.illustration {
  position: relative;
  overflow: hidden;
  border-radius: 19px;
}
.cover {
  background: linear-gradient(145deg, #ccebd5, #fff1bc);
  isolation: isolate;
  container-type: size;
}
.illustration {
  display: grid;
  height: 100%;
  place-items: center;
}
.illustration img {
  position: absolute;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.illustration::after {
  content: '';
  position: absolute;
  inset: 40% 0 0;
  background: linear-gradient(transparent, #081711be);
}
.paper .illustration {
  background: radial-gradient(#47835c29 0.8px, transparent 0.9px) 0 0 / 12px 12px;
}
.paper .illustration::after {
  display: none;
}
.quote {
  margin: 32px 24px 40px;
  color: #123e2c;
  font-size: clamp(17px, 2.5vh, 24px);
  font-weight: 750;
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  overflow-wrap: anywhere;
}
.place {
  display: flex;
  align-items: center;
  gap: 5px;
  position: absolute;
  left: 5px;
  bottom: 4px;
  padding: 0 9px;
  min-height: 44px;
  max-width: 95%;
  color: white;
  font-size: 16px;
}
.paper .place {
  color: #123e2c;
}
.place small,
.place svg {
  flex: none;
  white-space: nowrap;
}
.copy .topics {
  color: var(--brand);
  white-space: pre-wrap;
}
.place strong,
.byline b {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.stamp {
  position: absolute;
  top: 12px;
  left: 12px;
  pointer-events: none;
}
.caption {
  min-width: 0;
}
.meta,
.byline,
.copy,
footer,
footer button {
  display: flex;
  align-items: center;
}
.meta {
  gap: 8px;
}
.meta time {
  font-size: 12px;
  color: var(--muted);
  margin-right: auto;
  white-space: nowrap;
}
.byline {
  gap: 7px;
  min-width: 0;
  min-height: 44px;
  font-size: 14px;
}
.copy {
  line-height: 1.55;
  gap: 8px;
  min-height: 45px;
  justify-content: space-between;
}
.copy span {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  overflow-wrap: anywhere;
}
.copy > svg {
  flex-shrink: 0;
  color: var(--muted);
}
.track {
  display: flex;
  gap: 4px;
}
.track i {
  flex: 1;
  height: 3px;
  background: var(--line);
  border-radius: 3px;
  overflow: hidden;
}
.track .done {
  background: var(--leaf);
}
.track .current::before {
  display: block;
  content: '';
  height: 100%;
  background: var(--brand);
  transform-origin: left;
}
.track.playing .current::before {
  animation: advance var(--duration) linear;
}
@keyframes advance {
  from {
    transform: scaleX(0);
  }
}
footer {
  justify-content: space-between;
  font-size: 14px;
  font-weight: 700;
}
footer button {
  min-height: 44px;
  gap: 4px;
  justify-content: center;
}
footer button:disabled {
  opacity: 0.43;
}
footer .play {
  background: var(--soft);
  color: var(--brand-strong);
  border-radius: 22px;
  padding: 0 15px;
  font-variant-numeric: tabular-nums;
  gap: 8px;
}
@container (max-height: 196px) {
  .quote {
    margin-inline: 15px;
    font-size: 17px;
    -webkit-line-clamp: 2;
  }
}
@container (max-height: 142px) {
  .quote {
    font-size: 15px;
    -webkit-line-clamp: 1;
    margin-block: 32px;
  }
  .stamp {
    top: 5px;
    left: 8px;
  }
  .place {
    min-height: 36px;
    bottom: 0;
    font-size: 14px;
  }
}
@media (max-width: 374px), (max-height: 520px) {
  .walk {
    padding: 8px;
    gap: 5px;
  }
  .meta time {
    display: none;
  }
  .byline {
    margin-right: auto;
  }
  .copy {
    font-size: 14px;
  }
  footer {
    font-size: 13px;
  }
  footer .play {
    padding: 0 10px;
  }
}
@media (min-width: 900px) {
  .walk {
    padding: 18px;
    gap: 15px;
  }
  article {
    gap: 15px;
  }
  .copy {
    font-size: 16px;
  }
  .copy span {
    -webkit-line-clamp: 4;
  }
}
@media (max-height: 390px) {
  .walk {
    min-height: 258px;
    padding: 6px 10px 4px;
    gap: 4px;
  }
  article {
    gap: 4px;
  }
  .copy {
    min-height: 36px;
  }
  .copy span {
    -webkit-line-clamp: 1;
  }
}
</style>
