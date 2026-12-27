<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { MapPin, Search, Plus, ChevronRight, LocateFixed, X, LockKeyhole, MapPinned } from 'lucide-vue-next'
import type { Page, Place } from '@/types'
import { api, post, requestKey } from '@/api/client'
import { useApp } from '@/store'
import Modal from './Modal.vue'
import MapSearch from './MapSearch.vue'
import type { POI } from '@/api/maps'
import GeoMap from './GeoMap.vue'

const props = defineProps<{
  modelValue: Place | null
  publicOnly?: boolean
  placeOnly?: boolean
  amapOnly?: boolean
  privateOnly?: boolean
  parentOnly?: boolean
  modalOnly?: boolean
  placeholder?: string
}>()
const emit = defineEmits<{ 'update:modelValue': [place: Place | null] }>()
const app = useApp()
const label: Record<string, string> = { place: '地点', area: '区域', city: '城市' }
const choices = computed(() => {
  if (props.privateOnly || props.placeOnly) return ['place']
  return props.parentOnly ? ['city', 'area'] : ['place', 'area', 'city']
})
const show = ref(false)
const creating = ref(false)
const busy = ref(false)
const loading = ref(false)
const error = ref('')
const search = ref('')
const results = ref<Place[]>([])
const similar = ref<Place[]>([])
const parent = ref<Place | null>(null)
const mapping = ref(false)
const source = ref<POI>()
const addressBusy = ref(false)
const locating = ref(false)
const data = reactive({
  kind: 'place',
  name: '',
  scope: 'public',
  description: '',
  aliases: '',
  lat: '',
  lon: '',
})
const privatePlace = computed(() => data.kind === 'place' && data.scope === 'private' && !props.publicOnly)
const title = computed(() => {
  if (props.privateOnly) return creating.value ? '添加私人地点' : '私人地点簿'
  if (creating.value) return '添加' + label[data.kind]
  return props.parentOnly ? '选择上级城市或区域' : '选择地点'
})
const point = computed<[number, number] | undefined>(() => {
  if (!data.lat.trim() || !data.lon.trim()) return
  const lat = Number(data.lat)
  const lon = Number(data.lon)
  if (Math.abs(lat) <= 90 && Math.abs(lon) <= 180) return [lat, lon]
})
const mapCenter = computed<[number, number] | undefined>(() => {
  if (point.value) return point.value
  const p = parent.value
  if (p && p.lat != null && p.lon != null) return [p.lat, p.lon]
})
const marker = computed(() =>
  point.value ? [{ id: 'here', name: '所选位置', lat: point.value[0], lon: point.value[1] }] : [],
)
let sequence = 0
let locateSequence = 0
let lastPayload = ''
let requestId = ''

async function lookup(q: string) {
  const params = new URLSearchParams({
    q,
    scope: props.publicOnly || props.parentOnly ? 'public' : 'all',
    limit: '100',
  })
  if (props.privateOnly) params.set('scope', 'private')
  if (props.parentOnly) params.set('kind', 'parent')
  if (props.placeOnly) params.set('kind', 'place')
  return (await api<Page<Place>>('/places?' + params)).items
}

async function load(token: number) {
  try {
    if (!creating.value) {
      const items = await lookup(search.value.trim())
      if (token === sequence) results.value = props.amapOnly ? items.filter((p) => p.amap_linked) : items
      return
    }
    if (props.amapOnly) return
    const name = data.name.trim()
    const [named, nearby] = await Promise.all([
      name ? lookup(name) : [],
      point.value && data.kind === 'place' && !privatePlace.value
        ? post<Page<Place>>('/discovery/search', {
            center: { lat: point.value[0], lon: point.value[1] },
            radius_m: 80,
            sort: 'distance',
            limit: 4,
          }).then((result) => result.items)
        : [],
    ])
    if (token !== sequence) return
    const sameName = named.filter((p) => p.kind === data.kind && p.name === name)
    similar.value = [...new Map([...sameName, ...nearby].map((p) => [p.id, p])).values()].slice(0, 5)
  } catch (e) {
    if (token === sequence && !creating.value) error.value = (e as Error).message
  } finally {
    if (token === sequence) loading.value = false
  }
}

