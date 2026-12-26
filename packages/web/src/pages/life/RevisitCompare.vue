<script setup lang="ts">
import { computed, defineAsyncComponent, ref, shallowRef, watch } from 'vue'
import {
  ArrowUpRight,
  Camera,
  ChevronsLeftRight,
  GalleryVerticalEnd,
  ImagePlus,
  RefreshCw,
} from 'lucide-vue-next'
import Modal from '@/components/Modal.vue'
import { mediaUrl } from '@/api/client'
import { recordPreview } from '../records/shared'
import { dayGap, reshoot, type Revisit, type VisitFrame } from './revisit'

const RevisitPrint = defineAsyncComponent(() => import('./RevisitPrint.vue'))
const props = defineProps<{ visit: Revisit }>()
const emit = defineEmits<{ close: [] }>()
const pair = shallowRef([props.visit.earlier, props.visit.later])
const days = computed(() => dayGap(pair.value[0], pair.value[1]))
const shown = computed(() => (days.value ? pair.value : pair.value.slice(0, 1)))
const picker = ref<HTMLElement>()
const picking = ref<number | null>(null)
watch(picking, () => picker.value?.scrollIntoView({ block: 'nearest' }), { flush: 'post' })
const options = computed(() =>
  shown.value.map((_, index) =>
    props.visit.photos.filter((frame) => !days.value || frame.day !== pair.value[1 - index].day),
  ),
)
const printing = ref(false)
const position = ref(50)
const guided = ref(true)
const beside = ref(false)
const failed = ref(false)
const retry = ref(0)
function choose(frame: VisitFrame) {
  if (picking.value === null) return
  const other = pair.value[1 - picking.value]
  pair.value = !days.value || frame.day < other.day ? [frame, other] : [other, frame]
  picking.value = null
  reset()
}
function reset() {
  failed.value = false
  position.value = 50
  retry.value++
}
</script>
<template>
  <Modal :model-value="true" title="老地方" @update:model-value="emit('close')">
    <div class="memory">
      <div class="place-label">
        <h3>{{ visit.place.name }}</h3>
        <span v-if="days">相隔 {{ days }} 天</span>
      </div>
      <figure
        v-if="!failed"
        :key="retry"
        class="wipe"
        :class="{ beside, single: !days, guided }"
        @pointerdown="guided = false"
        @keydown="guided = false"
        :style="{ '--split': position + '%' }"
      >
        <img
          v-for="(frame, index) in shown"
          :key="frame.photo"
          :src="mediaUrl(frame.photo)"
          :alt="frame.day + ' 的照片'"
          :class="{ old: !index }"
          draggable="false"
          @error="failed = true"
        />
        <template v-if="days && !beside">
          <span class="divider" aria-hidden="true"><ChevronsLeftRight :size="21" /></span>
          <input
            type="range"
            v-model.number="position"
            min="0"
            max="100"
            step="1"
            aria-label="滑动对照两张照片"
            :aria-valuetext="'左侧显示 ' + position + '% 的早期照片'"
          />
        </template>
      </figure>
      <div v-else class="unavailable" role="alert">
        <p>照片暂时无法读取</p>
        <button type="button" class="btn sm" @click="reset">重新加载</button>
      </div>
      <div v-if="days" class="mode">
        <span>{{ beside ? '并排查看两张原照' : '左右拖动看变化' }}</span>
        <button type="button" :aria-pressed="beside" @click="beside = !beside">
          <component :is="beside ? ChevronsLeftRight : GalleryVerticalEnd" :size="15" />{{
            beside ? '滑动对照' : '并排看'
          }}
        </button>
      </div>
      <div class="captions" :class="{ single: !days }">
        <div v-for="(frame, index) of shown" :key="frame.photo">
          <button
            type="button"
            v-if="options[index].length > 1"
            :aria-expanded="picking === index"
            :aria-label="'更换 ' + frame.day + ' 的照片'"
            @click="picking = picking === index ? null : index"
          >
            <time>{{ frame.day.replaceAll('-', '.') }}</time
            ><RefreshCw :size="14" />
          </button>
          <time v-else>{{ frame.day.replaceAll('-', '.') }}</time>
          <RouterLink :to="'/records/' + frame.entry.id" @click="emit('close')">
            <span>{{ recordPreview(frame.entry, '查看这条足迹') }}</span
            ><ArrowUpRight :size="14" />
          </RouterLink>
        </div>
      </div>
      <section v-if="picking !== null" ref="picker" class="picker">
        <h4>选择{{ days ? (picking === 0 ? '左侧' : '右侧') : '参考' }}照片</h4>
        <div class="options">
          <button
            v-for="(frame, i) of options[picking]"
            :key="frame.photo"
            type="button"
            :aria-pressed="pair[picking].photo === frame.photo"
            :aria-label="'选择 ' + frame.day + ' 第 ' + (i + 1) + ' 张'"
            @click="choose(frame)"
          >
            <img :src="mediaUrl(frame.photo, true)" loading="lazy" alt="" />
            <small>{{ frame.day.replaceAll('-', '.') }}</small>
          </button>
        </div>
      </section>
      <p v-else-if="!days" class="muted small">
        把这张照片叠在取景框上，找到原来的角度。另一天留下新照片后，就能在这里对照。
      </p>
    </div>
    <template #footer>
      <div class="tools">
        <RouterLink class="btn" :class="{ primary: !days }" :to="reshoot(pair[0])"
          ><Camera :size="17" />{{ days ? '照着左图拍' : '照着拍' }}</RouterLink
        >
        <button v-if="days" class="btn primary" type="button" :disabled="failed" @click="printing = true">
          <ImagePlus :size="17" />生成对照卡
        </button>
      </div>
    </template>
  </Modal>
  <RevisitPrint v-if="printing" :name="visit.place.name" :frames="pair" @close="printing = false" />
