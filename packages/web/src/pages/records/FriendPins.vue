<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronLeft, ChevronRight, MapPin } from 'lucide-vue-next'
import type { FeedRecord } from '@/types'
import { mediaUrl } from '@/api/client'
import GeoMap from '@/components/GeoMap.vue'
import { recordPreview } from './shared'

const props = defineProps<{ items: FeedRecord[]; active: string }>()
const emit = defineEmits<{ select: [id: string] }>()
const index = computed(() =>
  Math.max(
    0,
    props.items.findIndex((item) => item.id === props.active),
  ),
)
const frame = ref(0)
// Preserve manual zoom during background refresh. Reframe when the shared locations change.
watch(
  () => props.items.map((item) => item.place?.id).join(','),
  () => {
    frame.value++
  },
)
const points = computed(() =>
  props.items.map((item) => {
    const avatar = item.author.avatar_id
    return {
      id: item.id,
      name: item.place!.name,
      placeId: item.place!.id,
      lat: item.place!.lat,
      lon: item.place!.lon,
      author: item.author,
      kind: item.kind,
      photo: avatar ? mediaUrl(avatar, true) : undefined,
      body: item.occurred_at.slice(5, 16).replace('T', ' ') + ' · ' + recordPreview(item, '在这里留下了足迹'),
    }
  }),
)
function move(step: number) {
  const next = props.items[(index.value + step + props.items.length) % props.items.length]
  emit('select', next.id)
}
</script>

<template>
  <section class="friend-pins card" aria-label="好友分享地图">
    <header>
      <div class="map-label"><MapPin :size="17" />每位好友最近分享的地点</div>
      <div v-if="items.length > 1" class="pager">
        <button type="button" aria-label="上一位好友" @click="move(-1)"><ChevronLeft :size="18" /></button>
        <span aria-live="polite">{{ index + 1 }} / {{ items.length }}</span>
        <button type="button" aria-label="下一位好友" @click="move(1)"><ChevronRight :size="18" /></button>
      </div>
    </header>
    <GeoMap
      :points="points"
      :active="active"
      follow-active
      limit-pins
      :frame="frame"
      :entrance="1"
      @select="emit('select', $event)"
    />
  </section>
</template>
<style scoped>
.friend-pins {
  padding: 0;
  overflow: hidden;
}
header,
.map-label,
.pager,
button {
  display: flex;
  align-items: center;
}
header {
  justify-content: space-between;
  padding: 0 6px 0 15px;
  min-height: 46px;
  gap: 4px;
}
.map-label {
  font-size: 14px;
  gap: 5px;
  font-weight: 700;
}
.map-label svg {
  color: var(--brand);
}
.pager {
  font-size: 13px;
  white-space: nowrap;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
button {
  height: 44px;
  width: 42px;
  justify-content: center;
  color: var(--brand);
}
button:active {
  transform: scale(0.92);
}
.friend-pins :deep(.geo-canvas) {
  height: clamp(242px, 36svh, 382px);
  isolation: isolate;
}
@media (max-width: 360px) {
  .map-label {
    font-size: 13px;
  }
  .map-label svg {
    display: none;
  }
  button {
    width: 38px;
  }
  header {
    padding-left: 10px;
  }
}
</style>
