<script setup lang="ts">
import { computed } from 'vue'
import { MapPin } from 'lucide-vue-next'
import type { Place } from '@/types'

const props = defineProps<{ place: Place; distance?: number | null; alongRoute?: boolean }>()
const emit = defineEmits<{ locate: [center: [number, number]] }>()
const center = computed<[number, number] | undefined>(() => {
  const { lat, lon } = props.place
  if (lat != null && lon != null && Math.abs(lat) <= 90 && Math.abs(lon) <= 180) return [lat, lon]
})
</script>

<template>
  <span v-if="!place.id" class="v-place"><MapPin :size="15" />地点受限</span>
  <RouterLink v-else-if="!center" class="v-place v-link" :to="'/places/' + place.id">
    <MapPin :size="15" />{{ place.name }}
  </RouterLink>
  <button
    v-else
    type="button"
    class="v-place"
    :aria-label="'在地图上查看' + place.name"
    title="在地图上查看"
    @click="emit('locate', center)"
  >
    <MapPin :size="15" /><span>{{ place.name }}</span>
    <small v-if="distance != null">{{ alongRoute ? '距路线约 ' : '' }}{{ distance }} m</small>
  </button>
</template>

<style scoped>
.v-place {
  width: fit-content;
  max-width: 100%;
  min-width: 0;
  text-align: left;
  overflow-wrap: anywhere;
}
button.v-place {
  min-height: 40px;
  margin: -8px -6px;
  padding: 0 6px;
  border-radius: 9px;
}
button.v-place:is(:hover, :focus-visible, :active) {
  background: var(--soft);
  text-decoration: underline;
}
small {
  white-space: nowrap;
  color: var(--muted);
  font-size: 12px;
  font-weight: 500;
}
@media (max-width: 370px) {
  button.v-place {
    flex-wrap: wrap;
    gap: 2px 5px;
  }
  button.v-place span {
    max-width: calc(100% - 20px);
  }
}
</style>
