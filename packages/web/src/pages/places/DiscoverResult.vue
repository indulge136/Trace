<script setup lang="ts">
import { computed } from 'vue'
import { ArrowUpRight, ChevronRight, Compass, MapPin, MessageCircleQuestion } from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import { type PlaceCard, parentNames, placeKind } from './shared'
import FavoriteButton from '@/components/FavoriteButton.vue'
import Avatar from '@/components/Avatar.vue'

const props = defineProps<{ item: PlaceCard; selected: boolean; waiting: boolean }>()
defineEmits<{ activate: [] }>()
const cover = computed(() => props.item.cover)
const photo = computed(() => cover.value?.media_ids[0])
const distance = computed(() => {
  const d = props.item.distance_m
  return d == null ? '' : d < 1000 ? d + ' m' : (d / 1000).toFixed(1) + ' km'
})
</script>

<template>
  <article class="spot" :class="{ selected }" @click="$emit('activate')">
    <button
      v-if="photo"
      class="photo"
      :aria-label="'在地图选中' + item.name"
      :aria-pressed="selected"
      @click.stop="$emit('activate')"
    >
      <img :src="mediaUrl(photo)" :alt="item.name" loading="lazy" />
      <span v-if="item.waiting_count" class="question-label"
        ><MessageCircleQuestion :size="14" />{{ item.waiting_count }} 个问题待答</span
      >
      <span v-if="distance" class="distance">{{ distance }}</span>
    </button>
    <div class="spot-content">
      <div class="row between">
        <button class="spot-name" :aria-pressed="selected" @click.stop="$emit('activate')">
          <MapPin v-if="item.kind === 'place'" :size="19" /><Compass v-else :size="19" />{{ item.name }}
        </button>
        <FavoriteButton kind="place" :id="item.id" />
      </div>
      <div v-if="parentNames(item) || item.description || item.record_count" class="metadata">
        <span>{{ parentNames(item) || item.description || placeKind[item.kind] }}</span>
        <span v-if="item.recent_author_count">近 30 天 {{ item.recent_author_count }} 人分享体验</span>
        <span v-else-if="item.record_count">{{ item.record_count }} 条足迹</span>
      </div>
      <RouterLink
        v-if="(waiting || !cover) && item.question"
        :to="'/questions/' + item.question.id"
        class="question-body"
        ><MessageCircleQuestion :size="17" />{{ item.question.body }}</RouterLink
      >
      <RouterLink v-else-if="cover" :to="'/records/' + cover.id" class="spot-body">
        <p v-if="cover.body">{{ cover.body }}</p>
        <div class="by">
          <Avatar :user="cover.author" :size="23" />{{ cover.author.display_name
          }}<span v-if="cover.topics.length" class="tag">{{ cover.topics[0].name }}</span>
        </div>
      </RouterLink>
      <div class="row between spot-foot">
        <RouterLink :to="'/places/' + item.id"
          >查看{{ placeKind[item.kind] }}<ChevronRight :size="15"
        /></RouterLink>
        <RouterLink v-if="waiting && item.question" :to="'/questions/' + item.question.id"
          >去回答<ArrowUpRight :size="16"
        /></RouterLink>
        <RouterLink v-else :to="{ path: '/mates', query: { node_id: item.id, source_record_id: cover?.id } }"
          >找搭子<ArrowUpRight :size="16"
        /></RouterLink>
      </div>
    </div>
  </article>
</template>

<style scoped>
.spot {
  border: 1px solid var(--line);
  border-radius: 18px;
  background: var(--surface);
  margin-bottom: 16px;
  overflow: hidden;
  transition:
    border-color 0.16s,
    box-shadow 0.16s;
  cursor: pointer;
}
.spot.selected {
  border-color: var(--brand);
  box-shadow:
    0 0 0 1px var(--brand),
    0 5px 16px #1838300f;
}
.spot:not(.selected):hover {
  border-color: var(--brand);
}
.photo,
.spot-name {
  border: 0;
  padding: 0;
  margin: 0;
  text-align: left;
  cursor: pointer;
  background: none;
  color: inherit;
}
.photo {
  position: relative;
  display: block;
  width: 100%;
  aspect-ratio: 2.25;
  overflow: hidden;
  background: var(--bg);
}
.photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.question-label,
.distance {
  position: absolute;
  background: #fffef7f5;
  color: #854524;
  border-radius: 14px;
  display: flex;
  align-items: center;
  gap: 5px;
  left: 13px;
  top: 13px;
  font-size: 12px;
  padding: 6px 10px;
  font-weight: 600;
}
.distance {
  top: auto;
  left: auto;
  bottom: 12px;
  right: 12px;
  background: #102a2399;
  color: white;
}
.spot-content {
  padding: 8px 16px 0;
}
.spot-name {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 700;
  font-size: 18px;
  line-height: 1.4;
  min-height: 40px;
  overflow-wrap: anywhere;
}
.spot-name svg {
  color: var(--brand);
  flex: none;
}
.metadata,
.by,
.spot-foot a,
.question-body {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--muted);
}
.metadata {
  gap: 12px;
  overflow: hidden;
  white-space: nowrap;
  font-size: 12px;
}
.metadata span:first-child {
  overflow: hidden;
  text-overflow: ellipsis;
}
.metadata span + span {
  flex: none;
}
.spot-body {
  display: block;
  padding: 10px 0 12px;
  color: var(--ink);
}
.spot-body p {
  margin: 0 0 10px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  line-height: 1.65;
  overflow-wrap: anywhere;
  font-size: 14px;
  overflow: hidden;
}
.spot-body:hover p,
.spot-foot a:hover {
  color: var(--brand);
}
.by {
  line-height: 1.6;
}
.tag {
  margin-left: auto;
  background: var(--soft);
  color: var(--brand);
  padding: 2px 8px;
  border-radius: 8px;
  font-size: 12px;
  max-width: 54%;
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
}
.spot-foot {
  border-top: 1px solid var(--line);
}
.metadata + .spot-foot {
  margin-top: 12px;
}
.spot-foot a {
  min-height: 42px;
  gap: 2px;
}
.spot-foot a:last-child {
  color: var(--brand);
  font-weight: 600;
}
.question-body {
  align-items: flex-start;
  color: var(--ink);
  font-size: 15px;
  line-height: 1.6;
  margin: 12px 0;
  overflow-wrap: anywhere;
}
.question-body svg {
  flex: none;
  color: var(--accent);
  margin-top: 4px;
}
@media (max-width: 899px) {
  .compact .spot:has(.photo) {
    display: grid;
    grid-template-columns: 30% minmax(0, 1fr);
    margin-bottom: 12px;
  }
  .compact .photo {
    height: 100%;
    aspect-ratio: auto;
  }
  .compact .photo img {
    position: absolute;
    inset: 0;
  }
  .compact .spot-content {
    padding: 4px 10px 0;
    min-width: 0;
  }
  .compact .spot-name {
    font-size: 16px;
    min-width: 0;
  }
  .compact .spot-name svg,
  .compact .by,
  .compact .metadata span + span {
    display: none;
  }
  .compact .spot-body {
    padding: 6px 0 8px;
  }
  .compact .spot-body p {
    margin-bottom: 0;
    font-size: 13px;
  }
  .compact .question-label {
    font-size: 11px;
    left: 4px;
    top: 8px;
    gap: 2px;
    padding: 4px;
  }
}
</style>
