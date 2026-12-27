<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { Check, ChevronRight, MapPin, Plus, Radio, RefreshCw, Undo2 } from 'lucide-vue-next'
import { api, ApiError, post, serverNow } from '@/api/client'
import type { Place } from '@/types'
import { useApp } from '@/store'
import GeoMap from '@/components/GeoMap.vue'
import Modal from '@/components/Modal.vue'
import { hasExpired, useExpiry } from '../records/expiry'
import { postDistance } from './shared'
import { observed, signalId, topics, type Board, type Signal, type Topic } from './signals'
import SignalForm from './SignalForm.vue'

const props = defineProps<{
  place?: Place
  center?: [number, number]
  radius?: number
  label?: string
  initial?: boolean
}>()
const emit = defineEmits<{ navigate: [] }>()
const app = useApp()
const open = ref(!!props.initial)
const editing = ref(false)
const loading = ref(false)
const writing = ref(false)
const message = ref('')
const error = ref('')
const confirming = ref('')
const selected = ref('')
const filter = ref<Topic | ''>('')
const board = shallowRef<Board>({ items: [], nearby: [] })
const time = ref(serverNow())
const list = ref<HTMLElement>()
let timer = 0
let generation = 0
let request: AbortController | undefined
const count = computed(() => board.value.items.length)
const first = computed(() => board.value.items[0])
const available = computed(() => [...new Set(board.value.items.map((r) => r.topic))])
const rows = computed(() => board.value.items.filter((r) => !filter.value || r.topic === filter.value))
const active = computed(() => rows.value.find((r) => signalId(r) === selected.value) || rows.value[0])
const pins = computed(() => {
  const places = new Map<string, Signal>()
  for (const r of rows.value) if (!places.has(r.place.id) || r === active.value) places.set(r.place.id, r)
  return [...places.values()].map((row) => ({
    ...row.place,
    name: row.place.name + ' · ' + observed(row),
    symbol: topics[row.topic].sign,
    caution: !row.state,
  }))
})
function ago(row: Signal) {
  const minutes = Math.floor((time.value - Date.parse(row.observed_at)) / 60000)
  return minutes < 1 ? '刚刚' : minutes + ' 分钟前'
}
function select(row: Signal) {
  selected.value = signalId(row)
  const index = rows.value.indexOf(row)
  list.value?.children[index]?.scrollIntoView({ block: 'nearest' })
}
function selectPin(id: string) {
  const target = rows.value.find((row) => row.place.id === id)
  if (target) select(target)
}
function chooseTopic(topic: Topic | '') {
  filter.value = topic
  selected.value = ''
  confirming.value = ''
  list.value?.scrollTo({ top: 0 })
  message.value = ''
}
const area = computed(() => {
  if (props.place) return { place_id: props.place.id }
  if (!props.center || !props.radius) return
  return { center: { lat: props.center[0], lon: props.center[1] }, radius_m: props.radius }
})
async function refresh() {
  if (!area.value) return
  request?.abort()
  const token = ++generation
  request = new AbortController()
  loading.value = true
  try {
    const result = await api<Board>('/place-signals/search', {
      method: 'POST',
      signal: request.signal,
      body: JSON.stringify(area.value),
    })
    if (token !== generation) return
    time.value = serverNow()
    board.value = { ...result, items: result.items.filter((row) => !hasExpired(row)) }
    if (filter.value && !available.value.includes(filter.value)) chooseTopic('')
    if (!writing.value) message.value = ''
    error.value = ''
  } catch (e) {
    if (token === generation) error.value = (e as Error).message
  } finally {
    if (token === generation) loading.value = false
  }
}
function resume() {
  if (!document.hidden && !editing.value && !writing.value && !loading.value) void refresh()
}
useExpiry(
  () => board.value.items,
  () => {
    board.value = { ...board.value, items: board.value.items.filter((row) => !hasExpired(row)) }
    resume()
  },
)
watch(
  [area, () => app.me?.id],
  () => {
    board.value = { items: [], nearby: [] }
    chooseTopic('')
    void refresh()
  },
  { immediate: true },
)
watch(open, (value) => {
  editing.value = false
  confirming.value = ''
  message.value = ''
  if (value) resume()
})
onMounted(() => {
  timer = window.setInterval(resume, 60000)
  window.addEventListener('focus', resume)
})
onBeforeUnmount(() => {
  generation++
  request?.abort()
  clearInterval(timer)
  window.removeEventListener('focus', resume)
})
function compose() {
  if (!app.requireLogin()) return
  editing.value = true
  error.value = ''
  message.value = ''
}
function cancelEdit() {
  editing.value = false
  error.value = ''
}
function correct(row: Signal) {
  confirming.value = row.revision
  message.value = ''
}
async function report(id: string, topic: Topic, state: boolean | null, previous?: Signal) {
  if (writing.value || !app.requireLogin()) return
  const token = ++generation
  request?.abort()
  loading.value = false
  writing.value = true
  message.value = ''
  error.value = ''
  try {
    const update = await post<Signal | null>(
      '/places/' + id + '/signals/' + topic,
      { state, revision: previous?.revision },
      'PUT',
    )
    if (token !== generation) return
    editing.value = false
    confirming.value = ''
    if (filter.value && topic !== filter.value) chooseTopic('')
    if (state == null) message.value = '已撤回我的提醒'
    else if (update) {
      const until = new Date(update.expires_at).toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        hourCycle: 'h23',
      })
      message.value = (previous?.state === state ? '已确认' : '已发布') + '，提醒有效至 ' + until
    }
    await refresh()
    if (update) {
      await nextTick()
      const target = rows.value.find((row) => signalId(row) === signalId(update))
      if (target) select(target)
    }
  } catch (e) {
    if (token !== generation) return
    if (e instanceof ApiError && [409, 404].includes(e.status)) {
      confirming.value = ''
      await refresh()
    }
    error.value = (e as Error).message
  } finally {
    writing.value = false
  }
}
</script>
<template>
  <button
    type="button"
    class="signals-toggle"
    :class="{ local: !!place }"
    aria-label="路过提醒"
    aria-haspopup="dialog"
    @click="open = true"
  >
    <Radio :size="17" /><strong>路过提醒</strong>
    <template v-if="place">
      <span v-if="first" class="summary"
        >{{ first.sample ? '示例 · ' : '' }}{{ observed(first) }} · {{ ago(first) }}</span
      >
      <span v-else class="summary">留个现场消息</span><ChevronRight :size="16" />
    </template>
    <b v-else-if="count">{{ count }}</b>
  </button>
  <Modal v-model="open" :title="editing ? '留一条提醒' : '路过提醒'">
    <SignalForm
      v-if="editing"
      :place="place"
      :center="center"
      :radius="radius"
      :nearby="board.nearby"
      :busy="writing"
      :error="error"
      @back="cancelEdit"
      @send="report"
    />
    <div v-else class="signals" :class="{ browsing: center && count > 1 }">
      <div class="scope">
        <div>
          <strong>{{ place?.name || label || '附近' }}</strong
          ><small>{{ radius ? postDistance(radius) + ' 内 · ' : '' }}最近 30 分钟</small>
        </div>
        <button
          type="button"
          aria-label="刷新提醒"
          class="icon-btn"
          :disabled="loading || writing"
          @click="refresh"
        >
          <RefreshCw :size="16" :class="{ spin: loading }" />
        </button>
        <button type="button" class="btn primary sm" :disabled="writing" @click="compose">
          <Plus :size="16" />留提醒
        </button>
      </div>
      <div v-if="available.length > 1 && !place" class="topics" role="group" aria-label="按提醒类别筛选">
        <button type="button" :aria-pressed="!filter" @click="chooseTopic('')">全部 {{ count }}</button>
        <button
          type="button"
          v-for="key in available"
          :key="key"
          :aria-pressed="filter === key"
          @click="chooseTopic(key)"
        >
          {{ topics[key].name }}
        </button>
      </div>
      <div v-if="center && pins.length" class="signal-map">
        <GeoMap
          :points="pins"
          :origin="center"
          :radius-meters="radius"
          :active="active?.place.id"
          limit-pins
          follow-active
          :key="filter"
          :frame="0"
          :entrance="filter || 'all'"
          @select="selectPin"
        />
      </div>
      <button type="button" v-if="error" class="notice problem" role="alert" @click="refresh">
        {{ error }} · 重试
      </button>
      <p v-else-if="message" class="notice" role="status"><Check :size="15" />{{ message }}</p>
      <div v-if="rows.length" class="signals-list" ref="list">
        <article
          v-for="row in rows"
          :key="signalId(row)"
          :class="{ chosen: !place && active === row, caution: !row.state }"
          @click="select(row)"
        >
          <button
            type="button"
            class="what"
            :aria-label="observed(row) + ' · ' + row.place.name"
            @click.stop="select(row)"
          >
            <i><component :is="topics[row.topic].icon" :size="20" /></i>
            <b>{{ observed(row) }}</b
            ><small v-if="row.sample" class="sample">示例</small>
            <time :datetime="row.observed_at">{{ ago(row) }}</time>
          </button>
          <RouterLink v-if="!place" class="where" :to="'/places/' + row.place.id" @click="emit('navigate')">
            <MapPin :size="13" /><span>{{ row.place.name }}</span> · {{ postDistance(row.place.distance_m)
            }}<ChevronRight :size="13" />
          </RouterLink>
          <div class="prior" v-if="row.mine !== null && row.mine !== row.state">
            <span>你上次看到「{{ observed(row, row.mine) }}」</span>
            <button
              type="button"
              :disabled="writing"
              @click.stop="report(row.place.id, row.topic, null, row)"
            >
              撤回我的
            </button>
          </div>
          <div class="vote" @click.stop>
            <template v-if="confirming === row.revision">
              <button type="button" class="cancel" @click="confirming = ''">取消</button>
              <button
                type="button"
                class="change"
                :disabled="writing"
                @click="report(row.place.id, row.topic, !row.state, row)"
              >
                改为「{{ observed(row, !row.state) }}」
              </button>
            </template>
            <template v-else>
              <small :key="row.revision">{{ row.count }} 人看到</small>
              <button
                type="button"
                v-if="row.mine === row.state"
                :disabled="writing"
                @click="report(row.place.id, row.topic, null, row)"
              >
                <Undo2 :size="14" />撤回我的
              </button>
              <button
                type="button"
                v-else
                :disabled="writing"
                @click="report(row.place.id, row.topic, row.state, row)"
              >
                <Check :size="15" />我也看到了
              </button>
              <button type="button" :disabled="writing" @click="correct(row)">情况变了</button>
            </template>
          </div>
        </article>
      </div>
      <div v-else-if="!error" class="no-signals" role="status">
        <Radio :size="26" />
        <strong>{{ loading ? '正在查看…' : '这里暂时没有提醒' }}</strong>
        <span v-if="!loading">有空座、要排队、活动开场，路过时都可以顺手留一条。</span>
      </div>
      <RouterLink
        v-if="place && app.config.visits_enabled"
        class="ask"
        :to="{ path: '/visits/new', query: { place_id: place.id } }"
        >有具体问题？请路过的人帮我看看<ChevronRight :size="14"
      /></RouterLink>
    </div>
  </Modal>
