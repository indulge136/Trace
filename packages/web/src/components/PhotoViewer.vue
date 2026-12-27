<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ChevronLeft, ChevronRight, RotateCw, X, ZoomIn, ZoomOut } from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'

const current = defineModel<string>({ required: true })
const props = withDefaults(defineProps<{ ids: string[]; title?: string; alt?: string }>(), {
  title: '照片',
  alt: '照片原图',
})
const dialog = ref<HTMLDialogElement>()
const stage = ref<HTMLElement>()
const photo = ref<HTMLImageElement>()
const strip = ref<HTMLElement>()
const index = computed(() => props.ids.indexOf(current.value))
const loading = ref(true)
const failed = ref(false)
const retry = ref(0)
const dragging = ref(false)
const scale = ref(1)
const offset = ref({ x: 0, y: 0 })
const transform = computed(
  () => 'translate3d(' + offset.value.x + 'px,' + offset.value.y + 'px,0) scale(' + scale.value + ')',
)

type Point = { x: number; y: number }
const points = new Map<number, Point>()
let origin = { x: 0, y: 0 }
let anchor = { x: 0, y: 0 }
let startScale = 1
let startSpan = 0
let began = 0
let lastTap: (Point & { at: number }) | undefined
function close() {
  current.value = ''
}
function move(by: number) {
  const id = props.ids[index.value + by]
  if (id) current.value = id
}
function reset() {
  points.clear()
  lastTap = undefined
  dragging.value = false
  scale.value = 1
  offset.value = { x: 0, y: 0 }
}
function clamp(value: number, max: number) {
  return Math.max(-max, Math.min(value, max))
}
function pan(x: number, y: number) {
  if (!photo.value || !stage.value) return
  const boundX = Math.max(0, (photo.value.clientWidth * scale.value - stage.value.clientWidth) / 2)
  const boundY = Math.max(0, (photo.value.clientHeight * scale.value - stage.value.clientHeight) / 2)
  offset.value = { x: clamp(x, boundX), y: clamp(y, boundY) }
}
function toggleZoom(point = { x: 0, y: 0 }) {
  if (scale.value > 1) return reset()
  scale.value = 2.5
  pan(point.x * (1 - scale.value), point.y * (1 - scale.value))
}
function position(event: PointerEvent) {
  const rect = stage.value!.getBoundingClientRect()
  return { x: event.clientX - rect.x - rect.width / 2, y: event.clientY - rect.y - rect.height / 2 }
}
const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y)
function center() {
  const [a, b] = points.values()
  if (!b) return a
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
}
function begin() {
  const [first, second] = points.values()
  startSpan = second ? Math.max(1, distance(first, second)) : 0
  startScale = scale.value
  origin = offset.value
  anchor = center()
}
function down(event: PointerEvent) {
  if (event.button !== 0 || points.size >= 2 || loading.value || failed.value) return
  stage.value!.setPointerCapture(event.pointerId)
  points.set(event.pointerId, position(event))
  dragging.value = true
  began = points.size === 1 ? performance.now() : 0
  begin()
}
function drag(event: PointerEvent) {
  if (!points.has(event.pointerId)) return
  points.set(event.pointerId, position(event))
  const at = center()
  if (startSpan) {
    const [first, second] = points.values()
    scale.value = Math.max(1, Math.min(4, (startScale * distance(first, second)) / startSpan))
    // Keep the image point beneath the original midpoint under the moving fingers.
    const ratio = scale.value / startScale
    pan(at.x - (anchor.x - origin.x) * ratio, at.y - (anchor.y - origin.y) * ratio)
    return
  }
  const dx = at.x - anchor.x,
    dy = at.y - anchor.y
  if (scale.value > 1 || !began) return pan(origin.x + dx, origin.y + dy)
  if (Math.abs(dx) > Math.abs(dy)) {
    const atEdge = dx > 0 ? index.value === 0 : index.value === props.ids.length - 1
    offset.value = { x: dx * (atEdge ? 0.18 : 0.8), y: 0 }
  } else offset.value = { x: 0, y: Math.max(0, dy) * 0.65 }
}
function up(event: PointerEvent) {
  if (!points.delete(event.pointerId)) return
  if (points.size) return begin()
  dragging.value = false
  const end = position(event)
  const dx = end.x - anchor.x,
    dy = end.y - anchor.y
  if (scale.value === 1) offset.value = { x: 0, y: 0 }
  if (event.type !== 'pointerup' || !began) return
  if (distance(end, anchor) < 8 && performance.now() - began < 350) {
    const now = performance.now()
    if (lastTap && now - lastTap.at < 310 && distance(lastTap, end) < 32) {
      lastTap = undefined
      toggleZoom(end)
    } else lastTap = { ...end, at: now }
    return
  }
  lastTap = undefined
  if (scale.value > 1) return
  if (Math.abs(dx) > Math.abs(dy) && Math.abs(dx) > 48) move(dx > 0 ? -1 : 1)
  else if (dy > 90 && dy > Math.abs(dx)) close()
}
function showThumb() {
  strip.value?.querySelector('[aria-current="true"]')?.scrollIntoView({ block: 'nearest', inline: 'center' })
}
watch(index, (i) => {
  if (i < 0) close()
})
watch(current, async () => {
  reset()
  failed.value = false
  loading.value = true
  await nextTick()
  showThumb()
})
function reload() {
  failed.value = false
  loading.value = true
  retry.value++
}
onMounted(() => {
  dialog.value?.showModal()
  showThumb()
  window.addEventListener('resize', reset)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', reset)
  dialog.value?.close()
})
</script>
<template>
  <Teleport to="body">
    <dialog
      ref="dialog"
      class="viewer"
      :aria-label="title"
      @cancel.prevent="close"
      @keydown.left.prevent="move(-1)"
      @keydown.right.prevent="move(1)"
    >
      <header>
        <button type="button" aria-label="关闭" @click="close"><X :size="23" /></button>
        <div aria-live="polite">
          <b>{{ title }}</b
          ><span v-if="ids.length > 1">{{ index + 1 }} / {{ ids.length }}</span>
        </div>
        <button
          type="button"
          :aria-label="scale > 1 ? '还原照片' : '放大照片'"
          :disabled="loading || failed"
          @click="toggleZoom()"
        >
          <component :is="scale > 1 ? ZoomOut : ZoomIn" :size="21" />
        </button>
      </header>
      <div class="media-stage">
        <div
          ref="stage"
          class="slide"
          :class="{ dragging, zoomed: scale > 1 }"
          @pointerdown="down"
          @pointermove="drag"
          @pointerup="up"
          @pointercancel="up"
          @lostpointercapture="up"
        >
          <img
            ref="photo"
            :key="current + retry"
            v-show="!failed"
            :src="mediaUrl(current)"
            :alt="alt"
            :style="{ transform }"
            draggable="false"
            @load="loading = false"
            @error="failed = true"
          />
          <div v-if="failed" class="unavailable" role="alert">
            照片暂时无法查看<button type="button" @click="reload"><RotateCw :size="16" />重新加载</button>
          </div>
          <span v-else-if="loading" class="spinner" role="status" aria-label="正在加载原图" />
        </div>
        <button
          v-if="index > 0"
          type="button"
          class="step previous"
          aria-label="上一张照片"
          @click="move(-1)"
        >
          <ChevronLeft />
        </button>
        <button
          v-if="index < ids.length - 1"
          type="button"
          class="step following"
          aria-label="下一张照片"
          @click="move(1)"
        >
          <ChevronRight />
        </button>
      </div>
      <footer v-if="$slots.default || ids.length > 1">
        <div class="caption" v-if="$slots.default"><slot :id="current" /></div>
        <div class="thumbs" v-if="ids.length > 1" ref="strip" role="group" aria-label="选择照片">
          <button
            type="button"
            v-for="(id, n) in ids"
            :key="id"
            :aria-label="'查看第 ' + (n + 1) + ' 张照片'"
            :aria-current="id === current"
            @click="current = id"
          >
            <img loading="lazy" :src="mediaUrl(id, true)" alt="" />
          </button>
        </div>
      </footer>
    </dialog>
  </Teleport>