watch(
  [show, creating, search, () => data.kind, () => data.name, point, privatePlace],
  (_, old, onCleanup) => {
    const token = ++sequence
    results.value = []
    similar.value = []
    loading.value = show.value
    if (!show.value) {
      locateSequence++
      return
    }
    const timer = window.setTimeout(() => load(token), old[0] && old[1] === creating.value ? 220 : 0)
    onCleanup(() => clearTimeout(timer))
  },
)
onBeforeUnmount(() => {
  sequence++
  locateSequence++
})

function open() {
  show.value = true
  creating.value = false
  search.value = ''
  error.value = ''
}
function choose(p: Place) {
  emit('update:modelValue', p)
  show.value = false
}
function openCreate(initialName = '', suggestedParent?: Place | null) {
  if (!app.requireLogin() || busy.value) return
  const current = suggestedParent ?? props.modelValue
  parent.value = current?.kind === 'place' ? current.path?.at(-2) || null : current || null
  search.value = initialName
  Object.assign(data, {
    kind: choices.value[0],
    name: initialName,
    scope: props.privateOnly ? 'private' : 'public',
    description: '',
    aliases: '',
    lat: '',
    lon: '',
  })
  error.value = ''
  source.value = undefined
  mapping.value = false
  locating.value = false
  lastPayload = ''
  creating.value = true
  show.value = true
}
function close() {
  show.value = false
}
function suggest(item: POI) {
  if (!app.requireLogin()) return
  openCreate(item.name)
  if (props.amapOnly) parent.value = null
  source.value = item
  data.description = item.address
  pick([item.lat, item.lon])
  mapping.value = true
}
defineExpose({ open, openCreate, close, suggest })

async function geocode() {
  const address = data.description.trim()
  const before = point.value
  if (!address || addressBusy.value) return
  addressBusy.value = true
  try {
    const r = await post<{ lat: number; lon: number }>('/maps/geocode', { address })
    if (!creating.value || address !== data.description.trim() || before !== point.value) return
    pick([r.lat, r.lon])
    mapping.value = true
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    addressBusy.value = false
  }
}
async function address() {
  const coords = point.value
  if (!coords || addressBusy.value) return
  addressBusy.value = true
  const before = data.description
  try {
    const r = await post<{ address: string }>('/maps/address', { lat: coords[0], lon: coords[1] })
    if (coords !== point.value || before !== data.description) return
    if (!r.address) throw new Error('未找到该位置的地址')
    data.description = r.address
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    addressBusy.value = false
  }
}

