<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import {
  CalendarClock,
  ChevronRight,
  CircleDot,
  MapPin,
  MessageCircle,
  Soup,
  Users,
  Wifi,
} from 'lucide-vue-next'
import Avatar from '@/components/Avatar.vue'
import FavoriteButton from '@/components/FavoriteButton.vue'
import { mediaUrl } from '@/api/client'
import { useApp } from '@/store'
import { useExpiry } from '../records/expiry'
import type { MatePost } from './mates'
import { modeLabel, peopleText, shortDate, spanLabel, stateLabel, windowLabel } from './mates'
import { postDistance } from '../places/shared'

const props = defineProps<{ entry: MatePost; detail?: boolean }>()
const app = useApp()
const target = computed(() => {
  const { id, version, next_overlap: span } = props.entry
  return {
    path: '/mates/' + id,
    state: { mealMatch: span ? { id, version, start_at: span.start_at, end_at: span.end_at } : null },
  }
})
const source = shallowRef(props.entry.source_record)
watch(
  () => props.entry.source_record,
  (value) => (source.value = value),
)
useExpiry(
  () => (source.value ? [source.value] : []),
  () => (source.value = null),
)
const title = computed(() => props.entry.title || props.entry.body.split('\n')[0].slice(0, 80))
const description = computed(() =>
  props.entry.title ? props.entry.body : props.entry.body.slice(title.value.length).trim(),
)
const schedule = computed(() => {
  const windows = props.entry.windows
  const first = windows[0]
  if (
    first?.kind === 'weekly' &&
    windows.length > 1 &&
    windows.every(
      (item) =>
        item.kind === 'weekly' &&
        item.start_minute === first.start_minute &&
        item.duration_min === first.duration_min &&
        item.timezone === first.timezone &&
        item.valid_from === first.valid_from &&
        item.valid_until === first.valid_until &&
        item.fold === first.fold,
    )
  ) {
    const days = windows
      .map((item) => (item.kind === 'weekly' ? item.iso_weekday : 0))
      .sort()
      .join('')
    const common: Record<string, string> = { '12345': '工作日', '67': '每周末', '1234567': '每天' }
    if (common[days]) return [windowLabel(first, common[days])]
  }
  return windows.map((item) => windowLabel(item))
})
const reasons = computed(() => {
  const plain = [...props.entry.topics, ...props.entry.preferences].map((t) => t.name)
  return (props.entry.match_reasons || []).filter(
    (s) =>
      !plain.includes(s) &&
      !['线上参与', '线下参与', '时间可商量'].includes(s) &&
      !(props.entry.distance_m != null && s.startsWith('相距约')) &&
      !(props.entry.next_overlap && s.startsWith('共同空闲')),
  )
})
</script>

