<script setup lang="ts">
import { computed } from 'vue'
import { ChevronRight, Soup } from 'lucide-vue-next'
import { suggestedInterest } from '@/pages/mates/interest'
import type { FeedRecord, Place } from '@/types'

const props = defineProps<{ record?: FeedRecord; place?: Place; records?: FeedRecord[] }>()
const topic = computed(() => suggestedInterest(props.record, props.place, props.records))
const verb = computed(() => {
  if (/^(咖啡|奶茶|果茶|果汁|精酿)$/.test(topic.value)) return '爱喝'
  if (topic.value === '烘焙') return '喜欢'
  return '爱吃'
})
</script>

<template>
  <RouterLink
    v-if="topic"
    class="suggestion"
    :to="{ path: '/mates', query: { q: topic }, state: { suggestedTopic: topic } }"
  >
    <Soup :size="16" aria-hidden="true" />
    <span
      >找同样{{ verb }}<b>{{ topic }}</b
      >的饭搭子</span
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
  min-height: 44px;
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
