<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { ChevronRight, Image, ListFilter, MapPin, Map as MapIcon, X } from 'lucide-vue-next'
import { api } from '@/api/client'
import { useApp } from '@/store'
import type { FeedRecord, Place, Topic, User } from '@/types'
import type { MatePost } from '@/pages/mates/mates'
import MateCard from '@/pages/mates/MateCard.vue'
import Avatar from '@/components/Avatar.vue'
import Modal from '@/components/Modal.vue'
import RecordCard from '@/components/RecordCard.vue'
import QuestionCard from './QuestionCard.vue'
import { type Page, type Question, parentNames, placeKind } from './shared'
import { hasExpired, useExpiry } from '../records/expiry'

const props = defineProps<{
  scope: string
  q: string
  node?: string
  refreshKey?: number
  recordView?: 'now' | 'note' | 'review' | 'mine'
}>()
const journal = computed(() => props.recordView === 'mine' || props.recordView === 'now')
const emit = defineEmits<{ records: [items: FeedRecord[]] }>()
const app = useApp()
const results = ref<(Place | Question | FeedRecord | MatePost | Topic | User)[]>([])
const cursor = ref<string | null>(null)
const loading = ref(false)
const error = ref('')
const filtering = ref(false)
const defaults = { has_media: false, since: '', until: '', cost: '', wait: '' }
const applied = ref({ ...defaults })
const draft = ref({ ...defaults })
const filterCount = computed(
  () =>
    Object.values(applied.value)
      .filter((x) => x !== '')
      .filter((x) => x !== false).length,
)
let seq = 0
useExpiry(
  () => (props.scope === 'records' ? (results.value as FeedRecord[]) : []),
  () => {
    results.value = (results.value as FeedRecord[]).filter((record) => !hasExpired(record))
    load()
  },
  () => load(),
)

async function load(more = false) {
  const current = ++seq
  loading.value = true
  error.value = ''
  if (!more) {
    results.value = []
    cursor.value = null
  }
  const params = new URLSearchParams({ scope: props.scope, q: props.q.trim() })
  if (props.node) params.set('node_id', props.node)
  if (cursor.value) params.set('cursor', cursor.value)
  if (journal.value) {
    params.set('scope', props.recordView === 'mine' ? 'mine' : 'public')
    if (props.recordView === 'now') params.set('recent', 'true')
  } else if (props.scope === 'records') {
    if (props.recordView) params.set('record_kind', props.recordView)
    const f = applied.value
    if (f.has_media) params.set('has_media', 'true')
    if (f.since) params.set('since', f.since)
    if (f.until) params.set('until', f.until)
    if (f.cost !== '') params.set('max_cost_minor', String(Math.round(Number(f.cost) * 100)))
    if (f.wait !== '') params.set('max_wait_min', String(f.wait))
  }
  try {
    const data = await api<Page<(typeof results.value)[number]>>(
      (journal.value ? '/records?' : '/search?') + params,
    )
    if (current !== seq) return
    results.value = more ? results.value.concat(data.items) : data.items
    cursor.value = data.next_cursor
    if (
      !more &&
      props.scope === 'records' &&
      !props.recordView &&
      props.node &&
      !props.q &&
      !filterCount.value
    )
      emit('records', data.items as FeedRecord[])
  } catch (e) {
    if (current === seq) error.value = (e as Error).message
  } finally {
    if (current === seq) loading.value = false
  }
}
function apply(clear = false) {
  applied.value = clear ? { ...defaults } : { ...draft.value }
  filtering.value = false
  load()
}
watch(
  () => [props.scope, props.q, props.node, props.refreshKey, app.me?.id, props.recordView],
  () => load(),
  { immediate: true },
)
onUnmounted(() => seq++)
</script>