</template>
<style scoped>
.memory {
  display: grid;
  gap: 10px;
  grid-template-columns: minmax(0, 1fr);
}
.place-label,
.mode,
.mode button,
.captions a,
.captions button,
.tools {
  display: flex;
  align-items: center;
  gap: 7px;
}
.place-label,
.mode {
  justify-content: space-between;
}
h3 {
  line-height: 1.3;
  font-size: 18px;
  overflow-wrap: anywhere;
}
.place-label span {
  flex: none;
  color: #176441;
  background: #e8f6dc;
  padding: 4px 10px;
  border-radius: 13px;
  font-weight: 700;
  font-size: 13px;
}
.wipe,
.unavailable {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  margin: 0;
  background: #12251f;
  overflow: hidden;
  border-radius: 16px;
}
.wipe img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  user-select: none;
  pointer-events: none;
}
.wipe:not(.beside, .single) img.old {
  clip-path: inset(0 calc(100% - var(--split)) 0 0);
  z-index: 1;
}
.wipe.beside {
  display: flex;
  gap: 2px;
  aspect-ratio: 2 / 1;
}
.wipe.beside img,
.wipe.single img {
  position: static;
  flex: 1;
  min-width: 0;
  object-fit: contain;
}
.divider {
  position: absolute;
  top: 0;
  bottom: 0;
  left: var(--split);
  width: 2px;
  margin-left: -1px;
  background: white;
  z-index: 2;
  box-shadow: 0 0 4px #17201f50;
}
.divider svg {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 39px;
  height: 39px;
  padding: 8px;
  border-radius: 50%;
  color: #136341;
  background: #fff;
  box-shadow: 0 3px 14px #0c33284f;
}
.wipe input {
  appearance: none;
  -webkit-appearance: none;
  opacity: 0;
  position: absolute;
  z-index: 3;
  inset: 0;
  width: 100%;
  height: 100%;
  min-height: 0;
  padding: 0;
  margin: 0;
  border: 0;
  touch-action: pan-y;
  cursor: ew-resize;
}
.wipe input::-webkit-slider-thumb {
  appearance: none;
  width: 1px;
  height: 100%;
}
.wipe input::-moz-range-thumb {
  width: 1px;
  height: 100%;
}
.wipe:has(:focus-visible) {
  outline: 3px solid var(--brand);
  outline-offset: 3px;
}
.unavailable {
  display: grid;
  place-content: center;
  justify-items: center;
  color: white;
  gap: 12px;
}
.mode {
  color: var(--muted);
  font-size: 13px;
  margin: -6px 0;
}
.mode button {
  color: var(--brand-strong);
  font-weight: 700;
  min-height: 36px;
}
.captions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
.captions.single {
  grid-template-columns: 1fr;
}
.captions time {
  display: flex;
  align-items: center;
  min-height: 31px;
  font-size: 14px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.captions button {
  color: var(--brand-strong);
  border-radius: 7px;
}
.captions button[aria-expanded='true'] {
  background: var(--soft);
}
.captions a {
  align-items: flex-start;
  font-size: 13px;
  color: var(--muted);
}
.captions a span {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  overflow-wrap: anywhere;
}
.captions a svg {
  margin-top: 3px;
  flex: none;
}
.options {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(79px, 1fr));
  gap: 6px;
  max-height: 216px;
  overflow-y: auto;
}
.picker {
  scroll-margin-bottom: 84px;
}
.picker h4 {
  font-size: 14px;
  margin: 6px 0;
}
.options button {
  padding: 3px;
  border-radius: 12px;
  border: 2px solid transparent;
}
.options button[aria-pressed='true'] {
  border-color: var(--brand);
  background: var(--soft);
}
.options img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  border-radius: 8px;
  display: block;
}
.options small {
  font-size: 11px;
}
.tools > * {
  flex: 1;
  font-size: 14px;
  padding-inline: 5px;
}
@media (prefers-reduced-motion: no-preference) {
  .wipe {
    animation: reveal 0.25s ease-out;
  }
  .wipe.guided:not(.beside, .single) .divider {
    animation: peek 0.58s ease-out;
  }
  .wipe.guided:not(.beside, .single) .old {
    animation: unveil 0.58s ease-out;
  }
  .picker {
    animation: reveal 0.19s ease-out;
  }
}
@keyframes peek {
  from {
    left: calc(var(--split) + 9%);
  }
}
@keyframes unveil {
  from {
    clip-path: inset(0 calc(91% - var(--split)) 0 0);
  }
}
@keyframes reveal {
  from {
    opacity: 0.45;
    transform: translateY(4px);
  }
}
</style>