</template>

<style scoped>
.viewer {
  margin: 0;
  padding: env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom)
    env(safe-area-inset-left);
  border: 0;
  width: 100%;
  height: 100dvh;
  max-width: none;
  max-height: none;
  background: #0a100e;
  color: white;
  overflow: hidden;
  overscroll-behavior: none;
  color-scheme: dark;
}
.viewer[open] {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  grid-template-columns: minmax(0, 1fr);
}
.viewer::backdrop {
  background: #0a100e;
}
header,
header div,
button,
.thumbs,
.slide {
  display: flex;
  align-items: center;
  justify-content: center;
}
header {
  gap: 8px;
  justify-content: space-between;
  padding: 5px 9px;
}
header div {
  gap: 12px;
  min-width: 0;
}
header b {
  font-size: 15px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
header span {
  color: #ceded4;
  font-size: 14px;
  flex: none;
  font-variant-numeric: tabular-nums;
}
button {
  flex: none;
  width: 44px;
  height: 44px;
  border-radius: 50%;
}
button:active {
  background: #ffffff22;
}
button:focus-visible {
  outline-color: #90efb0;
}
.media-stage {
  position: relative;
  overflow: hidden;
}
.slide {
  position: absolute;
  inset: 0;
  touch-action: none;
  cursor: zoom-in;
  user-select: none;
  -webkit-user-select: none;
}
.zoomed {
  cursor: grab;
}
.dragging {
  cursor: grabbing;
}
.slide img {
  max-height: 100%;
  max-width: 100%;
  object-fit: contain;
  pointer-events: none;
}
.step {
  position: absolute;
  top: calc(50% - 22px);
  background: #09130f7d;
  backdrop-filter: blur(5px);
}
.previous {
  left: 10px;
}
.following {
  right: 10px;
}
.unavailable {
  text-align: center;
  color: #ebf3ed;
  font-size: 14px;
}
.unavailable button {
  width: auto;
  gap: 6px;
  margin: 10px auto;
  padding: 0 16px;
  background: #ffffff22;
  border-radius: 24px;
}
.spinner {
  position: absolute;
  border-radius: 50%;
  border: 3px solid #ffffff45;
  border-top-color: white;
  width: 30px;
  height: 30px;
}
footer {
  padding: 8px 0 12px;
}
.caption {
  margin: auto;
  max-width: 660px;
  padding: 6px 20px;
}
.thumbs {
  justify-content: flex-start;
  gap: 5px;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scrollbar-width: none;
  padding: 5px 14px;
}
.thumbs button {
  height: 54px;
  width: 54px;
  border-radius: 12px;
  overflow: hidden;
  border: 2px solid transparent;
  opacity: 0.64;
}
.thumbs button:first-child {
  margin-left: auto;
}
.thumbs button:last-child {
  margin-right: auto;
}
.thumbs img {
  height: 100%;
  width: 100%;
  object-fit: cover;
  border-radius: 9px;
}
.thumbs button[aria-current='true'] {
  border-color: #92ecb0;
  opacity: 1;
}
@media (max-width: 680px) {
  .step {
    top: auto;
    bottom: 6px;
    width: 38px;
    height: 38px;
  }
}
@media (max-height: 480px) {
  header {
    padding-block: 0;
  }
  footer {
    padding: 0 0 3px;
  }
  .thumbs button {
    width: 39px;
    height: 39px;
  }
  .caption {
    padding-block: 0;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .viewer[open] {
    animation: show-photo 0.19s ease-out;
  }
  .slide img {
    animation: show-photo 0.2s ease-out;
  }
  .slide:not(.dragging) img {
    transition: transform 0.22s ease-out;
  }
  .spinner {
    animation: spin-viewer 0.7s linear infinite;
  }
  .thumbs button {
    transition:
      border-color 0.18s,
      opacity 0.18s;
  }
}
@keyframes show-photo {
  from {
    opacity: 0.3;
  }
}
@keyframes spin-viewer {
  to {
    transform: rotate(360deg);
  }
}
</style>
