<script setup lang="ts">
import { computed } from 'vue'
import {
  MapPin,
  LockKeyhole,
  Users,
  Images,
  ArrowUpRight,
  Timer,
  AudioLines,
  Film,
  ChevronRight,
} from 'lucide-vue-next'
import type { DiscoveryPost, Engagement } from '@/types'
import { mediaUrl } from '@/api/client'
import Avatar from './Avatar.vue'
import RecordActions from './RecordActions.vue'
import PostKind from './PostKind.vue'
import { recordTime } from '@/pages/records/shared'
import { postDistance } from '@/pages/places/shared'
import { dateTime } from '@/pages/social/common'
import { countdown, freshLabel, useMomentClock } from '@/pages/places/freshness'

const props = withDefaults(
  defineProps<{ record: DiscoveryPost; compact?: boolean; selected?: boolean; read?: boolean }>(),
  { read: undefined },
)
const clock = useMomentClock()
const emit = defineEmits<{ change: [state: Omit<Engagement, 'comment_count'>] }>()
const relay = computed(() => {
  const info = props.record.kind !== 'question' && props.record.relay
  if (!info || (info.expires_at && Date.parse(info.expires_at) <= clock.value)) return
  return info
})
const recent = computed(() =>
  props.record.kind === 'question' || props.record.visibility !== 'public'
    ? ''
    : freshLabel(props.record.published_at, clock.value),
)
const remaining = computed(() =>
  props.record.kind === 'question' ? '' : countdown(props.record.expires_at, clock.value),
)
const target = computed(
  () => (props.record.kind === 'question' ? '/questions/' : '/records/') + props.record.id,
)
const time = computed(() =>
  props.record.kind === 'question' ? dateTime(props.record.created_at) : recordTime(props.record),
)
const distance = computed(() => postDistance(props.record.distance_m))
</script>
<template>
  <article
    class="card record-card"
    :class="{ compact, selected, illustrated: record.media_ids.length && !!record.body }"
  >
    <header>
      <RouterLink :to="'/users/' + record.author.id" class="author">
        <span class="portrait" :class="{ unread: read === false && recent }"
          ><Avatar :user="record.author" :size="compact ? 28 : 34"
        /></span>
        <b>{{ record.author.display_name }}</b>
      </RouterLink>
      <time :title="time" :class="{ recent: !!recent }">{{
        recent || (compact && record.kind !== 'question' ? time.slice(5, 16) : time)
      }}</time>
      <span v-if="record.kind !== 'question' && record.visibility !== 'public'" class="audience">
        <LockKeyhole v-if="record.visibility === 'private'" :size="13" /><Users v-else :size="13" />
        {{ record.visibility === 'private' ? '仅自己' : '好友' }}
      </span>
      <PostKind :kind="record.kind" />
    </header>
    <RouterLink :to="target" class="summary">
      <span v-if="record.kind !== 'question' && record.voice_ms" class="sound"
        ><AudioLines :size="17" />语音 · {{ Math.ceil(record.voice_ms / 1000) }} 秒</span
      >
      <p v-if="record.body">{{ record.body }}</p>
      <p v-else-if="!record.media_ids.length && (record.kind === 'question' || !record.voice_ms)">
        {{ record.place ? '到过' + record.place.name : '记下此刻' }}
      </p>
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
    <RouterLink
      v-if="relay"
      class="relay-tag"
      :to="{ path: '/relays/' + relay.id, query: { photo: record.id } }"
    >
      <Film :size="14" />街角接力 · {{ relay.photos }} 张<ChevronRight :size="14" />
    </RouterLink>
    <span v-if="remaining" class="countdown"><Timer :size="13" />{{ remaining }}</span>
    <div class="meta" v-if="!compact && record.kind !== 'question'">
      <span v-for="topic in record.topics.slice(0, 3)" :key="topic.name">#{{ topic.name }}</span>
      <span v-if="record.my_reaction && !$slots.actions" class="muted">已回应</span>
      <span v-if="record.recipients?.some((r) => r.reaction)" class="muted">有好友回应</span>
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
      <RecordActions v-else :record="record" @change="emit('change', $event)" />
    </footer>
    <div v-if="$slots.actions" class="record-extras"><slot name="actions" /></div>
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
.portrait {
  position: relative;
  flex: none;
}
.portrait.unread::after {
  content: '';
  position: absolute;
  inset: -1px -2px auto auto;
  border: 2px solid white;
  width: 7px;
  height: 7px;
  background: var(--leaf);
  border-radius: 50%;
}
time.recent {
  color: var(--brand);
}
.sound {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  font-weight: 700;
  color: var(--brand-strong);
  background: var(--soft);
  padding: 4px 10px;
  border-radius: 15px;
  margin-bottom: 4px;
}
.countdown {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  width: fit-content;
  color: #904013;
  background: #fff0dd;
  font-size: 12px;
  font-weight: 650;
  border-radius: 20px;
  padding: 2px 8px;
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
.record-extras,
footer :deep(.engagement) {
  position: relative;
  z-index: 1;
}
.record-extras {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-top: -5px;
  margin-bottom: -3px;
  padding-top: 4px;
  border-top: 1px solid var(--line);
  pointer-events: none;
}
.record-extras :slotted(*) {
  pointer-events: auto;
}
.record-card:has(.record-extras .day-link time) header time:not(.recent) {
  display: none;
}
.record-card:has(.record-extras .day-link time) .author {
  margin-right: auto;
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
.relay-tag {
  position: relative;
  z-index: 1;
  display: inline-flex;
  width: fit-content;
  max-width: calc(100% - var(--offset));
  gap: 4px;
  padding: 4px 6px 4px 9px;
  border-radius: 9px;
  align-items: center;
  background: #fff0ca;
  color: #81451b;
  font-size: 12px;
  font-weight: 750;
  min-height: 29px;
  transition: background 0.2s;
}
.relay-tag:hover {
  background: #ffe4a4;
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
  .illustrated time:not(.recent) {
    display: none;
  }
  .illustrated header:has(time.recent):not(:has(.audience)) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    row-gap: 0;
    line-height: 1.35;
  }
  .illustrated header:has(time.recent) .author {
    position: relative;
    padding-left: 40px;
    max-width: 100%;
  }
  .illustrated header:has(time.recent) .portrait {
    position: absolute;
    top: 0;
    left: 0;
  }
  .illustrated time.recent {
    grid-row: 2;
    margin-left: 40px;
  }
  .illustrated header:has(time.recent) .post-kind {
    grid-column: 2;
    grid-row: 1 / 3;
  }
  .compact.illustrated header:has(time.recent) .author {
    padding-left: 34px;
  }
  .compact.illustrated time.recent {
    margin-left: 34px;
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
