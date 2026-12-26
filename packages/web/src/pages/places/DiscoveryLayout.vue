<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import {
  ChevronDown,
  Clock3,
  Flame,
  LocateFixed,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Store,
} from 'lucide-vue-next'
import { useApp } from '@/store'

const props = defineProps<{
  mode: 'hot' | 'nearby' | 'latest' | 'visits' | 'posted' | 'taken'
  placeId?: string
  positionLabel: string
  hasFilters: boolean
  pending: boolean
  busy: boolean
  locating: boolean
  hideLocation?: boolean
  strolling?: boolean
  personal?: boolean
}>()
const emit = defineEmits<{
  sort: [mode: string]
  pick: []
  filter: []
  locate: []
  search: []
  add: []
}>()
const expanded = defineModel<boolean>('expanded', { required: true })
const app = useApp()
const router = useRouter()
const tabs = computed(() => [
  { id: 'hot', icon: Flame, label: '热门' },
  { id: 'nearby', icon: LocateFixed, label: '附近' },
  { id: 'latest', icon: Clock3, label: '最新' },
  ...(app.config.visits_enabled || props.mode === 'visits'
    ? [{ id: 'visits', icon: Store, label: '帮我看看' }]
    : []),
])
function switchMode(id: string) {
  if (props.personal) return emit('sort', id)
  if (id === props.mode) {
    if (id !== 'visits') emit('sort', id)
    return
  }
  expanded.value = false
  if (id === 'visits') router.push({ path: '/visits', query: { place_id: props.placeId || undefined } })
  else if (props.mode === 'visits')
    router.replace({
      path: '/home/discover',
      query: { sort: id, node_id: id === 'nearby' ? undefined : props.placeId || undefined },
    })
  else emit('sort', id)
}
let startY = 0
function finishSwipe(e: TouchEvent) {
  const delta = startY - e.changedTouches[0].clientY
  if (Math.abs(delta) > 26) {
    if (e.cancelable) e.preventDefault()
    expanded.value = delta > 0
  }
}
</script>

<template>
  <section class="discover" :class="{ 'is-expanded': expanded && !strolling, 'is-strolling': strolling }">
    <header v-if="strolling" class="walk-heading"><slot name="walk-heading" /></header>
    <header v-else class="discover-controls">
      <div class="search-row">
        <slot name="search">
          <RouterLink to="/search" class="search-link" aria-label="搜索地点、足迹、问答与饭搭子">
            <Search :size="19" /><span>搜索地点、足迹、问答…</span>
          </RouterLink>
        </slot>
        <button class="choose-area" :title="positionLabel" @click="emit('pick')">
          <MapPin :size="17" /><span>{{ positionLabel }}</span
          ><ChevronDown :size="14" />
        </button>
      </div>
      <div class="row between discover-switches">
        <div v-if="personal" class="row modes" aria-label="我的互助">
          <strong>我的互助</strong>
          <button
            v-for="(label, id) in { posted: '发布', taken: '接单' }"
            :key="id"
            :aria-pressed="mode === id"
            :class="{ current: mode === id }"
            @click="switchMode(id)"
          >
            {{ label }}
          </button>
        </div>
        <div v-else class="row modes" aria-label="浏览内容">
          <button
            v-for="tab in tabs"
            :key="tab.id"
            :class="{ current: mode === tab.id }"
            :aria-pressed="mode === tab.id"
            @click="switchMode(tab.id)"
          >
            <component :is="tab.icon" :size="16" />{{ tab.label }}
          </button>
        </div>
        <button class="filter" :class="{ on: hasFilters }" @click="emit('filter')">
          <SlidersHorizontal :size="16" />筛选
        </button>
      </div>
      <slot name="chips" />
    </header>
    <div class="map-panel">
      <slot name="map" />
      <button v-if="pending && !strolling" class="map-query" :disabled="busy" @click="emit('search')">
        <RefreshCw :size="15" />搜索此区域
      </button>
      <div class="map-tools" v-if="!hideLocation && !strolling">
        <button aria-label="定位到我" title="定位到我" :disabled="locating" @click="emit('locate')">
          <LocateFixed :size="22" />
        </button>
        <button v-if="mode !== 'visits'" aria-label="补录地点" title="补录地点" @click="emit('add')">
          <Plus :size="23" />
        </button>
      </div>
    </div>
    <div class="sheet">
      <button
        v-if="!strolling"
        class="drag"
        :aria-expanded="expanded"
        :aria-label="expanded ? '收起帖子' : '展开帖子'"
        @touchstart="startY = $event.touches[0].clientY"
        @touchend="finishSwipe"
        @click="expanded = !expanded"
      >
        <span class="handle"></span>
      </button>

      <slot />
    </div>
  </section>