function pick([lat, lon]: [number, number]) {
  data.lat = lat.toFixed(6)
  data.lon = lon.toFixed(6)
  error.value = ''
}
function locate() {
  if (!navigator.geolocation || !window.isSecureContext) {
    error.value = '此设备无法定位，可直接标记或填写坐标'
    return
  }
  locating.value = true
  const token = ++locateSequence
  navigator.geolocation.getCurrentPosition(
    (position) => {
      if (token !== locateSequence) return
      locating.value = false
      pick([position.coords.latitude, position.coords.longitude])
    },
    () => {
      if (token !== locateSequence) return
      locating.value = false
      error.value = '未取得位置，可直接标记或填写坐标'
    },
    { timeout: 8000 },
  )
}
async function create() {
  if (busy.value || !data.name.trim() || !app.requireLogin()) return
  if ((data.lat.trim() || data.lon.trim()) && !point.value) {
    error.value = '请同时填写有效的纬度和经度，或清除坐标'
    mapping.value = true
    return
  }
  const poi = source.value
  const linked =
    poi &&
    !privatePlace.value &&
    data.kind === 'place' &&
    data.name === poi.name &&
    data.lat === poi.lat.toFixed(6) &&
    data.lon === poi.lon.toFixed(6)
  const payload = JSON.stringify({
    provider: linked ? 'amap' : undefined,
    external_id: linked ? poi.id : undefined,
    name: data.name.trim(),
    kind: data.kind,
    scope: privatePlace.value ? 'private' : 'public',
    description: data.description.trim(),
    aliases: data.aliases
      .split(/[,，、]/)
      .map((x) => x.trim())
      .filter(Boolean),
    parent_id: data.kind === 'city' ? null : (parent.value?.id ?? null),
    lat: point.value?.[0],
    lon: point.value?.[1],
  })
  if (payload !== lastPayload) {
    lastPayload = payload
    requestId = requestKey()
  }
  busy.value = true
  error.value = ''
  try {
    const place = await api<Place>('/places', {
      method: 'POST',
      body: payload,
      headers: { 'Idempotency-Key': requestId },
    })
    if (show.value) choose(place)
    app.toast('已添加' + place.name, 'success')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div v-if="!modalOnly" class="row pick-line">
    <button type="button" class="pick-button" @click="open">
      <MapPin :size="18" />
      <span class="grow" :class="{ muted: !modelValue }">{{
        modelValue?.name || placeholder || '选择地点或添加新位置'
      }}</span>
      <LockKeyhole v-if="modelValue?.scope === 'private'" :size="15" /><ChevronRight :size="16" />
    </button>
    <button
      v-if="modelValue"
      type="button"
      aria-label="清除地点"
      class="icon-btn"
      @click="emit('update:modelValue', null)"
    >
      <X :size="17" />
    </button>
  </div>
  <Modal v-model="show" :title="title">
    <div v-if="!creating" class="stack">
      <div class="row">
        <Search :size="18" />
        <input
          v-model="search"
          type="search"
          :placeholder="
            amapOnly
              ? '输入城市和店名，自动搜索高德'
              : parentOnly
                ? '查找上级地区'
                : placeOnly
                  ? '搜索地点名称'
                  : '搜索城市、区域或地点'
          "
          autofocus
        />
      </div>
      <slot name="quick" />
      <MapSearch v-if="!parentOnly" :query="search" :auto="amapOnly" nearby @choose="suggest" />
      <p v-if="amapOnly" class="small muted">输入两个字后自动向高德搜索。也可以选择下方已关联的地点。</p>
      <div class="options" :aria-busy="loading">
        <button v-for="p in results" :key="p.id" type="button" class="result" @click="choose(p)">
          <span
            >{{ p.name
            }}<small>{{
              p.path
                ?.slice(0, -1)
                .map((i) => i.name)
                .join(' · ')
            }}</small></span
          >
          <span class="pill">{{ p.scope === 'private' ? '私人' : label[p.kind] }}</span>
        </button>
        <p v-if="loading" class="muted">正在查找…</p>
        <p v-else-if="!results.length && !amapOnly" class="muted">
          {{ search.trim() ? '没有找到这个名称，可以直接补录。' : '还没有收录，可以直接添加。' }}
        </p>
      </div>
      <button v-if="!amapOnly" type="button" class="btn primary" @click="openCreate(search.trim())">
        <Plus :size="18" />{{
          privateOnly
            ? '添加私人地点'
            : parentOnly
              ? '添加城市或区域'
              : placeOnly
                ? '添加地点'
                : '添加地点、区域或城市'
        }}
      </button>
    </div>
    <form v-else-if="amapOnly && source" class="stack" @submit.prevent="create">
      <h3>{{ source.name }}</h3>
      <p class="small muted">{{ source.address }}</p>
      <div class="mini-map"><GeoMap :points="marker" :center="mapCenter" /></div>
      <p class="small muted">确认后会将此高德地点加入公共目录。同一门店只收录一次。</p>
      <div class="row">
        <button class="btn" type="button" :disabled="busy" @click="creating = false">返回</button>
        <button class="btn primary grow" type="submit" :disabled="busy">确认使用此地点</button>
      </div>
    </form>
    <form v-else class="stack" @submit.prevent="create">
      <div v-if="choices.length > 1" class="type-options">
        <button
          v-for="kind in choices"
          :key="kind"
          type="button"
          :aria-pressed="data.kind === kind"
          @click="data.kind = kind"
        >
          {{ label[kind] }}
        </button>
      </div>
      <label class="field"
        >{{ label[data.kind] }}名称<input
          v-model="data.name"
          type="text"
          maxlength="100"
          placeholder="输入名称"
          autofocus
          required
      /></label>
      <p class="small muted" v-if="source">
        已从高德选点，请核对后保存。{{ privatePlace ? '仅存入私人地点簿。' : '该地点将加入公共目录。' }}
      </p>
      <div v-if="similar.length" class="similar small">
        <p>有同名或相邻地点，点击即可选用</p>
        <button v-for="p in similar" :key="p.id" class="chip" type="button" @click="choose(p)">
          {{ p.path?.map((x) => x.name).join(' / ') || p.name }}
        </button>
      </div>
      <div v-if="data.kind !== 'city'" class="field">
        <span>所属城市或区域（选填）</span>
        <PlacePicker v-model="parent" parent-only public-only placeholder="选择或新建上级地区" />
      </div>
      <label class="field"
        >地址或描述（选填）<input
          v-model="data.description"
          type="text"
          maxlength="1000"
          placeholder="补充位置或辨认方式"
      /></label>
      <button
        v-if="
          app.config.amap_services && data.description.trim().length >= 2 && data.description.length <= 200
        "
        type="button"
        class="chip"
        :disabled="addressBusy"
        @click="geocode"
      >
        用高德按地址标点
      </button>
      <input v-model="data.aliases" aria-label="别名" type="text" placeholder="别名（可选，用逗号分隔）" />
      <button class="between map-toggle" type="button" :aria-expanded="mapping" @click="mapping = !mapping">
        <span class="row"><MapPinned :size="18" />{{ point ? '已标记坐标' : '地图标点（选填）' }}</span
        ><ChevronRight :size="17" />
      </button>
      <div v-if="mapping" class="field">
        <div class="between">
          <button class="chip" type="button" :disabled="locating" @click="locate">
            <LocateFixed :size="15" />{{ locating ? '定位中…' : '用当前位置' }}
          </button>
          <button
            v-if="data.lat || data.lon"
            class="chip"
            type="button"
            @click="
              () => {
                data.lat = ''
                data.lon = ''
              }
            "
          >
            清除坐标
          </button>
        </div>
        <button
          v-if="app.config.amap_services && point"
          class="chip"
          type="button"
          :disabled="addressBusy"
          @click="address"
        >
          {{ addressBusy ? '查询中…' : data.description ? '用高德地址替换描述' : '用高德识别地址' }}
        </button>
        <div class="mini-map"><GeoMap :points="marker" :center="mapCenter" selectable @pick="pick" /></div>
        <div class="row">
          <input v-model="data.lat" type="text" inputmode="decimal" aria-label="纬度" placeholder="纬度" />
          <input v-model="data.lon" type="text" inputmode="decimal" aria-label="经度" placeholder="经度" />
        </div>
      </div>
      <label v-if="!publicOnly && !privateOnly && data.kind === 'place'" class="row"
        ><input
          type="checkbox"
          v-model="data.scope"
          true-value="private"
          false-value="public"
        />只存入我的私人地点簿</label
      >
      <div class="row">
        <button
          class="btn"
          type="button"
          :disabled="busy"
          @click="
            () => {
              creating = false
              error = ''
            }
          "
        >
          返回
        </button>
        <button type="submit" class="btn primary grow" :disabled="!data.name.trim() || busy || locating">
          {{ privatePlace ? '保存私人地点' : '确认加入公开目录' }}
        </button>
      </div>
    </form>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </Modal>
</template>

<style scoped>
.pick-line {
  width: 100%;
}
.pick-button,
.result {
  display: flex;
  align-items: center;
  gap: 9px;
  text-align: left;
  justify-content: space-between;
  min-width: 0;
  width: 100%;
  padding: 12px;
  border-radius: 15px;
  border: 1px solid var(--line);
  background: var(--surface);
  font-weight: 500;
}
.pick-button:hover {
  border-color: var(--leaf);
}
.pick-button svg {
  color: var(--brand);
}
.pick-button span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.result {
  border: none;
  padding: 10px 8px;
  border-radius: 12px;
}
.result:hover {
  background: var(--soft);
}
.result span:first-child {
  overflow-wrap: anywhere;
}
.result .pill {
  flex-shrink: 0;
}
.result small {
  display: block;
  color: var(--muted);
}
.options {
  overflow: auto;
  max-height: 39dvh;
}
.options p {
  padding: 14px 4px;
  text-align: center;
}
.type-options {
  display: flex;
  gap: 4px;
  background: var(--bg);
  padding: 4px;
  border-radius: 24px;
}
.type-options button {
  flex: 1;
  padding: 7px;
  border-radius: 20px;
  color: var(--muted);
}
.type-options button[aria-pressed='true'] {
  background: var(--surface);
  box-shadow: 0 1px 5px #193e3215;
  font-weight: 650;
  color: var(--brand);
}
.similar {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.similar p {
  width: 100%;
  color: var(--muted);
}
.similar button {
  overflow-wrap: anywhere;
}
.map-toggle {
  color: var(--brand);
  padding: 3px 0;
}
.map-toggle[aria-expanded='true'] > svg {
  transform: rotate(90deg);
}
.mini-map {
  height: 190px;
  overflow: hidden;
  border-radius: var(--radius);
}
.error {
  margin-top: 12px;
}
</style>
