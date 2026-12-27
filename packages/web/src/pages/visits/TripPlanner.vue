<script setup lang="ts">
import { computed, ref, reactive, watch } from 'vue'
import { ArrowDownUp, MapPin, Route } from 'lucide-vue-next'
import { api } from '@/api/client'
import MapSearch from '@/components/MapSearch.vue'
import { modes, type POI } from '@/api/maps'
import type { Trip } from '@/api/visits'
import type { Place, Page } from '@/types'
import Modal from '@/components/Modal.vue'
import { useApp } from '@/store'

const app = useApp()
const props = defineProps<{ trip?: Trip }>()
const emit = defineEmits<{ close: []; plan: [trip: Trip] }>()
type Side = 'start' | 'end'
const names = { start: '起点', end: '终点' }
const selected = reactive({ start: props.trip?.start, end: props.trip?.end })
const query = reactive({ start: selected.start?.name || '', end: selected.end?.name || '' })
const mode = ref<Trip['mode']>(props.trip?.mode ?? (app.config.amap_services ? 'walking' : 'demo'))
const online = computed(() => app.config.amap_services && mode.value !== 'demo')
const sample = computed(() => app.config.visit_example)
const radius = ref(props.trip?.radius ?? 500)
const active = ref<Side>()
const options = ref<Place[]>([])
const loading = ref(false)
const error = ref('')
const busy = ref(false)
const inputs = ref<HTMLInputElement[]>([])

async function search(text: string) {
  const params = new URLSearchParams({ scope: 'public', limit: '100', q: text.trim() })
  const page = await api<Page<Place>>('/places?' + params)
  return page.items.filter(
    (p) => p.kind === 'place' && p.lat != null && p.lon != null && (!online.value || p.amap_linked),
  )
}
watch(
  () => [active.value, query.start, query.end, online.value],
  (_, __, cleanup) => {
    options.value = []
    error.value = ''
    const side = active.value
    if (!side || selected[side] || !query[side].trim()) {
      loading.value = false
      return
    }
    let stale = false
    loading.value = true
    const timer = setTimeout(async () => {
      try {
        const found = await search(query[side])
        if (!stale) options.value = found.slice(0, 8)
      } catch (e) {
        if (!stale) error.value = (e as Error).message
      } finally {
        if (!stale) loading.value = false
      }
    }, 200)
    cleanup(() => {
      stale = true
      clearTimeout(timer)
    })
  },
)
function choose(side: Side, p: Place | POI) {
  selected[side] =
    'city' in p
      ? { id: 'amap:' + p.id, name: p.name, point: { lat: p.lat, lon: p.lon } }
      : { id: p.id, name: p.name }
  query[side] = p.name
  active.value = undefined
  if (side === 'start' && !selected.end) inputs.value[1]?.focus()
}
function edit(side: Side) {
  active.value = side
  selected[side] = undefined
}
function swap() {
  active.value = undefined
  const previous = selected.start
  selected.start = selected.end
  selected.end = previous
  const text = query.start
  query.start = query.end
  query.end = text
}
async function resolve(side: Side) {
  if (selected[side]) return selected[side]
  const text = query[side].trim()
  if (!text) throw new Error('请输入' + names[side])
  const results = await search(text)
  const matches = results.filter((p) => p.name === text)
  const match = matches.length === 1 ? matches[0] : results.length === 1 ? results[0] : undefined
  if (!match) throw new Error('请从搜索结果选择具体的' + names[side])
  return { id: match.id, name: match.name }
}
async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const start = await resolve('start')
    const end = await resolve('end')
    if (start.id === end.id) throw new Error('请选择不同的起点和终点')
    emit('plan', { start, end, radius: radius.value, mode: mode.value })
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
watch(online, (enabled) => {
  if (enabled) selected.start = selected.end = undefined
})
function example() {
  if (sample.value) {
    choose('start', sample.value[0])
    choose('end', sample.value[1])
    radius.value = 500
    return
  }
  active.value = undefined
  selected.start = selected.end = undefined
  query.start = '江汉路小剧场'
  query.end = '武汉天地街区'
  radius.value = 500
}
</script>