</template>
<style scoped>
.signals-toggle,
.scope,
.topics,
.what,
.where,
.vote,
.vote button,
.notice,
.ask {
  display: flex;
  align-items: center;
}
.signals-toggle {
  gap: 4px;
  border-radius: 18px;
  padding: 3px 9px;
  color: var(--brand-strong);
  background: var(--soft);
  font-size: 13px;
  font-weight: 650;
  flex: none;
  white-space: nowrap;
  transition: transform 0.2s;
}
.signals-toggle:not(.local) {
  min-width: 110px;
  justify-content: center;
}
.signals-toggle:active {
  transform: scale(0.96);
}
.signals-toggle b {
  min-width: 18px;
  padding: 0 4px;
  background: var(--brand);
  color: white;
  font-size: 11px;
  border-radius: 10px;
  line-height: 18px;
  animation: appear 0.3s ease-out;
}
.signals-toggle.local {
  padding: 9px 10px;
  border-radius: 13px;
  width: 100%;
  min-height: 42px;
  gap: 6px;
}
.summary {
  font-weight: 500;
  font-size: 12px;
  margin-left: auto;
  overflow: hidden;
  text-overflow: ellipsis;
}
.signals {
  display: flex;
  flex-direction: column;
  min-height: 0;
  max-height: calc(88dvh - 105px - env(safe-area-inset-bottom));
  gap: 10px;
}
.signals.browsing {
  height: min(725px, 88dvh);
}
.scope {
  gap: 7px;
  flex: none;
}
.scope > div {
  flex: 1;
  min-width: 0;
}
.scope strong {
  display: block;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 16px;
}
.scope small,
.vote small,
time {
  color: var(--muted);
  font-size: 12px;
}
.scope .icon-btn {
  border: 0;
  background: var(--bg);
  width: 36px;
  min-height: 36px;
  height: 36px;
}
.signal-map {
  position: relative;
  overflow: hidden;
  flex: 1 0 clamp(167px, 24dvh, 233px);
  border-radius: 19px;
  isolation: isolate;
}
.signal-map :deep(.geo-canvas) {
  position: absolute;
  inset: 0;
}
.signal-map :deep(.place-tag) {
  display: none;
}
.signal-map :deep(.offline) {
  left: 5px;
  bottom: 5px;
  font-size: 10px;
  padding: 2px 6px;
}
.signal-map :deep(.pin-face.caution) {
  --pin: #ed8240;
  --badge: #ac501a;
}
.topics {
  flex: none;
  gap: 5px;
  overflow-x: auto;
  scrollbar-width: none;
}
.topics button {
  flex: none;
  border-radius: 17px;
  min-height: 34px;
  font-weight: 600;
  font-size: 13px;
  padding: 5px 11px;
  color: #56695e;
  background: var(--bg);
}
.topics button[aria-pressed='true'] {
  background: var(--ink);
  color: white;
}
.signals-list {
  flex: 0 1 auto;
  overflow: auto;
  overscroll-behavior: contain;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 8px;
  scrollbar-width: thin;
}
article {
  animation: signal-in 200ms ease-out;
  --tone: var(--brand-strong);
  --wash: #e3f6e9;
  --outline: #73b887;
  background: white;
  border: 1px solid var(--line);
  border-radius: 17px;
  padding: 9px 12px 5px;
  transition:
    background-color 0.16s,
    border-color 0.16s;
}
article.caution {
  --tone: #954312;
  --wash: #fff0df;
  --outline: #ea9653;
}
article.chosen {
  border-color: var(--outline);
  background: linear-gradient(110deg, var(--wash), white 94%);
}
.what {
  width: 100%;
  gap: 7px;
  line-height: 1.2;
  text-align: left;
}
.what i {
  display: grid;
  place-items: center;
  width: 33px;
  height: 33px;
  border-radius: 12px;
  background: var(--wash);
  color: var(--tone);
}
.chosen .what i {
  color: white;
  background: var(--tone);
}
.what b {
  font-size: 16px;
}
.sample {
  font-size: 11px;
  color: var(--muted);
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 2px 4px;
}
time {
  margin-left: auto;
  white-space: nowrap;
}
.where {
  width: fit-content;
  max-width: 100%;
  gap: 4px;
  color: #476556;
  font-weight: 550;
  font-size: 13px;
  min-height: 34px;
  white-space: nowrap;
}
.where span {
  overflow: hidden;
  text-overflow: ellipsis;
}
.where svg {
  flex: none;
}
.vote {
  gap: 6px;
  min-height: 39px;
  margin-top: 3px;
}
.prior button {
  color: var(--brand-strong);
  padding: 8px 5px;
  font-weight: 650;
}
.prior {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: #7d502e;
  font-size: 12px;
  margin: 4px 0;
}
.vote small {
  animation: appear 0.26s ease-out;
  margin-right: auto;
}
.vote button {
  justify-content: center;
  min-height: 35px;
  gap: 3px;
  color: var(--brand-strong);
  padding: 3px 10px;
  font-size: 13px;
  font-weight: 650;
  background: var(--soft);
  border-radius: 20px;
}
.vote button:last-child {
  color: #495c50;
  background: #f1f5f1;
}
.vote button.cancel {
  margin-left: auto;
  color: var(--muted);
  background: transparent;
}
.vote button.change {
  background: var(--ink);
  color: white;
}
.notice {
  margin: 0;
  padding: 4px 8px;
  font-size: 13px;
  justify-content: center;
  gap: 5px;
  color: var(--brand-strong);
  background: var(--soft);
  font-weight: 650;
  border-radius: 10px;
}
.notice.problem {
  color: var(--danger);
  background: #fff2ec;
}
.no-signals {
  display: grid;
  justify-items: center;
  text-align: center;
  gap: 7px;
  color: var(--brand-strong);
  padding: 22px 12px;
  background: var(--bg);
  border-radius: 18px;
  overflow: auto;
}
.no-signals span {
  font-size: 13px;
  color: var(--muted);
}
.ask {
  justify-content: center;
  gap: 4px;
  color: var(--brand-strong);
  font-size: 13px;
  font-weight: 600;
  min-height: 39px;
}
@keyframes signal-in {
  from {
    opacity: 0;
    transform: translateY(5px);
  }
}
@keyframes appear {
  from {
    transform: scale(0.72);
    opacity: 0;
  }
}
@media (max-width: 370px) {
  .signals-toggle {
    gap: 3px;
    font-size: 12px;
    padding-inline: 7px;
  }
  .signals-toggle:not(.local) {
    min-width: 84px;
  }
  .signals-toggle:not(.local) :deep(svg) {
    display: none;
  }
  article {
    padding: 7px 9px 4px;
  }
  .vote button {
    padding-inline: 7px;
    font-size: 12px;
  }
  .what b {
    font-size: 15px;
  }
  .what {
    gap: 5px;
  }
  .scope .btn {
    padding-inline: 10px;
  }
  .topics button {
    padding-inline: 9px;
  }
}
@media (max-height: 665px) {
  .signals {
    max-height: calc(94dvh - 87px - env(safe-area-inset-bottom));
    gap: 7px;
  }
  .signal-map {
    flex-basis: 167px;
  }
}
@media (max-height: 460px) {
  .signal-map {
    display: none;
  }
  .signals {
    max-height: calc(94dvh - 87px);
  }
}
</style>
