<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { ArrowLeftRight, Camera, ChevronRight, GalleryHorizontalEnd } from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import type { Spot } from './journal'
import { dayGap, revisit, type Revisit } from './revisit'

const RevisitCompare = defineAsyncComponent(() => import('./RevisitCompare.vue'))
const props = defineProps<{ places: Spot[]; compact?: boolean; focus?: string; reference?: string }>()
const selected = ref('')
const visits = computed(() => {
  const list: Revisit[] = []
  for (const spot of props.places) {
    if (!props.compact && spot.days < 2) continue
    const item = revisit(spot, props.focus, props.reference)
    if (item && (props.compact || item.earlier.day !== item.later.day)) list.push(item)
  }
  return list.sort((a, b) => dayGap(b.earlier, b.later) - dayGap(a.earlier, a.later))
})
const active = computed(() => visits.value.find((item) => item.place.id === selected.value))
</script>
<template>
  <section v-if="visits.length" class="revisits" :class="{ compact }" aria-label="老地方">
    <h2 v-if="!compact"><GalleryHorizontalEnd :size="19" />老地方<small>和以前的照片对照</small></h2>
    <div class="shelf">
      <button
        v-for="{ place, earlier, later } in visits"
        :key="place.id"
        type="button"
        class="pair"
        :class="{ single: earlier.day === later.day }"
        @click="selected = place.id"
      >
        <span class="pictures" aria-hidden="true">
          <img :src="mediaUrl(earlier.photo, true)" loading="lazy" alt="" />
          <img v-if="earlier.day !== later.day" :src="mediaUrl(later.photo, true)" loading="lazy" alt="" />
        </span>
        <span class="label">
          <b>{{ compact ? '老地方' : place.name }}</b>
          <small v-if="earlier.day !== later.day"
            ><ArrowLeftRight :size="14" />相隔 {{ dayGap(earlier, later) }} 天{{
              compact ? '，滑动看变化' : ''
            }}</small
          >
          <small v-else><Camera :size="14" />下次来，照着这张拍</small>
        </span>
        <ChevronRight v-if="compact" :size="17" />
      </button>
    </div>
    <RevisitCompare v-if="active" :key="active.place.id" :visit="active" @close="selected = ''" />
  </section>
</template>
<style scoped>
.revisits {
  min-width: 0;
}
h2,
small,
.shelf {
  display: flex;
  align-items: center;
}
h2 {
  font-size: 17px;
  gap: 8px;
  margin-bottom: 8px;
}
h2 svg {
  color: var(--brand);
}
h2 small {
  color: var(--muted);
  font-size: 12px;
  font-weight: 500;
}
.shelf {
  gap: 9px;
  overflow-x: auto;
  scroll-snap-type: x proximity;
  padding-bottom: 3px;
  scrollbar-width: thin;
  scrollbar-color: #98c9ad transparent;
}
.pair {
  position: relative;
  isolation: isolate;
  border-radius: 17px;
  overflow: hidden;
  scroll-snap-align: start;
  min-width: 0;
  color: white;
  text-align: left;
}
.revisits:not(.compact) .pair {
  flex: 0 0 min(222px, 66%);
  height: 134px;
  background: #275342;
  display: flex;
  align-items: flex-end;
  padding: 13px;
}
.revisits:not(.compact) .pair:only-child {
  flex-basis: min(100%, 460px);
}
.pictures {
  position: absolute;
  inset: 0;
  overflow: hidden;
  z-index: -1;
}
.pictures img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}
.pair:not(.single) .pictures img {
  position: absolute;
  width: 56%;
  left: 0;
}
.pair:not(.single) .pictures img + img {
  left: auto;
  right: 0;
  clip-path: polygon(21% 0, 100% 0, 100% 100%, 0 100%);
}
.pair:not(.single) .pictures::before {
  content: '';
  position: absolute;
  inset: 0;
  background: #fffefa;
  clip-path: polygon(calc(56% - 1px) 0, calc(56% + 1px) 0, calc(44% + 1px) 100%, calc(44% - 1px) 100%);
  z-index: 1;
}
.revisits:not(.compact) .pictures::after {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 2;
  background: linear-gradient(0deg, #06160dea, transparent 65%);
}
.label {
  min-width: 0;
  flex: 1;
}
b {
  display: block;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 16px;
}
small {
  gap: 5px;
  margin-top: 2px;
  font-size: 12px;
}
.compact .shelf {
  padding: 0;
}
.compact .pair {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 12px 8px 8px;
  width: 100%;
  color: #17543a;
  background: linear-gradient(110deg, #e3f4e8, #f3f8e6);
}
.compact .pictures {
  position: relative;
  flex: none;
  width: 75px;
  height: 49px;
  border-radius: 12px;
}
.compact b {
  font-size: 15px;
}
.compact .single .pictures {
  width: 49px;
}
@media (max-width: 480px) {
  .shelf {
    scrollbar-width: none;
  }
  .pair {
    gap: 8px;
  }
  .compact .pair {
    gap: 8px;
    padding-right: 8px;
  }
  .compact .pictures {
    width: 64px;
  }
}
@media (prefers-reduced-motion: no-preference) and (hover: hover) {
  .pictures {
    transition: scale 0.35s ease;
  }
  .pair:hover .pictures {
    scale: 1.05;
  }
}
</style>
