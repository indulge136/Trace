<script setup lang="ts">
import { computed } from 'vue'
import { MapPin, LockKeyhole, Users, Images, ArrowUpRight } from 'lucide-vue-next'
import type { DiscoveryPost } from '@/types'
import { mediaUrl } from '@/api/client'
import Avatar from './Avatar.vue'
import RecordActions from './RecordActions.vue'
import PostKind from './PostKind.vue'
import { recordTime } from '@/pages/records/shared'
import { dateTime } from '@/pages/social/common'

const props = defineProps<{ record: DiscoveryPost; compact?: boolean; selected?: boolean }>()
const target = computed(
  () => (props.record.kind === 'question' ? '/questions/' : '/records/') + props.record.id,
)
const time = computed(() =>
  props.record.kind === 'question' ? dateTime(props.record.created_at) : recordTime(props.record),
)
const distance = computed(() => {
  const d = props.record.distance_m
  return d == null ? '' : d < 1000 ? d + ' 米' : (d / 1000).toFixed(1) + ' 公里'
})
</script>
<template>
  <article
    class="card record-card"
    :class="{ compact, selected, illustrated: record.media_ids.length && !!record.body }"
  >
    <header>
      <RouterLink :to="'/users/' + record.author.id" class="author">
        <Avatar :user="record.author" :size="compact ? 28 : 34" />
        <b>{{ record.author.display_name }}</b>
      </RouterLink>
      <time :title="time">{{ compact && record.kind !== 'question' ? time.slice(5, 16) : time }}</time>
      <span v-if="record.kind !== 'question' && record.visibility !== 'public'" class="audience">
        <LockKeyhole v-if="record.visibility === 'private'" :size="13" /><Users v-else :size="13" />
        {{ record.visibility === 'private' ? '仅自己' : '亲友' }}
      </span>
      <PostKind :kind="record.kind" />
    </header>
    <RouterLink :to="target" class="summary">
      <p v-if="record.body">{{ record.body }}</p>
      <div v-if="record.media_ids.length" class="thumbs" :class="{ solo: record.media_ids.length === 1 }">
        <img
          v-for="id in record.media_ids.slice(0, compact ? 1 : 3)"
          :key="id"
          :src="mediaUrl(id, true)"
          loading="lazy"
          alt="帖子照片"
        />
        <span v-if="record.media_ids.length > 1"><Images :size="13" />{{ record.media_ids.length }}</span>
      </div>
    </RouterLink>
    <div class="meta" v-if="!compact && record.kind !== 'question'">
      <span v-for="topic in record.topics.slice(0, 3)" :key="topic.name">#{{ topic.name }}</span>
      <span v-if="record.my_reaction" class="muted">已回应</span>
      <span v-if="record.recipients?.some((r) => r.reaction)" class="muted">有亲友回应</span>
    </div>
    <footer>
      <RouterLink
        v-if="record.place"
        class="location"
        :to="'/places/' + record.place.id"
        :title="record.place.name"
      >
        <MapPin :size="14" /><span>{{ record.place.name }}</span
        ><small v-if="distance">{{ distance }}</small>
      </RouterLink>
      <RouterLink v-if="record.kind === 'question'" :to="target" class="answer"
        >去回答<ArrowUpRight :size="15"
      /></RouterLink>
      <RecordActions v-else :record="record" />
    </footer>
  </article>
