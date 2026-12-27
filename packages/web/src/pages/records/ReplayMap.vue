<script setup lang="ts">
import { computed } from 'vue'
import type { Leg, Trail } from '@/components/footprints'
import GeoMap from '@/components/GeoMap.vue'
import PairTraveler from './PairTraveler.vue'

const props = defineProps<{
  trail: Trail
  active?: string
  nextLeg?: Leg
  progress: number
  playing: boolean
  paused: boolean
  reduced: boolean
  overview: boolean
  own?: boolean
}>()
const emit = defineEmits<{ select: [id: string] }>()
const current = computed(() => props.trail.points.find((point) => point.id === props.active))
const incoming = computed(() => (!props.reduced && props.progress > 0 ? props.nextLeg : undefined))
// Start walking once the camera has framed the segment. Smooth the first and
// last few steps without requiring a separate timer in either map.
const playback = computed(() => {
  const t = incoming.value ? Math.max(0, (props.progress - 0.22) / 0.78) : 0
  return {
    leg: incoming.value,
    progress: t * t * (3 - 2 * t),
    running: props.playing,
    reduced: props.reduced,
    overview: props.overview,
  }
})
const pose = computed(() => {
  if (incoming.value) return 'walking'
  const text = [current.value?.body, current.value?.name].join(' ')
  if (
    /吃|饭|餐|面包|甜品|奶茶|小笼包|可颂|咖啡|过早|火锅|烤肉|夜宵|食堂|汉堡|烧烤|小吃|粥|蛋糕|饮品|料理/.test(
      text,
    )
  )
    return 'eating'
  if (/休息|午睡|睡觉|打盹|午休|躺|宿舍|回家|酒店|书房|图书馆|书店|看书|书签/.test(text)) return 'resting'
  if (/玩|球|游乐|桌游|游戏|公园|广场|拍照|相机|展览|音乐|演出|唱歌|电影|聚会|夜景|日落|晚霞|江滩/.test(text))
    return 'playing'
  return 'standing'
})
</script>

<template>
  <GeoMap
    :trail="trail"
    :active="active"
    :playback="playback"
    :frame="0"
    instant-zoom
    @select="emit('select', $event)"
  >
    <template #traveler>
      <PairTraveler
        :pose="pose"
        :own="own"
        :paused="paused"
        :left="!!incoming && incoming.from.lon > incoming.to.lon"
      />
    </template>
  </GeoMap>
</template>