<template>
  <article class="mate-card card" :class="{ detail }">
    <header class="between">
      <RouterLink :to="'/users/' + entry.author.id" class="row by">
        <Avatar :user="entry.author" :size="40" />
        <div>
          <strong>{{ entry.author.display_name }}</strong>
          <div class="small muted">
            {{ shortDate(entry.created_at) }}<span v-if="entry.version > 1"> · 已更新</span>
          </div>
        </div>
      </RouterLink>
      <div class="row status">
        <span v-if="entry.status !== 'open' || entry.can_manage" :class="{ open: entry.status === 'open' }">{{
          entry.meal_type && entry.status === 'open' ? '可约' : stateLabel[entry.status]
        }}</span>
        <FavoriteButton kind="mate" :id="entry.id" />
      </div>
    </header>
    <div class="main">
      <component :is="detail ? 'h1' : 'h2'" class="intent">
        <template v-if="detail">{{ title }}</template>
        <RouterLink v-else :to="target">{{ title }}</RouterLink>
      </component>
      <p v-if="description" class="desc">{{ description }}</p>
      <div class="meta row wrap">
        <span v-if="entry.meal_type" class="mode meal"><Soup :size="16" />{{ entry.meal_type }}</span>
        <span v-else class="mode" :class="{ online: entry.mode === 'online' }"
          ><Wifi v-if="entry.mode === 'online'" :size="15" /><CircleDot v-else :size="15" />{{
            modeLabel[entry.mode]
          }}</span
        >
        <RouterLink v-if="entry.node" :to="'/places/' + entry.node.id"
          ><MapPin :size="15" />{{ entry.node.name
          }}<small v-if="entry.distance_m != null">约{{ postDistance(entry.distance_m) }}</small></RouterLink
        >
        <span v-else-if="entry.meal_type"><MapPin :size="15" />地点可商量</span>
        <span v-if="peopleText(entry)"><Users :size="15" />{{ peopleText(entry) }}</span>
      </div>
      <div v-if="entry.meal_type || schedule.length" class="times">
        <div v-if="entry.next_overlap" class="common-time">
          <CalendarClock :size="16" /><span>可约时段</span
          ><b>{{ spanLabel(entry.next_overlap, app.me?.timezone) }}</b>
        </div>
        <div v-if="!schedule.length"><CalendarClock :size="15" />时间可商量</div>
        <div
          v-for="(item, index) in detail ? schedule : entry.next_overlap ? [] : schedule.slice(0, 1)"
          :key="index"
        >
          <CalendarClock :size="15" />{{ item }}
          <span v-if="!detail && schedule.length > 1">等 {{ schedule.length }} 段</span>
        </div>
      </div>
      <div v-if="entry.topics.length || entry.preferences.length" class="topics row wrap">
        <span v-for="t in entry.topics" :key="t.id"># {{ t.name }}</span>
        <span v-for="t in entry.preferences" :key="'pref-' + t.id" class="preference">{{ t.name }}</span>
      </div>
      <RouterLink v-if="source" class="reference row" :to="'/records/' + source.id">
        <img v-if="source.media_ids?.length" :src="mediaUrl(source.media_ids[0], true)" alt="" />
        <span class="grow">相关足迹 · {{ source.body || entry.node?.name || '查看照片' }}</span>
        <ChevronRight :size="16" />
      </RouterLink>
      <div v-if="detail && entry.expires_at" class="muted small">
        截止时间 {{ shortDate(entry.expires_at) }}
      </div>
    </div>
    <footer v-if="!detail" class="between">
      <span class="hint small">{{
        reasons.join(' · ') || (entry.my_root_id ? '你回应过这条帖子' : '')
      }}</span>
      <RouterLink
        class="answer"
        :class="{ invite: !entry.responder_count && entry.status === 'open' && !entry.can_manage }"
        :to="target"
      >
        <MessageCircle :size="17" />{{
          entry.responder_count
            ? entry.responder_count + ' 人回应'
            : entry.status === 'open' && !entry.can_manage
              ? entry.meal_type
                ? '想一起吃'
                : '我也想参加'
              : '查看帖子'
        }}<ChevronRight :size="16" />
      </RouterLink>
    </footer>
    <slot />
  </article>
</template>