</template>
<style scoped>
.record-card {
  --thumb: 0px;
  --offset: 0px;
  display: grid;
  gap: 10px;
  grid-template-columns: minmax(0, 1fr);
  position: relative;
  isolation: isolate;
  overflow-wrap: anywhere;
  padding: 18px 18px 8px;
  transition:
    border-color 0.18s,
    box-shadow 0.18s,
    transform 0.16s;
  cursor: pointer;
}
.record-card:hover {
  border-color: #b1d5bd;
  box-shadow: 0 6px 20px #224d3110;
}
.record-card.selected {
  border-color: var(--leaf);
  box-shadow:
    0 0 0 1px var(--leaf),
    0 5px 18px #26955116;
  background: linear-gradient(110deg, #f1fcf3, white 70%);
}
header,
footer,
.author,
.audience,
.location,
.answer,
.meta,
.thumbs span {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}
.author,
.location,
.answer,
footer :deep(.engagement) {
  position: relative;
  z-index: 1;
}
.author,
.location,
.answer {
  transition: color 0.15s;
}
.author:hover,
.location:hover,
.answer {
  color: var(--brand);
}
.author b,
.location span,
time {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.author {
  font-size: 14px;
}
.audience,
.location,
.location small,
time,
.answer {
  font-size: 12px;
  font-weight: 550;
}
.audience,
.location,
.location small,
time {
  color: var(--muted);
}
.audience,
.location small {
  flex: none;
}
.audience {
  gap: 3px;
}
.location,
.answer {
  gap: 4px;
  min-height: 36px;
}
.location svg {
  color: var(--brand);
  fill: var(--soft);
}
.location small {
  margin-left: 3px;
  color: var(--brand);
  white-space: nowrap;
}
time {
  margin-right: auto;
  font-variant-numeric: tabular-nums;
}
.summary::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: var(--radius);
}
.summary:focus-visible {
  outline: none;
}
.summary:focus-visible::after {
  outline: 3px solid #33aa5da6;
  outline-offset: 2px;
}
.summary p {
  position: relative;
  font-size: 16px;
  display: -webkit-box;
  -webkit-line-clamp: 5;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: 1.65;
  white-space: pre-line;
}
.thumbs {
  display: flex;
  position: relative;
  gap: 7px;
}
p + .thumbs {
  margin-top: 10px;
}
.thumbs img {
  width: 0;
  flex: 1;
  min-width: 0;
  object-fit: cover;
  aspect-ratio: 1;
  border-radius: 15px;
}
.thumbs.solo img {
  aspect-ratio: 2;
  max-height: 300px;
}
.thumbs span {
  position: absolute;
  bottom: 5px;
  right: 5px;
  border-radius: 7px;
  color: white;
  background: #102c26a6;
  padding: 2px 5px;
  gap: 3px;
  font-size: 11px;
}
.meta {
  font-size: 13px;
  color: var(--brand);
  flex-wrap: wrap;
}
.meta:empty {
  display: none;
}
footer > :last-child {
  margin-left: auto;
  flex: none;
}
.compact {
  padding: 14px 14px 4px;
  gap: 7px;
  border-radius: var(--radius);
}
.compact .summary p {
  font-size: 15px;
  line-height: 1.55;
  -webkit-line-clamp: 2;
  white-space: normal;
}
header,
.summary,
.meta {
  margin-right: var(--offset);
}
.compact.illustrated {
  --thumb: 96px;
  --offset: calc(var(--thumb) + 12px);
}
.illustrated .summary {
  min-height: calc(var(--thumb) - 35px);
}
.compact.illustrated .thumbs {
  position: absolute;
  top: 14px;
  right: 14px;
  width: var(--thumb);
  height: var(--thumb);
  margin: 0;
}
.compact time {
  font-size: 12px;
}
.compact .thumbs img {
  height: 100%;
  border-radius: 14px;
}
.compact:not(.illustrated) .thumbs {
  height: 145px;
}
.compact .author {
  font-size: 14px;
  flex-shrink: 0;
  max-width: 56%;
}
@media (max-width: 899px) {
  .record-card {
    gap: 6px;
    padding: 11px 12px 4px;
    border-radius: 18px;
  }
  .record-card:has(.summary:active) {
    transform: scale(0.985);
  }
  .record-card.illustrated {
    --thumb: clamp(72px, 22vw, 94px);
    --offset: calc(var(--thumb) + 10px);
  }
  .record-card.illustrated .thumbs {
    position: absolute;
    top: 11px;
    right: 12px;
    width: var(--thumb);
    height: var(--thumb);
    margin: 0;
  }
  .record-card .thumbs img {
    width: 100%;
    height: 100%;
    border-radius: 13px;
  }
  .thumbs img:not(:first-child) {
    display: none;
  }
  .record-card .summary p {
    font-size: 14px;
    -webkit-line-clamp: 3;
    line-height: 1.55;
    white-space: normal;
  }
  .compact .summary p {
    -webkit-line-clamp: 2;
  }
  header,
  footer {
    gap: 5px;
  }
  .record-card .author {
    font-size: 13px;
    max-width: 52%;
  }
  time {
    font-size: 11px;
  }
  .illustrated .audience {
    margin-left: auto;
  }
  .illustrated header:has(.audience) time {
    display: none;
  }
}
@media (max-width: 375px) {
  .illustrated time {
    display: none;
  }
  .author {
    margin-right: auto;
  }
}
@media (max-width: 349px) {
  .illustrated .audience {
    font-size: 0;
    gap: 0;
  }
}
@media (min-width: 540px) and (max-width: 899px) and (max-height: 520px) {
  .compact.illustrated {
    --thumb: 65px;
  }
  .compact time {
    display: none;
  }
  .compact .author {
    margin-right: auto;
  }
}
</style>
