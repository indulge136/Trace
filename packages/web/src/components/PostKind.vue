<script setup lang="ts">
import { Footprints, Utensils, MessageCircleQuestion } from 'lucide-vue-next'
import type { DiscoveryPost } from '@/types'
defineProps<{ kind: DiscoveryPost['kind'] }>()
const labels = { review: '探店', note: '足迹', question: '待回答' }
const icons = { review: Utensils, note: Footprints, question: MessageCircleQuestion }
</script>
<template>
  <span class="post-kind" :class="kind"><component :is="icons[kind]" :size="13" />{{ labels[kind] }}</span>
</template>
<style scoped>
.post-kind {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: none;
  border-radius: 20px;
  font-size: 12px;
  font-weight: 650;
  padding: 2px 7px;
  line-height: 1.48;
  white-space: nowrap;
}
.note {
  color: var(--brand);
  background: var(--soft);
}
.review {
  color: #a14419;
  background: #ffecdc;
}
.question {
  color: #6053a3;
  background: #eeebff;
}
</style>
