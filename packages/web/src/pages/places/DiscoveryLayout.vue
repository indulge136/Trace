<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { ChevronDown, LocateFixed, MapPin, Plus, RefreshCw, Search, SlidersHorizontal } from 'lucide-vue-next'
import { useApp } from '@/store'

const props = defineProps<{
  mode: 'hot' | 'latest' | 'visits' | 'posted' | 'taken'
  placeId?: string
  positionLabel: string
  hasFilters: boolean
  pending: boolean
  busy: boolean
  locating: boolean
  nearby?: boolean
  hideLocation?: boolean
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
  { id: 'hot', label: props.nearby ? '距离最近' : '热门' },
  { id: 'latest', label: '最新' },
  ...(app.config.visits_enabled || props.mode === 'visits' ? [{ id: 'visits', label: '帮我看看' }] : []),
])
function switchMode(id: string) {
  if (props.personal) return emit('sort', id)
  if (id === props.mode) return
  expanded.value = false
  if (id === 'visits') router.push({ path: '/visits', query: { place_id: props.placeId || undefined } })
  else if (props.mode === 'visits')
    router.replace({ path: '/home/discover', query: { sort: id, node_id: props.placeId || undefined } })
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
  <section class="discover" :class="{ 'is-expanded': expanded }">
    <header class="discover-controls">
      <div class="search-row">
        <slot name="search">
          <RouterLink to="/search" class="search-link" aria-label="搜索地点、足迹、问答与搭子">
            <Search :size="19" />搜索地点、足迹、问答…
          </RouterLink>
        </slot>
        <button class="choose-area" @click="emit('pick')">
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
            {{ tab.label }}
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
      <button v-if="pending" class="map-query" :disabled="busy" @click="emit('search')">
        <RefreshCw :size="15" />搜索此区域
      </button>
      <div class="map-tools" v-if="!hideLocation">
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
  grid-template-columns: clamp(390px, 31vw, 420px) minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr);
  height: 100dvh;
  isolation: isolate;
  background: var(--surface);
  overflow: hidden;
}
.discover-controls {
  position: relative;
  z-index: 2;
  grid-column: 1;
  grid-row: 1;
  padding: 24px 20px 0;
  border-bottom: 1px solid var(--line);
  background: var(--surface);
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
  border-radius: 14px;
}
.search-link:hover {
  border-color: var(--brand);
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
  font-weight: 550;
  padding: 0;
}
.choose-area {
  max-width: 36%;
  flex: none;
  gap: 4px;
  font-size: 14px;
}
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
}
.discover-switches {
  height: 57px;
  gap: 12px;
}
.modes {
  height: 100%;
  gap: 24px;
}
.modes button {
  position: relative;
  font-size: 15px;
  color: var(--muted);
  height: 100%;
}
.modes button.current {
  color: var(--brand);
  font-weight: 700;
}
.modes button.current:after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 50%;
  width: 26px;
  height: 3px;
  background: currentColor;
  transform: translateX(-50%);
  border-radius: 3px;
}
.filter {
  font-size: 13px;
  color: var(--muted);
  gap: 6px;
}
.filter.on {
  color: var(--brand);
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
  background: #e8ede3;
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
  box-shadow: 0 2px 12px #18383022;
  cursor: pointer;
  font-weight: 600;
}
.map-tools button {
  width: 44px;
  height: 44px;
  justify-content: center;
  border-radius: 14px;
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
.map-tools button:hover {
  background: var(--soft);
}
.sheet {
  background: var(--surface);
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
  padding: 14px 16px 24px;
  overscroll-behavior: contain;
  scrollbar-width: thin;
}
@media (max-width: 899px) {
  .discover {
    height: calc(100dvh - 56px - 68px - env(safe-area-inset-bottom));
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto minmax(0, 1fr) minmax(0, 46%);
  }
  .discover-controls {
    padding: 10px 16px 0;
  }
  .search-link {
    height: 42px;
    font-size: 13px;
  }
  .discover-switches {
    height: 46px;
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
    border-radius: 22px 22px 0 0;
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
    background: var(--line);
    position: absolute;
    top: 9px;
    background: #c0d0ca;
    transition: width 0.2s;
  }
  :slotted(.spot-list) {
    padding: 2px 12px 20px;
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
    height: 40px;
  }
}
</style>
