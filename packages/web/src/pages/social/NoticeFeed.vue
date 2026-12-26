<script setup lang="ts">
import { computed } from 'vue'
import { Bell, ChevronDown, ChevronRight } from 'lucide-vue-next'
import Avatar from '@/components/Avatar.vue'
import type { User } from '@/types'
import { notificationKinds } from './common'

export interface Notice {
  id: string
  actor: User | null
  kind: string
  target_id: string
  text: string
  path: string
  subject?: string
  created_at: string
  read_at?: string
}
const props = defineProps<{ items: Notice[]; busy: boolean }>()
const emit = defineEmits<{ open: [rows: Notice[]] }>()
const time = new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const day = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric' })

function heading(value: Date) {
  const today = new Date()
  if (value.toDateString() === today.toDateString()) return '今天'
  const year = today.getFullYear()
  today.setDate(today.getDate() - 1)
  if (value.toDateString() === today.toDateString()) return '昨天'
  return (value.getFullYear() === year ? '' : value.getFullYear() + '年') + day.format(value)
}

// Only coalesce events with exactly the same destination, including the comment anchor.
// Separate unrelated requests that happen to link to the same inbox screen.
const days = computed(() => {
  const groups = new Map<string, Map<string, Notice[]>>()
  for (const item of props.items) {
    const label = heading(new Date(item.created_at))
    const targets = groups.get(label) ?? new Map<string, Notice[]>()
    const key = ['friend', 'contact', 'visit_admin'].includes(item.kind)
      ? item.kind + item.target_id
      : item.path
    const group = targets.get(key) ?? []
    group.push(item)
    targets.set(key, group)
    groups.set(label, targets)
  }
  return Array.from(groups, ([label, targets]) => ({
    label,
    entries: Array.from(targets, ([key, rows]) => ({
      key,
      rows,
      latest: rows[0],
      unread: rows.filter((item) => !item.read_at).length,
    })),
  }))
})
</script>

<template>
  <section v-for="section in days" :key="section.label" class="notice-day" :aria-label="section.label">
    <h2>{{ section.label }}</h2>
    <div class="soc-card feed">
      <article
        v-for="{ key, rows, latest, unread } in section.entries"
        :key="key"
        class="event"
        :class="{ unread }"
      >
        <button type="button" class="event-link" :disabled="busy" @click="emit('open', rows)">
          <span class="sender">
            <Avatar v-if="latest.actor" :user="latest.actor" :size="44" />
            <Bell v-else class="system" :size="44" />
            <span v-if="unread" class="dot" role="img" :aria-label="unread + ' 条未读'" />
          </span>
          <span class="message">
            <span class="from">
              <b class="soc-ell">{{ latest.actor?.display_name || '系统通知' }}</b>
              <span v-if="notificationKinds[latest.kind]" class="kind">{{
                notificationKinds[latest.kind]
              }}</span>
              <time :datetime="latest.created_at">{{ time.format(new Date(latest.created_at)) }}</time>
            </span>
            <span v-if="latest.subject" class="subject">{{ latest.subject }}</span>
            <span class="update">{{ latest.text }}<ChevronRight :size="14" /></span>
          </span>
        </button>
        <details v-if="rows.length > 1" class="history">
          <summary>
            <span v-if="unread === rows.length">{{ unread }} 条未读</span>
            <span v-else>共 {{ rows.length }} 条{{ unread ? ' · ' + unread + ' 条未读' : '' }}</span
            ><ChevronDown :size="14" />
          </summary>
          <ol>
            <li v-for="row in rows" :key="row.id" :class="{ pending: !row.read_at }">
              <time :datetime="row.created_at">{{ time.format(new Date(row.created_at)) }}</time>
              <span
                ><b v-if="row.actor?.id !== latest.actor?.id"
                  >{{ row.actor?.display_name || '系统通知' }} · </b
                >{{ row.text }}</span
              >
            </li>
          </ol>
        </details>
      </article>
    </div>
  </section>
</template>
<style scoped>
.notice-day h2 {
  font-size: 14px;
  padding: 0 4px 7px;
  color: var(--muted);
  font-weight: 650;
}
.feed {
  padding: 0 16px;
  overflow: hidden;
}
.event {
  position: relative;
  padding: 14px 0;
  --indent: 56px;
}
.event + .event {
  border-top: 1px solid var(--line);
}
.event-link {
  display: flex;
  align-items: flex-start;
  width: 100%;
  text-align: left;
  gap: 12px;
}
.sender {
  position: relative;
  display: flex;
  flex: none;
}
.system {
  border-radius: 50%;
  padding: 11px;
  background: var(--soft);
  color: var(--brand);
}
.dot {
  position: absolute;
  right: -1px;
  top: -1px;
  width: 13px;
  height: 13px;
  border: 2px solid var(--surface);
  border-radius: 50%;
  background: var(--accent);
}
.message {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 4px;
}
.from,
.update,
.history summary,
.history li {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}
.from b {
  font-size: 14px;
}
.from time {
  margin-left: auto;
}
time {
  font-size: 12px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  flex: none;
}
.kind {
  background: var(--bg);
  color: var(--muted);
  font-size: 11px;
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 6px;
  white-space: nowrap;
}
.unread .kind {
  color: var(--brand-strong);
  background: var(--soft);
}
.subject {
  font-size: 15px;
  line-height: 1.45;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  overflow-wrap: anywhere;
  font-weight: 600;
}
.update {
  color: var(--muted);
  font-size: 13px;
  justify-content: space-between;
}
.update svg {
  flex: none;
}
.unread .message:not(:has(.subject)) .update {
  color: var(--ink);
}
.event-link:hover .update,
.event-link:focus-visible .update {
  color: var(--brand);
}
.history {
  margin-left: var(--indent);
  margin-top: 2px;
  margin-bottom: -8px;
}
.history summary {
  list-style: none;
  width: fit-content;
  color: var(--brand);
  min-height: 36px;
  font-size: 13px;
  cursor: pointer;
  gap: 3px;
}
.history summary::-webkit-details-marker {
  display: none;
}
.history svg {
  transition: transform 0.2s;
}
.history[open] svg {
  transform: rotate(180deg);
}
.history ol {
  margin: 0 0 8px;
  padding: 10px 12px 10px 20px;
  list-style: none;
  border-radius: 13px;
  background: var(--bg);
  animation: slide-in 0.2s ease-out;
}
.history li {
  position: relative;
  gap: 10px;
  align-items: baseline;
  font-size: 13px;
  color: var(--muted);
  overflow-wrap: anywhere;
}
.history li::before {
  position: absolute;
  content: '';
  width: 6px;
  height: 6px;
  background: #99a99e;
  border-radius: 50%;
  top: 0.55em;
  left: -11px;
}
.history li.pending::before {
  background: var(--leaf);
}
.history li + li {
  margin-top: 9px;
}
.history li.pending {
  color: var(--ink);
}
@keyframes slide-in {
  from {
    opacity: 0.4;
    transform: translateY(-5px);
  }
}
@media (max-width: 365px) {
  .feed {
    padding: 0 11px;
  }
  .event {
    --indent: 52px;
  }
  .event-link {
    gap: 8px;
  }
  .from {
    gap: 4px;
  }
  .kind {
    padding-inline: 4px;
  }
  .history ol {
    margin-left: calc(-1 * var(--indent));
  }
}
</style>
