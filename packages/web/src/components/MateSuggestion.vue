<script setup lang="ts">
import { computed } from 'vue'
import { ChevronRight, UsersRound } from 'lucide-vue-next'
import { suggestedInterest } from '@/pages/mates/interest'
import type { FeedRecord, Place } from '@/types'

const props = defineProps<{ record?: FeedRecord; place?: Place; records?: FeedRecord[] }>()
const topic = computed(() => suggestedInterest(props.record, props.place, props.records))
</script>

<template>
  <RouterLink
    v-if="topic"
    class="suggestion"
    :to="{ path: '/mates', query: { q: topic }, state: { suggestedTopic: topic } }"
  >
    <UsersRound :size="16" aria-hidden="true" />
    <span
      >去找同样对<b>{{ topic }}</b
      >感兴趣的搭子</span
    >
    <ChevronRight :size="15" aria-hidden="true" />
  </RouterLink>
</template>

<style scoped>
.suggestion {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  justify-self: start;
  min-height: 38px;
  min-width: 0;
  font-size: 13px;
  color: var(--muted);
  overflow-wrap: anywhere;
  transition: color 150ms ease;
}
.suggestion b {
  color: var(--brand);
  font-weight: 700;
  margin-inline: 0.16em;
}
.suggestion svg:first-child {
  color: var(--brand);
}
.suggestion svg {
  flex: none;
  transition: transform 150ms ease;
}
.suggestion:hover,
.suggestion:focus-visible {
  color: var(--brand);
}
.suggestion:is(:hover, :focus-visible) svg:last-child {
  transform: translateX(3px);
}
</style>
