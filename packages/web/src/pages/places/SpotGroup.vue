<script setup lang="ts">
import { computed } from 'vue'
import { MapPin, Check } from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import Avatar from '@/components/Avatar.vue'
import Modal from '@/components/Modal.vue'
import PostKind from '@/components/PostKind.vue'
import type { DiscoveryPost } from '@/types'
import { recordPreview, recordTime } from '../records/shared'
import { dateTime } from '../social/common'
import { freshLabel, useMomentClock } from './freshness'
import { postDistance } from './shared'

const props = defineProps<{ posts: DiscoveryPost[]; active: string }>()
const emit = defineEmits<{ select: [id: string]; close: [] }>()
const clock = useMomentClock()
const placeCount = computed(() => new Set(props.posts.map((p) => p.place?.id)).size)
const title = computed(() => {
  const prefix = placeCount.value === 1 ? '同一地点' : placeCount.value + ' 个地点'
  return prefix + ' · ' + props.posts.length + ' 条动态'
})
function timeLabel(post: DiscoveryPost) {
  if (post.kind === 'question') return dateTime(post.created_at).slice(5, 16)
  return freshLabel(post.published_at, clock.value) || recordTime(post).slice(5, 16)
}
</script>
<template>
  <Modal :model-value="true" :title="title" @update:model-value="emit('close')">
    <div class="group-list">
      <button
        v-for="post in posts"
        :key="post.id"
        type="button"
        :aria-current="post.id === active ? 'true' : undefined"
        @click="emit('select', post.id)"
      >
        <span class="byline">
          <Avatar :user="post.author" :size="23" />
          <b>{{ post.author.display_name }}</b>
          <time>{{ timeLabel(post) }}</time>
          <PostKind :kind="post.kind" />
        </span>
        <span class="picture" v-if="post.media_ids.length">
          <img :src="mediaUrl(post.media_ids[0], true)" loading="lazy" alt="" />
        </span>
        <span class="copy">{{ recordPreview(post, '在这里留下了足迹') }}</span>
        <span class="where">
          <MapPin :size="13" /><span>{{ post.place?.name }}</span>
          <span v-if="post.distance_m != null">{{ postDistance(post.distance_m) }}</span>
          <Check v-if="post.id === active" :size="15" :stroke-width="3" />
        </span>
      </button>
    </div>
  </Modal>
</template>
<style scoped>
.group-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  max-height: 64dvh;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  margin: -6px;
  padding: 3px;
}
button {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  text-align: left;
  padding: 10px 12px;
  gap: 6px 0;
  border-radius: 16px;
  border: 1px solid var(--line);
  transition:
    background-color 0.16s,
    transform 0.16s;
}
button:active {
  transform: scale(0.985);
}
button[aria-current],
button:hover {
  background: var(--soft);
  border-color: #93cfa8;
}
.byline,
.where {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 12px;
  color: var(--muted);
}
.byline {
  grid-column: 1 / -1;
}
.byline b {
  font-size: 13px;
  color: var(--ink);
}
.byline b,
.where span:first-of-type {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.byline time,
.where svg,
.where span + span {
  flex-shrink: 0;
}
.byline :last-child {
  margin-left: auto;
}
.where {
  gap: 4px;
  color: var(--brand);
}
.where svg:last-child {
  margin-left: auto;
}
.picture {
  grid-column: 2;
  grid-row: 2 / 4;
  width: 60px;
  height: 60px;
  margin-left: 12px;
}
.picture img {
  width: 100%;
  height: 100%;
  border-radius: 12px;
  object-fit: cover;
}
.copy {
  font-size: 14px;
  line-height: 1.45;
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
}
.copy,
.where {
  grid-column: 1;
}
</style>
