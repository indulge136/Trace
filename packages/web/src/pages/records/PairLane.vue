<script setup lang="ts">
import { computed } from 'vue'
import { Bookmark, Footprints, MapPin, MessageCircle } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { mediaUrl } from '@/api/client'
import { buildTrail, type RoutePoint } from '@/components/footprints'
import Avatar from '@/components/Avatar.vue'
import GeoMap from '@/components/GeoMap.vue'
import { reactionIcon } from '@/components/reactions'
import { reactions } from './shared'
import ReactionBar from './ReactionBar.vue'

type SharedMoment = components['schemas']['SharedMoment']
const props = defineProps<{
  user: components['schemas']['Person']
  day: components['schemas']['PairDay']
  index: number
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

// Draw the day's shared stops once. Moving the playhead changes only the selected pin,
// so either map can keep the scale chosen by its viewer.
const items = computed(() => props.day.moments.filter((m) => m.author_id === props.user.id))
const trail = computed(() => {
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
const current = computed(() => {
  const clock = props.day.moments[props.index]
  if (!clock) return
  const time = Date.parse(clock.occurred_at)
  const last = props.day.moments
    .slice(0, props.index + 1)
    .reverse()
    .find((m) => m.author_id === props.user.id)
  // A morning post should not imply the person stayed there all afternoon.
  if (last && time - Date.parse(last.occurred_at) <= 3 * 3600_000) return last
})
</script>

<template>
  <section class="lane" :class="{ own }" :aria-label="user.display_name + '的分享'">
    <header>
      <RouterLink class="person" :to="'/users/' + user.id">
        <Avatar :user="{ ...user, bio: '' }" :size="30" /><strong>{{ user.display_name }}</strong>
      </RouterLink>
      <span>{{ items.length }} 条分享</span>
    </header>
    <div class="lane-map">
      <GeoMap
        v-if="trail.points.length"
        :trail="trail"
        :active="current?.id"
        :frame="0"
        follow-active
        @select="emit('select', $event)"
      />
      <div v-else class="map-empty">
        <Footprints :size="25" />{{ items.length ? '当天未分享具体位置' : '当天还没有分享' }}
      </div>
    </div>
    <div class="instant" v-if="current" :key="current.id">
      <RouterLink :to="'/records/' + current.id" class="content">
        <img v-if="current.media_id" :src="mediaUrl(current.media_id, true)" alt="查看分享照片" />
        <div class="text">
          <small
            ><time>{{ current.occurred_at.slice(11, 16) }}</time
            ><MapPin v-if="current.name" :size="13" /><span>{{ current.name || '未分享位置' }}</span></small
          >
          <b>{{ current.body || (current.media_id ? '分享了一张照片' : '在这里留了个足迹') }}</b>
        </div>
      </RouterLink>
      <button
        type="button"
        v-if="day.atlas_id"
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
    <div class="instant vacant" v-else>这段时间暂无分享</div>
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
.vacant,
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
  height: clamp(265px, 39vh, 410px);
  position: relative;
  isolation: isolate;
  background: var(--bg);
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
  background: radial-gradient(var(--line) 1px, transparent 1px) 0 0 / 16px 16px;
  color: var(--muted);
  font-size: 14px;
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
.vacant {
  color: var(--muted);
  font-size: 13px;
  justify-content: center;
}
.content {
  flex: 1;
  gap: 11px;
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
    max-width: 42%;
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
    display: none;
  }
  .lane-map {
    height: clamp(166px, 50svh - 224px, 236px);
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
  .lane:not(.own) .instant.vacant {
    min-height: 115px;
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
