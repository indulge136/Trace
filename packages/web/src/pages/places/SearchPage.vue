<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Plus, Search } from 'lucide-vue-next'
import { useApp } from '@/store'
import MapSearch from '@/components/MapSearch.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import PublicResults from './PublicResults.vue'

const route = useRoute()
const app = useApp()
const router = useRouter()
const q = ref('')
const picker = ref<InstanceType<typeof PlacePicker>>()
const tabs = [
  { id: 'places', label: '地点', tip: '搜城市、区域、地点或别名' },
  { id: 'records', label: '足迹', tip: '搜索公开足迹、体验和标签' },
  { id: 'questions', label: '问答', tip: '搜索问题和回答' },
  { id: 'mates', label: '搭子', tip: '想一起做什么？' },
  { id: 'topics', label: '主题', tip: '搜索感兴趣的主题' },
  { id: 'users', label: '用户', tip: '输入完整用户号' },
]
const active = computed(() => tabs.find((t) => t.id === route.query.scope) ?? tabs[0])
const keyword = computed(() => route.query.q?.toString().trim() || '')
let timer: ReturnType<typeof setTimeout>
watch(
  keyword,
  (value) => {
    q.value = value
  },
  { immediate: true },
)
function submit(scope = active.value.id) {
  clearTimeout(timer)
  router.replace({ path: '/search', query: { scope, q: q.value.trim() || undefined } })
}
function schedule() {
  clearTimeout(timer)
  timer = setTimeout(() => submit(), 300)
}
function choose() {
  picker.value?.openCreate(q.value.trim())
}
onUnmounted(() => clearTimeout(timer))
</script>

<template>
  <section class="page stack">
    <header class="page-title">
      <h1>搜索</h1>
      <div v-if="active.id === 'places'" class="row">
        <RouterLink v-if="app.me" class="btn sm" to="/me/places">私人地点簿</RouterLink>
        <button class="btn sm" @click="choose"><Plus :size="16" />补录地点</button>
      </div>
    </header>
    <form class="row" @submit.prevent="submit()">
      <input
        type="search"
        class="grow"
        v-model="q"
        @input="schedule"
        @compositionend="schedule"
        :placeholder="active.tip"
        aria-label="搜索关键词"
        autofocus
      />
      <button class="btn primary" aria-label="搜索"><Search :size="19" />搜索</button>
    </form>
    <nav class="row wrap" aria-label="搜索范围">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        class="chip"
        :class="{ active: active.id === tab.id }"
        @click="submit(tab.id)"
      >
        {{ tab.label }}
      </button>
    </nav>
    <div v-if="q.trim() !== keyword" class="empty" role="status">正在查找…</div>
    <MapSearch v-if="active.id === 'places'" :query="q" nearby @choose="picker?.suggest($event)" />
    <PublicResults v-show="q.trim() === keyword" :scope="active.id" :q="keyword">
      <template #empty>
        <p v-if="active.id === 'users' && !keyword">输入完整用户号查找朋友</p>
        <p v-else>
          {{ keyword ? '没有找到「' + keyword + '」相关的' + active.label : '还没有' + active.label }}
        </p>
        <button v-if="active.id === 'places'" class="btn" @click="choose">新增地点</button>
        <RouterLink
          v-if="active.id === 'questions'"
          :to="{ path: '/questions/new', query: { q: keyword } }"
          class="btn primary"
          >提出问题</RouterLink
        >
        <RouterLink v-if="active.id === 'mates'" to="/mates/new" class="btn primary">发个需求</RouterLink>
      </template>
    </PublicResults>
    <PlacePicker
      ref="picker"
      :model-value="null"
      modal-only
      @update:model-value="$event && router.push('/places/' + $event.id)"
    />
  </section>
</template>

<style scoped>
form input {
  min-width: 0;
  flex: 1;
}
form button {
  flex: none;
}
</style>
