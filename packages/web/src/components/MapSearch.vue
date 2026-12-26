<script setup lang="ts">
import { ref, watch, onBeforeUnmount } from 'vue'
import { Search, LocateFixed, MapPin } from 'lucide-vue-next'
import { useApp } from '@/store'
import { post } from '@/api/client'
import type { Point, POI } from '@/api/maps'

const props = defineProps<{ query: string; nearby?: boolean; auto?: boolean }>()
const emit = defineEmits<{ choose: [poi: POI] }>()
const app = useApp()
const items = ref<POI[]>([])
const pending = ref(false)
const message = ref('')
let seq = 0
let timer = 0
function choose(item: POI) {
  emit('choose', item)
  reset()
}
function reset() {
  clearTimeout(timer)
  seq++
  pending.value = false
  items.value = []
  message.value = ''
}
watch(
  () => props.query,
  (q) => {
    reset()
    if (props.auto && app.config.amap_services && q.trim().length >= 2)
      timer = window.setTimeout(() => search(), 550)
  },
  { immediate: true },
)
onBeforeUnmount(reset)
async function search(near = false) {
  reset()
  const id = seq
  pending.value = true
  try {
    let center: Point | undefined
    if (near) {
      if (!navigator.geolocation || !window.isSecureContext)
        throw new Error('当前环境无法定位，请输入地点搜索')
      const pos = await new Promise<GeolocationPosition>((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(
          resolve,
          () => reject(new Error('未取得位置，请输入地点搜索')),
          { timeout: 8000 },
        ),
      )
      if (seq !== id) return
      center = { lat: pos.coords.latitude, lon: pos.coords.longitude }
    }
    const result = await post<{ items: POI[] }>('/maps/search', { q: props.query.trim(), center })
    if (seq !== id) return
    items.value = result.items
    if (!items.value.length) message.value = '高德未找到匹配地点，试试加上城市名'
  } catch (e) {
    if (seq === id) message.value = (e as Error).message
  } finally {
    if (seq === id) pending.value = false
  }
}
</script>
<template>
  <section class="amap-search" v-if="app.config.amap_services && (query.trim() || nearby)">
    <div class="row wrap">
      <button v-if="query.trim()" type="button" class="chip" :disabled="pending" @click="search()">
        <Search :size="14" /> 高德搜地点
      </button>
      <button v-if="nearby" type="button" class="chip" :disabled="pending" @click="search(true)">
        <LocateFixed :size="14" /> 高德搜附近
      </button>
      <span v-if="pending" class="muted small">正在查询…</span>
    </div>
    <small role="status" v-if="message">{{ message }}</small>
    <div class="amap-results" v-if="items.length">
      <button type="button" class="row" v-for="item in items" :key="item.id" @click="choose(item)">
        <MapPin :size="15" /><span
          >{{ item.name }}<small>{{ item.address }}</small></span
        >
      </button>
    </div>
  </section>
</template>
<style scoped>
.amap-search {
  display: grid;
  gap: 6px;
  min-width: 0;
}
.amap-results {
  max-height: min(32vh, 240px);
  overflow: auto;
  overscroll-behavior: contain;
}
.amap-results button {
  width: 100%;
  padding: 10px 6px;
  text-align: left;
  border-bottom: 1px solid var(--line);
}
.amap-results button:hover {
  background: var(--soft);
}
.amap-results span {
  min-width: 0;
  overflow-wrap: anywhere;
}
small {
  display: block;
  color: var(--muted);
  margin-top: 3px;
}
</style>
