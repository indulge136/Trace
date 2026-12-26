<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChartNoAxesColumn, Check, Download, Route } from 'lucide-vue-next'
import type { Trail } from '@/components/footprints'
import type { FeedRecord } from '@/types'
import { mediaUrl } from '@/api/client'
import Modal from '@/components/Modal.vue'
import { decodePhoto, themes } from './poster'
import { drawDayTicket } from './dayTicket'
import { useImagePreview } from './useImagePreview'

const props = defineProps<{ day: string; entries: FeedRecord[]; trail: Trail }>()
const emit = defineEmits<{ close: [] }>()
const caption = ref('')
const theme = ref(0)
const zoomed = ref(false)
const showRoute = ref(!!props.trail.legs.length)
const photos = computed(() => [...new Set(props.entries.flatMap((item) => item.media_ids))])
const selected = ref(photos.value.slice(0, 3))
const times = computed(() => props.entries.map((item) => item.occurred_at.slice(11, 16)))
const places = computed(() => new Set(props.trail.points.map((point) => point.place_id)).size)
watch(photos, (ids) => {
  selected.value = selected.value.filter((id) => ids.includes(id))
})
function toggle(id: string) {
  if (selected.value.includes(id)) selected.value = selected.value.filter((value) => value !== id)
  else if (selected.value.length < 3) selected.value.push(id)
}
// Editing the caption or changing paper should not re-download a private photo.
const decoded = new Map<string, Promise<HTMLImageElement>>()
function imageFor(id: string) {
  if (!decoded.has(id))
    decoded.set(
      id,
      decodePhoto(id).catch((error) => {
        decoded.delete(id)
        throw error
      }),
    )
  return decoded.get(id)!
}
const { url, download, error, retry } = useImagePreview(
  () => ({
    day: props.day,
    times: times.value,
    places: places.value,
    photoCount: photos.value.length,
    caption: caption.value,
    theme: theme.value,
    photos: [...selected.value],
    trail: showRoute.value ? props.trail : undefined,
  }),
  async (data) => {
    for (const id of decoded.keys()) if (!data.photos.includes(id)) decoded.delete(id)
    const images = await Promise.all(data.photos.map(imageFor))
    return drawDayTicket({ ...data, photos: images })
  },
)
</script>

<template>
  <Modal :model-value="true" title="足迹票根" @update:model-value="emit('close')">
    <section class="ticket-maker" :class="{ zoomed }">
      <div class="proof">
        <button
          v-if="url"
          type="button"
          class="show"
          :aria-label="zoomed ? '缩小预览' : '放大预览'"
          @click="zoomed = !zoomed"
        >
          <img :src="url" alt="足迹票根预览" />
        </button>
        <div v-else-if="error" class="error" role="alert">
          {{ error }} <button class="btn sm" @click="retry++">重试</button>
        </div>
        <span v-else class="muted" role="status">正在生成票根…</span>
      </div>
      <template v-if="!zoomed">
        <input
          v-model="caption"
          type="text"
          maxlength="16"
          aria-label="票根标题"
          placeholder="给这一天起个标题（可选）"
        />
        <div class="choices" role="group" aria-label="票根配色">
          <button
            v-for="(paper, i) in themes"
            :key="paper.name"
            type="button"
            :aria-pressed="i === theme"
            @click="theme = i"
          >
            <i :style="{ backgroundColor: paper.paper, borderColor: paper.accent }" />{{ paper.name }}
          </button>
        </div>
        <div v-if="trail.legs.length" class="choices" role="group" aria-label="票根图案">
          <button type="button" :aria-pressed="showRoute" @click="showRoute = true">
            <Route :size="17" />路线轮廓
          </button>
          <button type="button" :aria-pressed="!showRoute" @click="showRoute = false">
            <ChartNoAxesColumn :size="17" />记录时段
          </button>
        </div>
        <section v-if="photos.length">
          <div class="between photo-title">
            <b>照片 {{ selected.length }} / 3</b>
            <button type="button" @click="selected = selected.length ? [] : photos.slice(0, 3)">
              {{ selected.length ? '清空选择' : photos.length <= 3 ? '全选' : '选前 3 张' }}
            </button>
          </div>
          <div class="options">
            <button
              v-for="(id, i) in photos"
              :key="id"
              type="button"
              :aria-label="'第 ' + (i + 1) + ' 张照片'"
              :aria-pressed="selected.includes(id)"
              :disabled="selected.length === 3 && !selected.includes(id)"
              @click="toggle(id)"
            >
              <img :src="mediaUrl(id, true)" alt="" loading="lazy" />
              <Check v-if="selected.includes(id)" :size="17" />
            </button>
          </div>
        </section>
      </template>
    </section>
    <template #footer>
      <div class="between save-ticket">
        <small class="muted">{{ day }} · PNG</small>
        <a v-if="download" class="btn primary" :href="download" :download="'Trace-' + day + '-足迹票根.png'"
          ><Download :size="17" />保存票根</a
        >
        <button v-else type="button" class="btn primary" disabled>保存票根</button>
      </div>
    </template>
  </Modal>
</template>

<style scoped>
.ticket-maker {
  display: grid;
  gap: 9px;
  grid-template-columns: minmax(0, 1fr);
}
.proof {
  height: clamp(170px, 36dvh, 335px);
  display: grid;
  place-items: center;
  background:
    radial-gradient(#7c91812a 1px, transparent 1px) 0 0 / 13px 13px,
    var(--bg);
  border-radius: 17px;
  padding: 10px;
  margin-bottom: 4px;
}
.show {
  min-height: 0;
  height: 100%;
  aspect-ratio: 3/4;
  cursor: zoom-in;
}
.proof img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
  box-shadow: 0 3px 10px #20381e35;
  animation: print 280ms ease-out;
}
.zoomed .proof {
  height: min(62dvh, 112vw, 622px);
  padding: 0;
  background: none;
}
.zoomed .show {
  cursor: zoom-out;
}
@keyframes print {
  from {
    opacity: 0.4;
    transform: translateY(-6px) rotate(-1.5deg);
  }
}
input {
  width: 100%;
  min-height: 44px;
}
.choices,
.options {
  display: flex;
  gap: 7px;
}
.choices button {
  border: 1px solid var(--line);
  color: var(--muted);
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 42px;
  border-radius: 14px;
  font-size: 14px;
  font-weight: 650;
  gap: 6px;
  flex: 1;
}
.choices i {
  border: 2px solid;
  width: 17px;
  height: 17px;
  border-radius: 50%;
}
.choices [aria-pressed='true'] {
  border-color: var(--leaf);
  color: var(--brand-strong);
  background: var(--soft);
}
.options {
  overflow-x: auto;
  scrollbar-width: thin;
  padding: 4px 3px;
}
.photo-title {
  font-size: 14px;
}
.photo-title button {
  min-height: 36px;
  color: var(--brand);
  font-weight: 650;
  font-size: 13px;
}
.options button {
  position: relative;
  flex: none;
  width: 59px;
  height: 59px;
}
.options img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
  border-radius: 12px;
}
.options button[aria-pressed='true'] img {
  outline: 2px solid var(--brand);
  outline-offset: 1px;
}
.options svg {
  position: absolute;
  bottom: 3px;
  right: 3px;
  padding: 2px;
  color: white;
  background: var(--brand);
  border-radius: 50%;
  stroke-width: 3px;
}
.save-ticket {
  gap: 8px;
}
@media (max-width: 359px) {
  .choices button {
    font-size: 13px;
    gap: 4px;
  }
  .save-ticket .btn {
    padding-inline: 12px;
  }
}
</style>