<template>
  <div class="stack results">
    <div v-if="scope === 'records' && !journal" class="row wrap">
      <button
        class="chip"
        :class="{ active: applied.has_media }"
        @click="
          () => {
            applied.has_media = !applied.has_media
            load()
          }
        "
      >
        <Image :size="15" /> 只看有图
      </button>
      <button
        class="chip"
        @click="
          () => {
            draft = { ...applied }
            filtering = true
          }
        "
      >
        <ListFilter :size="15" /> 日期与体验
      </button>
      <button v-if="filterCount" class="chip" @click="apply(true)">重置<X :size="14" /></button>
    </div>
    <template v-if="scope === 'places'">
      <div v-for="item in results as Place[]" :key="item.id" class="card between row result-place">
        <RouterLink :to="'/places/' + item.id" class="row grow">
          <span class="node-icon"><MapPin :size="22" /></span>
          <span class="grow"
            ><b>{{ item.name }}</b
            ><small>{{ parentNames(item) || placeKind[item.kind] }}</small></span
          >
        </RouterLink>
        <RouterLink :to="{ path: '/home/discover', query: { node_id: item.id } }" class="chip"
          ><MapIcon :size="15" />地图</RouterLink
        >
      </div>
    </template>
    <template v-else-if="scope === 'records'">
      <RecordCard v-for="item in results as FeedRecord[]" :key="item.id" :record="item" />
    </template>
    <template v-else-if="scope === 'questions'">
      <QuestionCard v-for="item in results as Question[]" :key="item.id" :question="item" />
    </template>
    <template v-else-if="scope === 'mates'">
      <MateCard v-for="item in results as MatePost[]" :key="item.id" :entry="item" />
    </template>
    <template v-else-if="scope === 'users'">
      <RouterLink v-for="u in results as User[]" :key="u.id" :to="'/users/' + u.id" class="card row"
        ><Avatar :user="u" /><b>{{ u.display_name }}</b
        ><small>@{{ u.handle }}</small
        ><span class="grow" /><ChevronRight :size="18"
      /></RouterLink>
    </template>
    <template v-else-if="scope === 'topics'">
      <RouterLink
        v-for="topic in results as Topic[]"
        :key="topic.name"
        :to="{ path: '/search', query: { scope: 'records', q: topic.name } }"
        class="card row"
        ><b># {{ topic.name }}</b
        ><span class="grow" /><span class="muted small">查看相关足迹</span><ChevronRight :size="18"
      /></RouterLink>
    </template>
    <div v-if="loading" role="status" class="empty">正在查找…</div>
    <div v-else-if="error" class="empty">
      <p>{{ error }}</p>
      <button class="btn" @click="load()">重试</button>
    </div>
    <button v-else-if="cursor" class="btn" @click="load(true)">加载更多</button>
    <div v-else-if="!results.length" class="empty"><slot name="empty">暂时没有相关内容</slot></div>
    <Modal v-model="filtering" title="筛选记录">
      <form class="stack" @submit.prevent="apply()">
        <label class="field"
          >从哪天起<input type="date" v-model="draft.since" :max="draft.until || undefined"
        /></label>
        <label class="field"
          >截至哪天<input type="date" v-model="draft.until" :min="draft.since || undefined"
        /></label>
        <label class="field"
          >人均上限（元）<input type="number" v-model="draft.cost" min="0" step="0.01" placeholder="不限"
        /></label>
        <label class="field"
          >等候上限（分钟）<input type="number" v-model="draft.wait" min="0" step="1" placeholder="不限"
        /></label>
        <div class="row">
          <button type="button" class="btn" @click="apply(true)">重置</button
          ><button class="btn primary grow">筛选</button>
        </div>
      </form>
    </Modal>
  </div>
</template>

<style scoped>
.results {
  overflow-wrap: anywhere;
}
.result-place {
  padding: 14px 16px;
  transition: border-color 0.18s;
}
.result-place:hover,
a.card:hover {
  border-color: #a4cfae;
}
.result-place .grow:hover {
  color: var(--brand);
}
.result-place small {
  display: block;
  color: var(--muted);
  margin-top: 2px;
}
.result-place a {
  min-width: 0;
}
.result-place .chip {
  flex: none;
}
.node-icon {
  display: grid;
  place-items: center;
  flex: none;
  background: var(--soft);
  color: var(--brand);
  width: 44px;
  height: 44px;
  border-radius: 50% 50% 50% 26%;
}
</style>
