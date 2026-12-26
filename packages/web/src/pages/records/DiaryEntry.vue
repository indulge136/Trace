<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ArrowUpRight,
  AudioLines,
  ChevronLeft,
  ChevronRight,
  LockKeyhole,
  MapPin,
  UsersRound,
  Globe2,
} from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import type { FeedRecord } from '@/types'
import Modal from '@/components/Modal.vue'
import { permissions } from './shared'

const props = defineProps<{ item: FeedRecord; playing: boolean }>()
const emit = defineEmits<{ pause: [] }>()
const photoIndex = ref(0)
const expanded = ref(false)
const failed = ref(false)
const photo = computed(() => props.item.media_ids[photoIndex.value])
const audio = ref<HTMLAudioElement>()
const target = computed(() => '/records/' + props.item.id)
const text = computed(
  () => props.item.body || (props.item.voice_ms ? '一段声音' : props.item.place?.name || '一张照片'),
)
const audience = { private: LockKeyhole, selected: UsersRound, public: Globe2 }
watch(
  () => props.playing,
  (playing) => {
    if (playing) audio.value?.pause()
  },
)
watch(photo, () => {
  failed.value = false
})
function changePhoto(by: number) {
  emit('pause')
  photoIndex.value = (photoIndex.value + by + props.item.media_ids.length) % props.item.media_ids.length
}
function enlarge() {
  emit('pause')
  expanded.value = true
}
</script>

<template>
  <article class="diary-entry" @pointerdown.capture="emit('pause')" @focusin="emit('pause')">
    <div class="meta">
      <time :datetime="item.occurred_at">{{ item.occurred_at.slice(11, 16) }}</time>
      <span v-if="item.place" class="location"
        ><MapPin :size="15" /><strong>{{ item.place.name }}</strong></span
      >
      <span class="scope"
        ><component :is="audience[item.visibility]" :size="14" />{{ permissions[item.visibility] }}</span
      >
    </div>
    <div class="memory" :class="{ paper: !photo || failed }">
      <button v-if="photo && !failed" type="button" class="photo" aria-label="放大照片" @click="enlarge">
        <img :src="mediaUrl(photo)" :key="photo" alt="这条足迹的照片" @error="failed = true" />
      </button>
      <RouterLink v-else :to="target" class="quote">
        <AudioLines v-if="item.voice_ms" :size="25" />
        <span>{{ text }}</span>
      </RouterLink>
      <template v-if="item.media_ids.length > 1">
        <button type="button" class="arrow previous" aria-label="上一张照片" @click="changePhoto(-1)">
          <ChevronLeft :size="19" />
        </button>
        <button type="button" class="arrow next" aria-label="下一张照片" @click="changePhoto(1)">
          <ChevronRight :size="19" />
        </button>
        <span class="count-photos">{{ photoIndex + 1 }} / {{ item.media_ids.length }}</span>
      </template>
    </div>
    <audio
      v-if="item.voice_ms"
      ref="audio"
      :src="'/api/v1/records/' + item.id + '/voice?v=' + item.version"
      controls
      preload="none"
      aria-label="语音足迹"
      @play="emit('pause')"
    />
    <RouterLink :to="target" class="original">
      <span v-if="photo && !failed && item.body">{{ item.body }}</span>
      <span v-else-if="item.topics.length" class="tags">{{
        item.topics
          .slice(0, 3)
          .map((t) => '#' + t.name)
          .join('  ')
      }}</span>
      <span v-else class="tags">查看这条足迹</span>
      <ArrowUpRight :size="19" />
    </RouterLink>
    <Modal v-model="expanded" title="照片"
      ><img class="full" v-if="photo" :src="mediaUrl(photo)" alt="足迹原图"
    /></Modal>
  </article>
</template>