</template>
<style scoped>
.discover {
  display: grid;
  grid-template-columns: clamp(376px, 32vw, 464px) minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr);
  height: 100dvh;
  isolation: isolate;
  background: var(--surface);
  overflow: hidden;
}
.discover-controls {
  position: relative;
  z-index: 2;
  container-type: inline-size;
  grid-column: 1;
  grid-row: 1;
  padding: 22px 20px 0;
  border-bottom: 1px solid var(--line);
  background: var(--surface);
}
.walk-heading {
  grid-area: 1 / 1;
  background: var(--surface);
}
.is-strolling .sheet {
  background: var(--surface);
  border-radius: 0;
  overflow: auto;
  overscroll-behavior: contain;
}
@media (max-width: 899px) and (min-height: 521px), (max-width: 539px) {
  .discover.is-strolling {
    grid-template-rows: auto minmax(120px, 1fr) minmax(0, 62%);
  }
}
.search-row,
.search-link,
.choose-area,
.filter,
.map-query,
.map-tools button {
  display: flex;
  align-items: center;
  gap: 8px;
}
.search-row {
  gap: 12px;
}
.search-link {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  padding: 0 14px;
  height: 46px;
  font-size: 14px;
  color: var(--muted);
  background: var(--bg);
  border: 1px solid var(--line);
  border-radius: 26px;
  transition:
    background 0.18s,
    border-color 0.18s;
}
.search-link:hover {
  border-color: var(--leaf);
  background: var(--surface);
}
.choose-area,
.filter,
.modes button,
.drag {
  background: none;
  border: 0;
  color: var(--ink);
  min-height: 44px;
  cursor: pointer;
  font-weight: 600;
  padding: 0;
}
.choose-area {
  max-width: 36%;
  flex: none;
  gap: 4px;
  font-size: 14px;
}
.search-link span,
.choose-area span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.choose-area svg,
.search-link svg {
  flex: none;
}
.choose-area svg:first-child {
  color: var(--brand);
  fill: var(--soft);
}
.discover-switches {
  height: 66px;
  gap: 6px;
}
.modes {
  gap: 3px;
}
.modes button {
  font-size: 14px;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 5px;
  min-height: 36px;
  padding: 0 10px;
  border-radius: 22px;
  white-space: nowrap;
  transition:
    background 0.16s,
    color 0.16s;
}
.modes button:hover,
.filter:hover,
.choose-area:hover {
  color: var(--brand);
}
.modes button.current {
  color: white;
  font-weight: 700;
  background: var(--brand);
}
.modes button.current svg {
  stroke-width: 2.4;
}
.filter {
  white-space: nowrap;
  font-size: 13px;
  color: var(--muted);
  gap: 6px;
}
.filter.on {
  color: var(--brand);
  font-weight: 700;
}
:slotted(.current-filters) {
  padding: 0 0 12px;
}
.map-panel {
  position: relative;
  grid-column: 2;
  grid-row: 1/-1;
  min-height: 0;
  min-width: 0;
  isolation: isolate;
  overflow: hidden;
  background: #ecf2e6;
}
.map-panel > :first-child {
  height: 100%;
  width: 100%;
}
.map-tools {
  display: grid;
  gap: 10px;
  position: absolute;
  left: 18px;
  top: 16px;
  z-index: 650;
}
.map-tools button,
.map-query {
  border: 1px solid #153b2e0d;
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 3px 14px #19342226;
  transition:
    background 0.16s,
    color 0.16s;
  cursor: pointer;
  font-weight: 600;
}
.map-tools button {
  width: 44px;
  height: 44px;
  justify-content: center;
  border-radius: 50%;
}
.map-query {
  position: absolute;
  top: 22px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 650;
  border-radius: 24px;
  min-height: 42px;
  white-space: nowrap;
  padding: 0 16px;
  font-size: 14px;
  color: var(--brand);
}
.map-tools button:first-child {
  color: var(--brand);
}
.map-tools button:hover,
.map-query:hover {
  background: var(--soft);
}
.sheet {
  background: var(--bg);
  grid-column: 1;
  grid-row: 2;
  min-height: 0;
  display: flex;
  flex-direction: column;
  z-index: 1;
  box-shadow: 6px 0 16px #1838300b;
}
.drag {
  display: none;
}
:slotted(.spot-list) {
  position: relative;
  overflow: auto;
  min-height: 0;
  padding: 16px 15px 24px;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #ccdace transparent;
}
@media (max-width: 899px) {
  .discover.is-strolling {
    height: calc(100dvh - env(safe-area-inset-top) - env(safe-area-inset-bottom));
  }
  .discover {
    height: calc(100dvh - var(--mobile-top) - var(--mobile-bottom) - env(safe-area-inset-bottom));
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto minmax(0, 1fr) minmax(0, 46%);
  }
  .discover-controls {
    padding: 3px 16px 0;
  }
  .search-link {
    height: 42px;
    font-size: 13px;
  }
  .discover-switches {
    height: 54px;
  }
  .modes button {
    min-height: 34px;
    padding-inline: 8px;
  }
  .map-panel {
    grid-row: 2;
    grid-column: 1;
    height: 100%;
  }
  .map-tools {
    top: 12px;
    left: 12px;
    right: auto;
    gap: 8px;
  }
  .map-tools button {
    height: 40px;
    width: 40px;
  }
  .map-query {
    top: 12px;
  }
  .sheet {
    grid-row: 3;
    border-radius: 24px 24px 0 0;
    box-shadow: 0 -6px 22px #18383017;
    overflow: hidden;
  }
  .drag {
    display: flex;
    min-height: 24px;
    justify-content: center;
    align-items: center;
    position: relative;
    font-size: 13px;
    touch-action: none;
  }
  .handle {
    width: 38px;
    height: 4px;
    border-radius: 4px;
    position: absolute;
    top: 9px;
    background: #b4c7b8;
    transition: width 0.2s;
  }
  :slotted(.spot-list) {
    padding: 2px 12px 22px;
    scrollbar-width: none;
  }
  .discover.is-expanded .sheet {
    grid-row: 2/4;
    animation: rise 0.19s ease-out;
    border-radius: 0;
  }
}
.map-query {
  animation: reveal 0.15s ease-out;
}
@keyframes reveal {
  from {
    opacity: 0;
    top: 3px;
  }
}
@keyframes rise {
  from {
    transform: translateY(26px);
    opacity: 0.7;
  }
}
@media (max-width: 899px) {
  .is-expanded .handle {
    width: 56px;
  }
  :slotted(.current-filters) {
    padding-bottom: 6px;
    flex-wrap: nowrap;
    overflow: auto;
  }
  :slotted(.current-filters) .chip {
    min-height: 28px;
    white-space: nowrap;
  }
}
@media (max-width: 899px) and (max-height: 680px) {
  .discover {
    grid-template-rows: auto minmax(165px, 1fr) minmax(0, 42%);
  }
  .discover-controls {
    padding-top: 2px;
  }
  .discover-switches {
    height: 44px;
  }
}
@media (max-width: 379px), (min-width: 900px) and (max-width: 1220px) {
  .discover-controls {
    padding-inline: 12px;
  }
  .modes {
    gap: 2px;
  }
  .modes button {
    padding-inline: 8px;
    gap: 4px;
  }
  .filter {
    gap: 4px;
  }
  .search-row {
    gap: 7px;
  }
  .search-link {
    padding-inline: 10px;
    gap: 5px;
  }
}
@container (max-width: 342px) {
  .choose-area {
    max-width: min(48%, 136px);
  }
}
@container (max-width: 374px) {
  .modes button {
    padding-inline: 8px;
  }
  .modes button:not(.current) svg {
    display: none;
  }
}
@container (max-width: 282px) {
  .modes button {
    padding-inline: 4px;
    font-size: 13px;
  }
  .modes button svg {
    display: none;
  }
  .filter {
    gap: 3px;
  }
}
@media (max-width: 899px) and (max-height: 520px) {
  .discover {
    min-height: 435px;
  }
}
@media (min-width: 540px) and (max-width: 899px) and (max-height: 520px) {
  .discover {
    min-height: 228px;
    grid-template-columns: min(48%, 360px) minmax(0, 1fr);
    grid-template-rows: auto minmax(0, 1fr);
  }
  .discover-controls {
    padding-inline: 10px;
  }
  .modes {
    gap: 2px;
  }
  .modes button svg,
  .drag {
    display: none;
  }
  .search-link {
    padding-inline: 8px;
    gap: 4px;
  }
  .search-row {
    gap: 6px;
  }
  .choose-area {
    font-size: 13px;
    max-width: 40%;
    gap: 2px;
  }
  .map-panel {
    grid-column: 2;
    grid-row: 1/-1;
  }
  .sheet,
  .discover.is-expanded .sheet {
    grid-row: 2;
    border-radius: 0;
    box-shadow: none;
  }
  :slotted(.spot-list) {
    padding: 8px;
  }
}
</style>
