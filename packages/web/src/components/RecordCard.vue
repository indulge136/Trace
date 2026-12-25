<script setup lang="ts">
import type { FeedRecord } from '@/types'
import { mediaUrl } from '@/api/client'
import { MapPin, LockKeyhole, Users, Images } from 'lucide-vue-next'
import Avatar from './Avatar.vue'
import FavoriteButton from './FavoriteButton.vue'
import { computed } from 'vue'
import { recordTime } from '@/pages/records/shared'
const props = defineProps<{ record: FeedRecord }>()
const target = computed(() => '/records/' + props.record.id)
</script>
<template>
  <article class="card record-card">
    <header class="between">
      <RouterLink :to="'/users/' + record.author.id" class="row"
        ><Avatar :user="record.author" :size="35" /><span class="identity"
          ><b>{{ record.author.display_name }}</b
          ><small>{{ recordTime(record) }}</small></span
        ></RouterLink
      >
      <FavoriteButton v-if="record.visibility === 'public'" kind="record" :id="record.id" />
      <span v-else class="pill"
        ><LockKeyhole v-if="record.visibility === 'private'" :size="13" /><Users v-else :size="13" />{{
          record.visibility === 'private' ? '仅自己' : '亲友'
        }}</span
      >
    </header>
    <RouterLink :to="target" class="summary">
      <p v-if="record.body">{{ record.body }}</p>
      <div v-if="record.media_ids.length" class="thumbs" :class="{ solo: record.media_ids.length === 1 }">
        <img
          v-for="id in record.media_ids.slice(0, 3)"
          :key="id"
          :src="mediaUrl(id, true)"
          loading="lazy"
          alt="足迹照片"
        />
        <span v-if="record.media_ids.length > 3"><Images :size="14" /> {{ record.media_ids.length }}</span>
      </div>
      <div class="row wrap small meta">
        <span v-if="record.place"><MapPin :size="15" /> {{ record.place.name }}</span>
        <span v-for="topic in record.topics.slice(0, 3)" :key="topic.name">#{{ topic.name }}</span>
        <span v-if="record.my_reaction" class="muted">已回应</span>
        <span v-if="record.recipients?.some((r) => r.reaction)" class="muted">有亲友回应</span>
      </div>
    </RouterLink>
  </article>
</template>
<style scoped>
.record-card {
  display: grid;
  gap: 12px;
  transition: border-color 0.15s;
  overflow-wrap: anywhere;
}
.record-card:hover {
  border-color: #abcbbf;
}
.summary {
  display: grid;
  gap: 12px;
  min-width: 0;
}
.identity {
  line-height: 1.36;
  font-size: 14px;
}
.identity small {
  display: block;
  color: var(--muted);
  font-size: 12px;
  margin-top: 3px;
}
.thumbs {
  display: flex;
  gap: 6px;
  position: relative;
}
.thumbs img {
  width: 0;
  flex: 1;
  object-fit: cover;
  aspect-ratio: 1;
  min-width: 0;
  border-radius: 12px;
}
.thumbs.solo img {
  aspect-ratio: 1.9;
  max-height: 350px;
}
.thumbs span {
  position: absolute;
  right: 7px;
  bottom: 6px;
  background: #112b26a0;
  padding: 3px 8px;
  color: white;
  border-radius: 8px;
  font-size: 13px;
}
.meta {
  color: var(--brand);
}
.meta:empty {
  display: none;
}
.summary p {
  white-space: pre-line;
  font-size: 16px;
  display: -webkit-box;
  -webkit-line-clamp: 5;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
