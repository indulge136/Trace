<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ChevronRight, LockKeyhole, Plus, Search } from 'lucide-vue-next'
import { api } from '@/api/client'
import { useApp } from '@/store'
import type { Page, Place } from '@/types'
import PlacePicker from '@/components/PlacePicker.vue'
import { parentNames } from './shared'

const app = useApp()
const router = useRouter()
const picker = ref<InstanceType<typeof PlacePicker>>()
const q = ref('')
const rows = ref<Place[]>([])
const cursor = ref<string | null>(null)
const loading = ref(false)
const error = ref('')
let generation = 0

async function load(more = false) {
  const task = ++generation
  if (!app.requireLogin()) return
  loading.value = true
  error.value = ''
  const params = new URLSearchParams({ scope: 'private', q: q.value.trim() })
  if (more && cursor.value) params.set('cursor', cursor.value)
  try {
    const result = await api<Page<Place>>('/places?' + params)
    if (task !== generation) return
    rows.value = more ? rows.value.concat(result.items) : result.items
    cursor.value = result.next_cursor
  } catch (e) {
    if (task === generation) error.value = (e as Error).message
  } finally {
    if (task === generation) loading.value = false
  }
}
watch(
  [q, () => app.me?.id],
  (_, old, onCleanup) => {
    generation++
    rows.value = []
    cursor.value = null
    loading.value = true
    const timer = window.setTimeout(load, old.length ? 240 : 0)
    onCleanup(() => clearTimeout(timer))
  },
  { immediate: true },
)
onBeforeUnmount(() => generation++)
</script>

<template>
  <section class="page stack">
    <header class="page-title mobile-toolbar">
      <h1>私人地点簿</h1>
      <button class="btn primary" @click="picker?.openCreate(q.trim())">
        <Plus :size="17" />添加私人地点
      </button>
    </header>
    <div class="row">
      <Search :size="19" /><input type="search" v-model="q" placeholder="搜索我的私人地点" />
    </div>
    <RouterLink v-for="place in rows" :key="place.id" class="card row" :to="'/places/' + place.id">
      <LockKeyhole :size="18" />
      <div class="grow">
        <b>{{ place.name }}</b>
        <div class="small muted">{{ parentNames(place) || place.description }}</div>
      </div>
      <ChevronRight :size="18" />
    </RouterLink>
    <div v-if="loading" class="empty" role="status">正在查找…</div>
    <div v-else-if="error" class="empty">
      <p>{{ error }}</p>
      <button class="btn" @click="load()">重试</button>
    </div>
    <button v-else-if="cursor" class="btn" @click="load(true)">加载更多</button>
    <div v-else-if="!rows.length" class="empty card">
      <LockKeyhole :size="28" />
      <p>
        {{
          q.trim() ? '没有找到这个名称' : '把常去的位置存在这里，记足迹时可以直接选。只有你能看到这些地点。'
        }}
      </p>
    </div>
    <PlacePicker
      ref="picker"
      :model-value="null"
      private-only
      modal-only
      @update:model-value="$event && router.push('/places/' + $event.id)"
    />
  </section>
</template>
