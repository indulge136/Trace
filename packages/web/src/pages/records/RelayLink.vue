<script setup lang="ts">
import { ChevronRight, Film } from 'lucide-vue-next'
import type { RelayBadge } from '@/types'
import { useMomentClock } from '../places/freshness'

defineProps<{ relay: RelayBadge; photo?: string }>()
const clock = useMomentClock()
</script>

<template>
  <RouterLink
    v-if="!relay.expires_at || Date.parse(relay.expires_at) > clock"
    class="row relay-link"
    :to="{ path: '/relays/' + relay.id, query: { photo } }"
  >
    <span class="icon"><Film :size="21" /></span>
    <span class="grow">
      <small>街角接力 · {{ relay.contributors }} 人 · {{ relay.photos }} 张</small>
      <strong>{{ relay.prompt }}</strong>
    </span>
    <ChevronRight :size="18" />
  </RouterLink>
</template>

<style scoped>
.relay-link {
  border-radius: 15px;
  padding: 12px;
  background: linear-gradient(105deg, #ffefbe, #fff8e5);
  color: #794516;
  text-align: left;
  transition: transform 0.18s;
}
.relay-link:active {
  transform: scale(0.985);
}
.icon {
  display: grid;
  place-items: center;
  width: 39px;
  height: 39px;
  border-radius: 12px;
  color: #6b3a12;
  background: #ffda65;
  transform: rotate(-7deg);
}
small,
strong {
  display: block;
}
small {
  font-size: 12px;
  font-weight: 650;
}
strong {
  color: #432b16;
  font-size: 15px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
