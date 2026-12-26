<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowUpRight, Images, LockKeyhole, MapPin } from 'lucide-vue-next'
import type { Place, FeedRecord } from '@/types'
import { mediaUrl } from '@/api/client'
import Avatar from '@/components/Avatar.vue'
import FavoriteButton from '@/components/FavoriteButton.vue'
import ReportButton from '@/components/ReportButton.vue'
import PhotoViewer from '@/components/PhotoViewer.vue'
import { recordPreview } from '../records/shared'

const props = defineProps<{ place: Place; records: FeedRecord[] }>()
const emit = defineEmits<{ refresh: [] }>()
const current = ref('')
const pictures = computed(() => props.records.flatMap((item) => item.media_ids))
const cover = computed(() => pictures.value.slice(0, 3))
const source = computed(() => props.records.find((item) => item.media_ids.includes(current.value)))
const privatePlace = computed(() => props.place.scope === 'private')
const shortDescription = computed(() => props.place.description.length <= 42)

// Limit refreshes to the open viewer so a withdrawn public post disappears while browsing.
watch(
  () => !!current.value,
  (open, _, cleanup) => {
    if (!open) return
    const refresh = () => {
      if (!document.hidden) emit('refresh')
    }
    const timer = window.setInterval(refresh, 20000)
    document.addEventListener('visibilitychange', refresh)
    cleanup(() => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
    })
  },
)
</script>
<template>
  <header class="place-top" :class="{ pictured: cover.length }">
    <button
      v-if="cover.length"
      type="button"
      class="covers"
      :class="{ collage: cover.length > 1 }"
      :aria-label="'浏览近期照片，共 ' + pictures.length + ' 张'"
      @click="current = cover[0]"
    >
      <img v-for="id in cover" :key="id" :src="mediaUrl(id, true)" alt="" />
      <span
        ><Images :size="15" />{{ pictures.length > 1 ? '近期照片 · ' + pictures.length : '查看照片' }}</span
      >
    </button>
    <span v-else class="place-symbol"><MapPin :size="23" /></span>
    <span v-if="privatePlace" class="pill locked"><LockKeyhole :size="14" />仅自己</span>
    <div v-else class="tools">
      <FavoriteButton kind="place" :id="place.id" /><ReportButton kind="place" :id="place.id" />
    </div>
    <div class="place-title">
      <h1>{{ place.name }}</h1>
      <p v-if="shortDescription && place.description">
        <MapPin v-if="cover.length" :size="13" /> {{ place.description }}
      </p>
    </div>
  </header>
  <p v-if="!shortDescription" class="description text">{{ place.description }}</p>
  <p v-if="place.aliases.length" class="description">也叫 {{ place.aliases.join('、') }}</p>
  <PhotoViewer v-if="current" v-model="current" :ids="pictures" :title="place.name" alt="地点照片">
    <RouterLink v-if="source" class="source" :to="'/records/' + source.id">
      <Avatar :user="source.author" :size="34" />
      <div class="grow">
        <b>{{ source.author.display_name }}</b
        ><small>{{ source.occurred_at.slice(0, 10).replaceAll('-', '.') }}</small>
        <p>{{ recordPreview(source, '查看帖子') }}</p>
      </div>
      <span>看原帖<ArrowUpRight :size="14" /></span>
    </RouterLink>
  </PhotoViewer>
</template>
<style scoped>
.place-top {
  min-width: 0;
  display: grid;
  position: relative;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 13px 8px;
  padding: 14px 16px;
  background:
    radial-gradient(circle at 87% 0%, #fff4ba 0 12%, transparent 12.3%),
    linear-gradient(125deg, #def6df, #f7faef);
  isolation: isolate;
  overflow: hidden;
}
.place-top.pictured {
  min-height: clamp(158px, 31vw, 238px);
  color: white;
  background: #154129;
}
.covers {
  position: absolute;
  inset: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr);
  gap: 2px;
  width: 100%;
  height: 100%;
  background: #e7f3e8;
  z-index: -1;
}
.covers:focus-visible {
  outline-offset: -4px;
  outline-color: white;
}
.covers.collage {
  grid-template-columns: 1.9fr 1fr;
  grid-template-rows: repeat(2, minmax(0, 1fr));
}
.covers img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  min-height: 0;
  background: var(--brand-strong);
}
.collage img:first-child,
.collage img:nth-child(2):last-child {
  grid-row: span 2;
}
.covers::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(0deg, #061810e8 0%, #081a1280 34%, transparent 74%);
}
.covers span,
.locked,
.source,
.source span,
.place-symbol,
.tools {
  display: flex;
  align-items: center;
  gap: 5px;
}
.covers span {
  position: absolute;
  top: 16px;
  left: 16px;
  padding: 6px 10px;
  font-weight: 650;
  color: white;
  z-index: 1;
  background: #1424199e;
  backdrop-filter: blur(8px);
  border-radius: 50px;
  font-size: 12px;
}
.place-symbol {
  color: var(--brand);
}
.tools,
.locked {
  grid-column: 2;
  grid-row: 1;
  align-self: start;
}
.tools {
  gap: 4px;
}
.tools :deep(.icon-btn) {
  width: 37px;
  height: 37px;
  border: 0;
  background: #fffffff2;
  color: var(--ink);
}
.place-title {
  grid-column: 1/-1;
  grid-row: 2;
  align-self: end;
  overflow-wrap: anywhere;
}
.pictured .place-title {
  pointer-events: none;
  text-shadow: 0 1px 4px #0c181482;
}
.place-title h1 {
  font-size: clamp(21px, 4vw, 28px);
  line-height: 1.26;
}
.place-title p {
  font-size: 13px;
  margin-top: 5px;
}
.description {
  color: var(--muted);
  padding: 8px 16px 0;
  font-size: 13px;
}
.source {
  gap: 10px;
  text-align: left;
  padding: 5px 0;
  color: #fff;
}
.source b {
  margin-right: 8px;
}
.source small,
.source p {
  color: #d5e0d8;
}
.source p {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 14px;
}
.source span {
  font-size: 13px;
  white-space: nowrap;
  color: #a0eeb6;
  gap: 2px;
}
@media (max-width: 360px) {
  .place-top {
    padding: 12px;
  }
  .source {
    gap: 6px;
  }
  .source small {
    display: none;
  }
}
@media (max-height: 480px) {
  .source {
    padding-block: 0;
  }
  .source p {
    display: none;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .covers img {
    animation: cover-in 0.38s ease-out;
  }
}
@keyframes cover-in {
  from {
    opacity: 0.5;
  }
}
</style>
