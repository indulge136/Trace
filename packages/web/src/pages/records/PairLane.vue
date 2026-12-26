<script setup lang="ts">
import { computed } from 'vue'
import { Bookmark, Footprints, MapPin, MessageCircle } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { mediaUrl } from '@/api/client'
import { buildTrail, trailThrough, type RoutePoint } from '@/components/footprints'
import Avatar from '@/components/Avatar.vue'
import GeoMap from '@/components/GeoMap.vue'
import { reactionIcon } from '@/components/reactions'
import { reactions } from './shared'
import ReactionBar from './ReactionBar.vue'
import PairTraveler from './PairTraveler.vue'

type SharedMoment = components['schemas']['SharedMoment']
const props = defineProps<{
  user: components['schemas']['Person']
  day: components['schemas']['PairDay']
  index: number
  instant: number
  progress: number
  playing: boolean
  paused: boolean
  reduced: boolean
  own?: boolean
  saving: boolean
}>()
const emit = defineEmits<{
  select: [id: string]
  pause: []
  save: [record: SharedMoment]
  reacted: [id: string, reaction: string | null]
  unavailable: []
}>()

const items = computed(() => props.day.moments.filter((m) => m.author_id === props.user.id))
const route = computed(() => {
  const points = items.value.flatMap((m): RoutePoint[] => {
    if (!m.name || !m.place_id || m.lat == null || m.lon == null) return []
    return [
      {
        ...m,
        name: m.name,
        place_id: m.place_id,
        lat: m.lat,
        lon: m.lon,
        reactions: m.reaction ? [m.reaction] : [],
      },
    ]
  })
  const result = buildTrail({ points, segments: props.day.segments }, 'today')
  if (!props.own) for (const leg of result.legs) leg.color = '#c24b66'
  return result
})
const arrived = computed(() =>
  props.day.moments.slice(0, props.index + 1).filter((m) => m.author_id === props.user.id),
)
const trail = computed(() => trailThrough(route.value, new Set(arrived.value.map((item) => item.id))))
const current = computed(() => arrived.value.at(-1))
// Retain the last entry and its timestamp, even after the location marker goes stale.
const stale = computed(
  () => current.value && props.instant - Date.parse(current.value.occurred_at) > 3 * 3600_000,
)
const nextLeg = computed(() => {
  const next = props.day.moments[props.index + 1]
  if (next?.author_id !== props.user.id) return
  return route.value.legs.find((leg) => leg.to.id === next.id)
})
const incoming = computed(() => (!props.reduced && props.progress > 0 ? nextLeg.value : undefined))
// Start walking once the camera has framed the segment. Smooth the first and
// last few steps without requiring a separate timer in either map.
const playback = computed(() => {
  const t = incoming.value ? Math.max(0, (props.progress - 0.22) / 0.78) : 0
  return {
    leg: incoming.value,
    progress: t * t * (3 - 2 * t),
    running: props.playing,
    reduced: props.reduced,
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
  <section class="lane" :class="{ own }" :aria-label="user.display_name + '的足迹'">
    <header>
      <RouterLink class="person" :to="'/users/' + user.id">
        <Avatar :user="{ ...user, bio: '' }" :size="30" /><strong>{{ user.display_name }}</strong>
      </RouterLink>
      <span>{{ arrived.length }} / {{ items.length }}</span>
    </header>
    <div
      class="lane-map"
      :class="{ waiting: !trail.points.length && !current }"
      @pointerdown.capture="emit('pause')"
      @keydown.capture="emit('pause')"
    >
      <GeoMap
        v-if="trail.points.length"
        :trail="trail"
        :active="stale ? undefined : current?.id"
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
      <div v-else class="map-empty">
        <span><Footprints :size="23" /></span
        >{{
          current
            ? '这条足迹未标记具体位置'
            : items.length
              ? '还没到第一条足迹'
              : own
                ? '这天没有留下足迹'
                : '这天没有分享给我的足迹'
        }}
      </div>
    </div>
    <div class="instant" v-if="current" :key="current.id" @pointerdown="emit('pause')">
      <RouterLink :to="'/records/' + current.id" class="content">
        <img v-if="current.media_id" :src="mediaUrl(current.media_id, true)" alt="查看分享照片" />
        <div class="text">
          <small
            ><span v-if="stale" class="last">上一条</span><time>{{ current.occurred_at.slice(11, 16) }}</time
            ><MapPin v-if="current.name" :size="13" /><span>{{
              current.name || (own ? '未标记位置' : '未分享位置')
            }}</span></small
          >
          <b>{{ current.body || (current.media_id ? '分享了一张照片' : '在这里留了个足迹') }}</b>
        </div>
      </RouterLink>
      <button
        type="button"
        v-if="day.atlas_id && current.shared_in_pair"
        class="save"
        :aria-pressed="current.saved"
        :disabled="saving"
        :aria-label="(current.saved ? '从地图册移除' : '加入共同地图册') + ' · ' + user.display_name"
        @click="emit('save', current)"
      >
        <Bookmark :size="18" :fill="current.saved ? 'currentColor' : 'none'" />{{
          current.saved ? '已收录' : '收录'
        }}
      </button>
    </div>
    <div v-if="current && !own" class="react" @pointerdown="emit('pause')" @focusin="emit('pause')">
      <ReactionBar
        :key="current.id"
        :id="current.id"
        :value="current.reaction"
        compact
        @change="emit('reacted', current.id, $event)"
        @unavailable="emit('unavailable')"
      />
      <RouterLink
        :to="'/records/' + current.id + '#comments'"
        class="comment"
        aria-label="回复文字、图片或语音"
        ><MessageCircle :size="18"
      /></RouterLink>
    </div>
    <div v-if="own && current?.reaction" class="their-reply">
      <component :is="reactionIcon[current.reaction]" :size="16" /><span>{{ day.partner.display_name }}</span
      >回应了你 ·
      {{ reactions[current.reaction] }}
    </div>
  </section>
</template>

<style scoped>
.lane {
  --lane-pale: #ffedf2;
  --lane-ink: #a42d54;
  border-radius: var(--radius);
  border: 1px solid var(--line);
  background: var(--surface);
  box-shadow: var(--shadow);
  min-width: 0;
  overflow: hidden;
}
.lane.own {
  --lane-pale: var(--soft);
  --lane-ink: var(--brand-strong);
}
header,
.person,
.instant,
.content,
small,
.react,
.their-reply {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
header {
  justify-content: space-between;
  background: linear-gradient(100deg, var(--lane-pale), var(--surface));
  padding: 2px 15px;
}
header > span {
  color: var(--lane-ink);
  font-size: 13px;
  flex: none;
}
.person {
  min-height: 44px;
  color: var(--lane-ink);
}
.person strong,
.text span,
.text b {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.lane-map {
  --map-height: clamp(265px, 39vh, 410px);
  height: var(--map-height);
  position: relative;
  isolation: isolate;
  background: var(--bg);
}
.waiting {
  height: calc(var(--map-height) + 126px);
}
.lane:not(.own) .lane-map :deep(.stop-face) {
  --brand: #c24b66;
  --brand-strong: var(--lane-ink);
}
.map-empty {
  height: 100%;
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 7px;
  background:
    radial-gradient(var(--line) 1px, transparent 1px) 0 0 / 16px 16px,
    linear-gradient(155deg, var(--surface), var(--lane-pale));
  color: var(--muted);
  font-size: 14px;
}
.map-empty span {
  display: grid;
  place-items: center;
  width: 47px;
  aspect-ratio: 1;
  border-radius: 50%;
  background: white;
  box-shadow: 0 3px 12px #1235210f;
  color: var(--lane-ink);
}
.instant {
  padding: 9px 12px;
  min-height: 72px;
  animation: next-entry 0.2s ease-out;
}
@keyframes next-entry {
  from {
    transform: translateY(3px);
    opacity: 0.4;
  }
}
.content {
  flex: 1;
  gap: 11px;
}
.last {
  flex: none;
}
.content img {
  width: 51px;
  height: 51px;
  flex: none;
  object-fit: cover;
  border-radius: 13px;
}
.text {
  min-width: 0;
}
small {
  gap: 4px;
  color: var(--muted);
  font-size: 12px;
}
time {
  color: var(--lane-ink);
  font-weight: 750;
  font-variant-numeric: tabular-nums;
  font-size: 14px;
  margin-right: 4px;
}
.text b {
  display: block;
  font-size: 15px;
  font-weight: 600;
}
.save {
  min-height: 44px;
  width: 54px;
  display: grid;
  align-content: center;
  justify-items: center;
  gap: 2px;
  color: var(--muted);
  font-size: 12px;
  border-radius: 13px;
}
.save[aria-pressed='true'],
.save:hover {
  color: var(--brand-strong);
  background: var(--soft);
}
.react,
.their-reply {
  border-top: 1px solid var(--line);
  margin: 0 8px;
  padding-block: 5px;
  gap: 0;
  justify-content: center;
}
.react :deep(.replies) {
  flex: 1;
  gap: 0;
}
.their-reply {
  min-height: 54px;
  color: var(--brand-strong);
  font-size: 13px;
  gap: 6px;
  white-space: nowrap;
}
.their-reply span {
  overflow: hidden;
  text-overflow: ellipsis;
}
.comment {
  width: 44px;
  min-height: 44px;
  display: grid;
  place-items: center;
  border-left: 1px solid var(--line);
  color: var(--brand);
}
@media (max-width: 760px) {
  .lane {
    position: relative;
  }
  header {
    position: absolute;
    top: 6px;
    left: 6px;
    padding-inline: 4px 10px;
    border-radius: 22px;
    background: var(--surface);
    box-shadow: 0 2px 10px #153f311c;
    z-index: 1;
    max-width: 55%;
    gap: 6px;
  }
  .person {
    min-height: 38px;
    gap: 4px;
    font-size: 13px;
  }
  .person :deep(.user-pic) {
    width: 27px !important;
    height: 27px !important;
  }
  header > span {
    font-size: 11px;
    font-variant-numeric: tabular-nums;
  }
  .lane-map {
    --map-height: clamp(158px, 50svh - 224px, 236px);
  }
  .waiting {
    height: calc(var(--map-height) + 115px);
  }
  .own .waiting {
    height: calc(var(--map-height) + 91px);
  }
  .lane-map :deep(.geo-controls) {
    right: 8px;
    top: 7px;
  }
  .instant {
    padding: 6px 9px;
    min-height: 60px;
  }
  /* Keep the second map stationary when the first stop has no reply. */
  .own .instant:last-child {
    min-height: 91px;
  }
  .content img {
    width: 44px;
    height: 44px;
  }
  .text b {
    font-size: 14px;
  }
  .their-reply {
    min-height: 31px;
    padding-block: 3px;
  }
}
@media (max-width: 355px) {
  .react {
    flex-wrap: wrap;
  }
  .react :deep(.replies) {
    flex: 1 0 264px;
  }
  .comment {
    width: 100%;
    border: 0;
    display: flex;
    justify-content: center;
    gap: 5px;
    font-size: 13px;
  }
  .comment::after {
    content: '回复';
  }
}
</style>