<template>
  <Modal :model-value="true" title="顺路接单" @update:model-value="emit('close')">
    <form class="stack" @submit.prevent="submit">
      <div class="row">
        <div class="grow endpoints">
          <label v-for="(name, side) in names" :key="side" class="row">
            <i :class="side"></i>{{ name }}
            <input
              v-model="query[side]"
              class="grow"
              :aria-label="name"
              :placeholder="'输入' + name + '地点'"
              ref="inputs"
              :disabled="busy"
              autocomplete="off"
              maxlength="100"
              @focus="active = side"
              @input="edit(side)"
            />
          </label>
        </div>
        <button type="button" class="icon-btn" aria-label="交换起点和终点" :disabled="busy" @click="swap">
          <ArrowDownUp :size="18" />
        </button>
      </div>
      <MapSearch
        v-if="active && !selected[active] && online"
        auto
        :key="active"
        :query="query[active]"
        nearby
        @choose="choose(active!, $event)"
      />
      <div v-if="active && query[active].trim() && !selected[active]" class="results">
        <p v-if="loading" class="small muted">搜索中…</p>
        <p v-else-if="!options.length && !error" class="small muted">
          {{
            app.config.amap_services && mode !== 'demo'
              ? '输入两个字后自动搜索高德，请选择具体地点。'
              : '未找到有坐标的公开地点，请换个关键词。'
          }}
        </p>
        <button
          v-for="p in options"
          :key="p.id"
          type="button"
          class="row"
          :disabled="busy"
          @click="choose(active, p)"
        >
          <MapPin :size="15" /><span
            >{{ p.name
            }}<small class="muted">{{
              p.path
                ?.slice(0, -1)
                .map((i) => i.name)
                .join(' · ')
            }}</small></span
          >
        </button>
      </div>
      <button
        v-if="app.config.sample && (!online || sample)"
        type="button"
        class="v-link example"
        :disabled="busy"
        @click="example"
      >
        {{ sample ? '试试 ' + sample[0].name + ' → ' + sample[1].name : '试试江汉路小剧场 → 武汉天地街区' }}
      </button>
      <label v-if="app.config.amap_services" class="field"
        >出行方式
        <select v-model="mode" :disabled="busy">
          <option v-for="(name, key) in modes" :key="key" :value="key">{{ name }}</option>
          <option v-if="app.config.sample" value="demo">武汉示例路网</option>
        </select>
      </label>
      <label class="field"
        >距路线最远
        <select v-model.number="radius" :disabled="busy">
          <option v-for="r in [200, 500, 1000, 2000]" :key="r" :value="r">{{ r }} 米</option>
        </select>
      </label>
      <p class="small muted">
        {{ mode === 'demo' ? '按武汉示例路网估算沿途距离。' : '将起终点坐标发送给高德规划路线。' }}
        沿线距离仅供选单参考，请以实际导航为准。
      </p>
      <p v-if="error" role="alert" class="v-warn">{{ error }}</p>
      <button type="submit" class="btn primary" :disabled="busy">
        <Route :size="18" />{{ busy ? '正在查找…' : '推荐沿途订单' }}
      </button>
    </form>
  </Modal>
</template>
<style scoped>
.endpoints {
  background: var(--bg);
  padding: 4px 12px;
  border-radius: 18px;
  border: 1px solid var(--line);
}
.endpoints label {
  font-weight: 600;
  font-size: 14px;
  gap: 7px;
}
.endpoints label + label {
  border-top: 1px solid var(--line);
}
.endpoints input {
  border: 0;
  background: transparent;
  padding: 6px;
  font-size: 14px;
  min-width: 0;
  font-weight: 400;
}
.endpoints i {
  flex: none;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 3px solid var(--brand);
}
.endpoints .end {
  border-color: var(--accent);
  border-radius: 4px;
}
.results {
  max-height: 24dvh;
  overflow: auto;
}
.results button {
  padding: 10px;
  border-radius: 12px;
  min-height: 44px;
  width: 100%;
  text-align: left;
  overflow-wrap: anywhere;
}
.results button:hover {
  background: var(--soft);
}
.results small {
  display: block;
}
.example {
  font-size: 13px;
  text-align: left;
}
</style>
