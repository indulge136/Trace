<script setup lang="ts">
import { computed } from 'vue'
import { CalendarClock, ChevronRight, CircleDot, MapPin, MessageCircle, Users, Wifi } from 'lucide-vue-next'
import Avatar from '@/components/Avatar.vue'
import FavoriteButton from '@/components/FavoriteButton.vue'
import { mediaUrl } from '@/api/client'
import type { MatePost } from './mates'
import { modeLabel, peopleText, shortDate, stateLabel, windowLabel } from './mates'

const props = defineProps<{ entry: MatePost; detail?: boolean }>()
const title = computed(() => props.entry.title || props.entry.body.split('\n')[0].slice(0, 80))
const description = computed(() =>
  props.entry.title ? props.entry.body : props.entry.body.slice(title.value.length).trim(),
)
const reasons = computed(() => {
  const plain = [...props.entry.topics, ...props.entry.preferences].map((t) => t.name)
  return (props.entry.match_reasons || []).filter(
    (s) => !plain.includes(s) && !['线上参与', '线下参与'].includes(s),
  )
})
</script>

<template>
  <article class="mate-card card" :class="{ detail }">
    <header class="between">
      <RouterLink :to="'/users/' + entry.author.id" class="row by">
        <Avatar :user="entry.author" :size="36" />
        <div>
          <strong>{{ entry.author.display_name }}</strong>
          <div class="small muted">
            {{ shortDate(entry.created_at) }}<span v-if="entry.version > 1"> · 已更新</span>
          </div>
        </div>
      </RouterLink>
      <div class="row status">
        <span v-if="entry.status !== 'open' || entry.can_manage" :class="{ open: entry.status === 'open' }">{{
          stateLabel[entry.status]
        }}</span>
        <FavoriteButton kind="mate" :id="entry.id" />
      </div>
    </header>
    <div class="main">
      <component :is="detail ? 'h1' : 'h2'" class="intent">
        <template v-if="detail">{{ title }}</template>
        <RouterLink v-else :to="'/mates/' + entry.id">{{ title }}</RouterLink>
      </component>
      <p v-if="description" class="desc">{{ description }}</p>
      <div class="meta row wrap">
        <span
          ><Wifi v-if="entry.mode === 'online'" :size="15" /><CircleDot v-else :size="15" />{{
            modeLabel[entry.mode]
          }}</span
        >
        <RouterLink v-if="entry.node" :to="'/places/' + entry.node.id"
          ><MapPin :size="15" />{{ entry.node.name }}</RouterLink
        >
        <span v-if="peopleText(entry)"><Users :size="15" />{{ peopleText(entry) }}</span>
      </div>
      <div v-if="entry.windows.length" class="times">
        <div v-for="(item, index) in detail ? entry.windows : entry.windows.slice(0, 1)" :key="index">
          <CalendarClock :size="15" />{{ windowLabel(item) }}
          <span v-if="!detail && entry.windows.length > 1">等 {{ entry.windows.length }} 段</span>
        </div>
      </div>
      <div v-if="entry.topics.length || entry.preferences.length" class="topics row wrap">
        <span v-for="t in entry.topics" :key="t.id"># {{ t.name }}</span>
        <span v-for="t in entry.preferences" :key="'pref-' + t.id" class="preference">{{ t.name }}</span>
      </div>
      <RouterLink v-if="entry.source_record" class="reference row" :to="'/records/' + entry.source_record.id">
        <img
          v-if="entry.source_record.media_ids?.length"
          :src="mediaUrl(entry.source_record.media_ids[0], true)"
          alt=""
        />
        <span class="grow">相关足迹 · {{ entry.source_record.body || entry.node?.name || '查看照片' }}</span>
        <ChevronRight :size="16" />
      </RouterLink>
      <div v-if="detail && entry.expires_at" class="muted small">
        招募截止 {{ shortDate(entry.expires_at) }}
      </div>
    </div>
    <footer v-if="!detail" class="between">
      <span class="hint small">{{
        reasons.join(' · ') || (entry.my_root_id ? '你回应过这条帖子' : '')
      }}</span>
      <RouterLink class="answer" :to="'/mates/' + entry.id">
        <MessageCircle :size="17" />{{
          entry.responder_count
            ? entry.responder_count + ' 人回应'
            : entry.status === 'open' && !entry.can_manage
              ? '我也想参加'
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
  overflow-wrap: anywhere;
}
.mate-card:not(.detail) {
  transition:
    border-color 0.18s,
    box-shadow 0.18s;
}
.mate-card:not(.detail):hover,
.mate-card:not(.detail):focus-within {
  border-color: color-mix(in srgb, var(--brand) 35%, var(--line));
  box-shadow: 0 5px 16px #16282008;
}
.by {
  min-width: 0;
  color: var(--ink);
}
.by strong {
  font-size: 14px;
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
.open,
.hint {
  color: var(--brand);
}
.main {
  display: grid;
  gap: 11px;
  margin-top: 16px;
}
.intent,
.desc {
  margin: 0;
  color: var(--ink);
  white-space: pre-wrap;
  line-height: 1.55;
}
.intent {
  font-size: 19px;
  font-weight: 700;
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
  border-radius: 18px;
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
}
.mate-card:not(.detail) .desc {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.meta,
.times {
  font-size: 14px;
  color: var(--muted);
}
.times {
  display: grid;
  gap: 8px;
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
  column-gap: 17px;
}
.meta svg,
.times svg,
.reference svg {
  flex-shrink: 0;
}
.topics {
  gap: 7px;
}
.topics > span {
  padding: 5px 10px;
  color: var(--brand);
  background: var(--soft);
  border-radius: 7px;
  font-size: 13px;
}
.topics .preference {
  background: var(--bg);
  color: var(--muted);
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
  border-top: 1px solid var(--line);
  padding-top: 13px;
  margin-top: 16px;
  gap: 10px;
}
.answer {
  font-size: 14px;
  font-weight: 600;
  color: var(--brand);
  flex-shrink: 0;
}
.hint {
  line-height: 1.5;
}
@media (max-width: 530px) {
  .detail .intent {
    font-size: 20px;
  }
  .intent {
    font-size: 18px;
  }
  .meta,
  .times {
    font-size: 13px;
  }
}
</style>