<style scoped>
.mate-card {
  position: relative;
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow-wrap: anywhere;
}
.mate-card:not(.detail) {
  transition:
    border-color 0.18s,
    box-shadow 0.18s;
}
.mate-card:not(.detail):hover,
.mate-card:not(.detail):focus-within {
  border-color: color-mix(in srgb, var(--leaf) 55%, var(--line));
  box-shadow: var(--shadow);
}
.by {
  min-width: 0;
  color: var(--ink);
}
.by strong {
  font-size: 15px;
}
.by .small {
  font-size: 12px;
  margin-top: 2px;
}
.status {
  font-size: 13px;
  color: var(--muted);
  flex-shrink: 0;
}
.open {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--brand);
  font-weight: 600;
}
.open::before {
  content: '';
  width: 7px;
  height: 7px;
  background: var(--leaf);
  border-radius: 50%;
}
.main {
  display: grid;
  flex: 1;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 10px;
  margin-top: 14px;
}
.intent,
.desc {
  margin: 0;
  color: var(--ink);
  white-space: pre-wrap;
  line-height: 1.55;
}
.intent {
  font-family: var(--display);
  font-size: 19px;
  font-weight: 750;
}
.detail .intent {
  font-size: 23px;
}
.intent a {
  color: inherit;
  text-decoration: none;
}
.intent a:after {
  position: absolute;
  content: '';
  inset: 0;
  border-radius: var(--radius);
}
.by,
.status,
.meta a,
.reference,
.answer {
  position: relative;
  z-index: 1;
  text-decoration: none;
}
.desc {
  font-size: 15px;
  line-height: 1.7;
  color: color-mix(in srgb, var(--ink) 75%, var(--muted));
}
.mate-card:not(.detail) .desc {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.meta,
.times {
  font-size: 13px;
  color: var(--muted);
}
.times {
  display: grid;
  gap: 8px;
}
.common-time {
  background: #fff4d5;
  color: #714200;
  padding: 8px 11px;
  border-radius: 13px;
  flex-wrap: wrap;
  font-size: 13px;
  width: fit-content;
  line-height: 1.5;
}
.common-time span {
  font-weight: 600;
  margin-right: 3px;
}
.common-time b {
  font-variant-numeric: tabular-nums;
}
.meta small {
  white-space: nowrap;
  margin-left: 2px;
  color: var(--brand);
  font-weight: 600;
}
.meta > span,
.meta a,
.times > div,
.answer {
  display: flex;
  align-items: center;
  gap: 5px;
}
.meta a {
  color: inherit;
}
.meta a:hover,
.by:hover {
  color: var(--brand);
}
.meta {
  gap: 8px 13px;
}
.mode {
  color: var(--brand-strong);
  background: var(--soft);
  padding: 3px 9px;
  font-weight: 600;
  border-radius: 99px;
}
.mode.meal {
  color: #80400f;
  background: #fff1ca;
  font-weight: 750;
}
.mode.online {
  color: #28598d;
  background: #e9f4ff;
}
.meta svg,
.times svg,
.reference svg {
  flex-shrink: 0;
}
.topics {
  gap: 6px 8px;
}
.topics > span {
  color: var(--brand);
  font-weight: 600;
  font-size: 13px;
}
.topics .preference {
  font-weight: 500;
  border-radius: 9px;
  padding: 3px 8px;
  background: var(--soft);
  color: var(--brand-strong);
}
.reference {
  background: var(--bg);
  color: var(--muted);
  border-radius: 12px;
  padding: 9px;
  font-size: 13px;
  min-width: 0;
}
.reference img {
  width: 40px;
  height: 40px;
  border-radius: 7px;
  object-fit: cover;
}
.reference .grow {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
footer {
  border-top: 1px dashed color-mix(in srgb, var(--leaf) 24%, var(--line));
  padding-top: 10px;
  margin-top: 14px;
  gap: 10px;
}
.answer {
  font-size: 14px;
  font-weight: 600;
  color: var(--brand-strong);
  flex-shrink: 0;
  padding: 8px 10px 8px 14px;
  min-height: 40px;
  border-radius: 99px;
  background: var(--soft);
  transition: background-color 0.18s;
}
.answer.invite {
  background: var(--sun);
  color: var(--ink);
}
.answer:hover {
  color: white;
  background: var(--brand);
}
.hint {
  color: var(--brand);
  line-height: 1.5;
}
@media (max-width: 530px) {
  .main {
    margin-top: 10px;
    gap: 8px;
  }
  footer {
    margin-top: 10px;
    padding-top: 8px;
  }
  .detail .intent {
    font-size: 20px;
  }
  .intent {
    font-size: 18px;
  }
}
</style>
