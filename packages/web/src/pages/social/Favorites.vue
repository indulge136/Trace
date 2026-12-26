<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch, type Component } from 'vue'
import { Bookmark, Footprints, MapPin, MessageCircleQuestion, UsersRound, X } from 'lucide-vue-next'
import { api } from '@/api/client'
import { useApp } from '@/store'
import { useExpiry, hasExpired } from '../records/expiry'
import { recordPreview } from '../records/shared'
import Panel from './Panel.vue'
import { dateTime, targetLabels, useAction } from './common'
type Item = {
  kind: string
  target_id: string
  created_at: string
  target: {
    title?: string
    name?: string
    body?: string
    voice_ms?: number | null
    place?: { name: string } | null
    media_ids?: string[]
    expires_at?: string | null
    expired?: boolean
    author?: { id: string }
  } | null
}
const app = useApp()
const tab = ref('favorites')
const tabs: Record<string, string> = { favorites: '收藏', subscriptions: '关注的地点' }
const icons: Record<string, Component> = {
  place: MapPin,
  question: MessageCircleQuestion,
  mate: UsersRound,
  record: Footprints,
}
const links: Record<string, string> = {
  place: 'places',
  question: 'questions',
  mate: 'mates',
  record: 'records',
}
const list = ref<Item[]>([])
useExpiry(
  () => list.value.flatMap(({ kind, target }) => (kind === 'record' && target ? [target] : [])),
  () => {
    for (const row of list.value) {
      if (row.kind !== 'record' || !row.target || !hasExpired(row.target)) continue
      if (row.target.author?.id === app.me?.id) row.target.expired = true
      else row.target = null
    }
  },
)
const cursor = ref<string | null>(null)
const { run, busy, error } = useAction()
let seq = 0
let resumeTimer = 0
async function recheck(row: Item, round: number) {
  const target = row.target
  if (row.kind !== 'record' || !target?.expires_at || target.author?.id === app.me?.id || hasExpired(target))
    return
  const id = encodeURIComponent(row.target_id)
  const page = await api<{ items: Item[] }>('/favorites?kind=record&target_id=' + id)
  // A timer may already have withdrawn this target while the request was in flight.
  if (round === resumeTimer && row.target === target) row.target = page.items[0]?.target ?? null
}
function resume() {
  clearTimeout(resumeTimer)
  if (document.hidden || tab.value !== 'favorites' || !app.me) return
  // Switching back can dispatch both focus and visibilitychange. Keep all loaded pages in place.
  resumeTimer = window.setTimeout(() => {
    if (document.hidden || tab.value !== 'favorites' || !app.me) return
    void Promise.allSettled(list.value.map((row) => recheck(row, resumeTimer)))
  }, 80)
}
onMounted(() => {
  window.addEventListener('focus', resume)
  document.addEventListener('visibilitychange', resume)
})
onBeforeUnmount(() => {
  clearTimeout(resumeTimer)
  window.removeEventListener('focus', resume)
  document.removeEventListener('visibilitychange', resume)
})
async function load(more = false) {
  const key = ++seq
  if (!app.me) return
  const data = await api('/' + tab.value + (more && cursor.value ? '?cursor=' + cursor.value : ''))
  if (key !== seq) return
  const items =
    tab.value === 'subscriptions'
      ? data.items.map((row: { node_id: string; node: Item['target']; created_at: string }) => ({
          kind: 'place',
          target_id: row.node_id,
          target: row.node,
          created_at: row.created_at,
        }))
      : data.items
  list.value = more ? [...list.value, ...items] : items
  cursor.value = data.next_cursor
}
watch(
  [tab, () => app.me?.id],
  () => {
    list.value = []
    cursor.value = null
    load().catch((e) => {
      error.value = e.message
    })
  },
  { immediate: true },
)
async function remove(row: Item) {
  const source = tab.value === 'favorites' ? '/favorites/' + row.kind : '/subscriptions/places'
  if (!(await app.confirm(tab.value === 'favorites' ? '从收藏中移除？' : '取消对这个地点的关注？'))) return
  run(async () => {
    await api(source + '/' + row.target_id, { method: 'DELETE' })
    await load()
  })
}
</script>
<template>
  <Panel title="收藏与关注" back="/me" :error="error">
    <nav class="soc-tabs">
      <button
        v-for="(label, k) in tabs"
        :key="k"
        :aria-current="k === tab ? 'page' : undefined"
        @click="tab = k"
      >
        {{ label }}
      </button>
    </nav>
    <section class="soc-card soc-list">
      <div v-if="!list.length" class="soc-blank">
        <Bookmark />
        <p>暂时没有{{ tabs[tab] }}</p>
        <RouterLink class="soc-btn" to="/home/discover">探索附近</RouterLink>
      </div>
      <div class="soc-row" v-for="row in list" :key="row.kind + row.target_id">
        <span class="kind" :class="row.kind"><component :is="icons[row.kind] || Bookmark" :size="20" /></span>
        <RouterLink v-if="row.target" :to="'/' + links[row.kind] + '/' + row.target_id" class="soc-grow">
          <h3 class="soc-ell">
            {{
              row.target.name ||
              row.target.title ||
              recordPreview(row.target, row.target.place?.name || '足迹')
            }}
          </h3>
          <p class="soc-muted">{{ targetLabels[row.kind] }} · {{ dateTime(row.created_at) }}</p>
        </RouterLink>
        <span v-else class="soc-grow soc-muted">内容暂时无法查看</span>
        <button class="soc-icon" :disabled="busy" @click="remove(row)" aria-label="移除"><X /></button>
      </div>
    </section>
    <button v-if="cursor" class="soc-btn" :disabled="busy" @click="run(() => load(true))">加载更多</button>
  </Panel>
</template>

<style scoped>
.kind {
  width: 42px;
  height: 42px;
  border-radius: 15px;
  display: grid;
  place-items: center;
  background: var(--soft);
  color: var(--brand);
}
.place {
  background: #fff1be;
  color: #875411;
}
.mate {
  background: #ffe4d6;
  color: #af4522;
}
.soc-list + .soc-btn {
  margin: 16px auto;
}
</style>