<style scoped>
.diary-entry {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  min-height: 0;
  padding: 12px 18px 8px;
  background: var(--surface);
  overflow-y: auto;
  overscroll-behavior-y: contain;
  animation: page-in 260ms ease-out;
}
.meta,
.scope,
.location,
.original {
  display: flex;
  align-items: center;
  gap: 5px;
}
.meta {
  gap: 12px;
  color: var(--brand-strong);
}
time {
  font: 900 25px/1.25 var(--display);
  letter-spacing: -0.5px;
  font-variant-numeric: tabular-nums;
}
.location {
  min-width: 0;
  color: var(--ink);
  font-size: 14px;
}
.location strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.scope {
  margin-left: auto;
  flex: none;
  font-size: 12px;
  color: var(--muted);
}
.meta svg,
.original svg {
  flex: none;
}
.memory {
  position: relative;
  min-height: 90px;
  flex: 1;
  isolation: isolate;
  background: var(--bg);
  border-radius: 22px;
  overflow: hidden;
  container-type: size;
}
.photo,
.quote,
.photo img {
  width: 100%;
  height: 100%;
  display: block;
}
.photo img {
  object-fit: cover;
  animation: photo-in 400ms ease-out;
}
.photo:focus-visible,
.quote:focus-visible {
  outline-offset: -4px;
}
.paper {
  color: #173a2d;
  background:
    radial-gradient(ellipse at 100% 0%, #ffde77b0, transparent 58%), linear-gradient(135deg, #d6f3df, #fff9e3);
}
.paper::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  background: radial-gradient(#2a61422e 1px, transparent 1px) 0 0/14px 14px;
}
.quote {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 8px;
  padding: 16px clamp(22px, 7cqw, 44px);
  font-size: clamp(18px, 7cqh, 27px);
  font-weight: 750;
  line-height: 1.55;
  white-space: pre-wrap;
}
.quote span,
.original span {
  overflow: hidden;
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 6;
}
@container (max-height:330px) {
  .quote span {
    -webkit-line-clamp: 4;
  }
}
@container (max-height:205px) {
  .quote span {
    -webkit-line-clamp: 2;
  }
  .quote svg {
    display: none;
  }
}
.arrow,
.count-photos {
  position: absolute;
  background: #14251f9e;
  color: white;
  border-radius: 22px;
}
.arrow {
  top: 50%;
  transform: translateY(-50%);
  width: 40px;
  height: 44px;
  display: grid;
  place-items: center;
}
.previous {
  left: 8px;
}
.next {
  right: 8px;
}
.count-photos {
  right: 12px;
  bottom: 10px;
  padding: 2px 9px;
  font-size: 12px;
  font-weight: 700;
}
.original {
  gap: 12px;
  justify-content: space-between;
  min-height: 44px;
  flex: none;
  font-size: 15px;
  line-height: 1.5;
}
.original span {
  -webkit-line-clamp: 2;
}
.tags,
.original svg {
  color: var(--brand);
  font-weight: 650;
  white-space: pre-wrap;
}
audio {
  width: 100%;
  min-height: 42px;
  height: 42px;
  flex: none;
}
.full {
  display: block;
  max-width: 100%;
  max-height: 72dvh;
  object-fit: contain;
  margin: auto;
  border-radius: 14px;
}
@keyframes page-in {
  from {
    opacity: 0.35;
    transform: translateY(9px);
  }
}
@keyframes photo-in {
  from {
    opacity: 0.7;
    transform: scale(1.025);
  }
}
@media (max-height: 680px) {
  .diary-entry {
    padding: 7px 12px 0;
    gap: 5px;
  }
  time {
    font-size: 20px;
  }
  .meta {
    gap: 7px;
  }
  .original {
    font-size: 14px;
  }
  .memory {
    border-radius: 16px;
  }
}
@media (min-width: 900px) and (min-height: 600px) {
  .diary-entry {
    padding: 22px 24px 12px;
    gap: 18px;
  }
  .original {
    font-size: 17px;
    line-height: 1.7;
  }
  .original span {
    -webkit-line-clamp: 5;
  }
}
</style>
