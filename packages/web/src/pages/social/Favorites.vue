<script setup lang="ts">
import { ref, watch, type Component } from 'vue'
import { Bookmark, Footprints, MapPin, MessageCircleQuestion, UsersRound, X } from 'lucide-vue-next'
import { api } from '@/api/client'
import { useApp } from '@/store'
import Panel from './Panel.vue'
import { dateTime, targetLabels, useAction } from './common'
type Item = {
  kind: string
  target_id: string
  created_at: string
  target: { title?: string; name?: string; body?: string } | null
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
const cursor = ref<string | null>(null)
const { run, busy, error } = useAction()
let seq = 0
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
          <h3 class="soc-ell">{{ row.target.name || row.target.title || row.target.body || '图片记录' }}</h3>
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
