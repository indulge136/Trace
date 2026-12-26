<script setup lang="ts">
import { AudioLines, Images, MapPin } from 'lucide-vue-next'
import type { Engagement, FeedRecord } from '@/types'
import { mediaUrl } from '@/api/client'
import PostKind from '@/components/PostKind.vue'
import RecordActions from '@/components/RecordActions.vue'

defineProps<{ records: FeedRecord[] }>()
const emit = defineEmits<{ likes: [delta: number] }>()
function update(record: FeedRecord, state: Omit<Engagement, 'comment_count'>) {
  emit('likes', state.like_count - record.like_count)
  Object.assign(record, state)
}
</script>

<template>
  <div class="gallery">
    <article v-for="record in records" :key="record.id" class="work" :class="record.kind">
      <RouterLink class="entry" :to="'/records/' + record.id">
        <div class="visual">
          <img
            v-if="record.media_ids.length"
            :src="mediaUrl(record.media_ids[0], true)"
            loading="lazy"
            :alt="record.body ? '' : '查看足迹照片'"
          />
          <p v-else>
            <span v-if="record.voice_ms" class="audio"
              ><AudioLines :size="18" />语音 · {{ Math.ceil(record.voice_ms / 1000) }} 秒</span
            >
            {{ record.body || (record.voice_ms ? '' : record.place?.name || '到此一游') }}
          </p>
          <PostKind :kind="record.kind" />
          <span v-if="record.media_ids.length > 1" class="photos"
            ><Images :size="14" />{{ record.media_ids.length }}</span
          >
        </div>
        <p v-if="record.media_ids.length && (record.body || record.voice_ms)" class="caption">
          <span v-if="record.voice_ms" class="audio"
            ><AudioLines :size="18" />语音 · {{ Math.ceil(record.voice_ms / 1000) }} 秒</span
          >
          {{ record.body }}
        </p>
      </RouterLink>
      <div class="meta">
        <RouterLink v-if="record.place" class="at" :to="'/places/' + record.place.id"
          ><MapPin :size="13" /><span>{{ record.place.name }}</span></RouterLink
        >
        <time :datetime="record.occurred_at" :title="record.occurred_at.slice(0, 10)">{{
          record.occurred_at.slice(5, 10)
        }}</time>
      </div>
      <RecordActions :record="record" @change="update(record, $event)" />
    </article>
  </div>
</template>

<style scoped>
.gallery {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 190px), 1fr));
  gap: 16px;
}
.work {
  --photo-radius: 17px;
  position: relative;
  isolation: isolate;
  display: flex;
  flex-direction: column;
  min-width: 0;
  border-radius: var(--photo-radius);
  border: 1px solid var(--line);
  background: var(--surface);
  transition:
    transform 0.2s,
    box-shadow 0.2s;
}
.entry::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: var(--photo-radius);
}
.entry:focus-visible::after {
  outline: 3px solid var(--brand);
}
.visual {
  position: relative;
  border-radius: var(--photo-radius) var(--photo-radius) 0 0;
  overflow: hidden;
  display: grid;
  align-items: center;
  aspect-ratio: 4/3;
  background-color: #e5f8e9;
}
.entry:has(.visual p) {
  display: grid;
  flex: 1;
}
.entry .visual:has(p) {
  background-image: radial-gradient(#14362214 1px, transparent 1px);
  background-size: 12px 12px;
  aspect-ratio: auto;
  min-height: 154px;
}
.review .visual {
  background-color: #fff2d4;
}
.visual img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.3s;
}
.visual .post-kind,
.photos {
  position: absolute;
  top: 8px;
}
.visual .post-kind {
  left: 8px;
}
.photos {
  right: 8px;
  display: flex;
  align-items: center;
  gap: 4px;
  color: white;
  background: #0d281cb3;
  padding: 2px 6px;
  border-radius: 15px;
  font-size: 12px;
}
.entry p {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  overflow-wrap: anywhere;
  line-height: 1.5;
  font-weight: 600;
  font-size: 15px;
}
.entry .visual p {
  -webkit-line-clamp: 4;
  margin: 38px 14px 12px;
  font-family: var(--display);
  font-size: 16px;
  font-weight: 700;
  white-space: pre-line;
}
.entry .caption {
  margin: 9px 11px 0;
}
.audio {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 14px;
  font-weight: 650;
  color: var(--brand);
}
.meta,
.at {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 3px;
}
.meta {
  padding: 2px 10px 0;
  margin-top: auto;
  font-size: 12px;
  color: var(--soc-muted);
  min-height: 34px;
  justify-content: space-between;
}
.at {
  min-height: 32px;
  position: relative;
}
.at span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.at:hover {
  color: var(--brand);
}
time {
  font-variant-numeric: tabular-nums;
  flex: none;
}
.work :deep(.engagement) {
  position: relative;
  margin-inline: 6px;
  justify-content: space-around;
  border-top: 1px solid var(--line);
}
.work :deep(.engagement button) {
  flex: 1;
  min-width: 0;
  padding: 0;
  min-height: 44px;
}
@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .work:has(.entry:hover) {
    transform: translateY(-2px);
    box-shadow: var(--shadow);
  }
  .entry:hover img {
    transform: scale(1.035);
  }
}
@media (max-width: 600px) {
  .gallery {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
  .visual {
    aspect-ratio: 1 / 1.04;
  }
  .entry p {
    font-size: 14px;
  }
  .entry .caption {
    margin: 7px 9px 0;
  }
  .entry .visual p {
    margin-inline: 11px;
    font-size: 15px;
  }
  .meta {
    padding-inline: 8px;
  }
  .work :deep(.engagement) {
    margin-inline: 2px;
  }
}
</style>
