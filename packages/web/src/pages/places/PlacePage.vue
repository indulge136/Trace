<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Bell,
  BellRing,
  ChevronRight,
  LockKeyhole,
  Map,
  MessageCircleQuestion,
  PencilLine,
  Search,
} from 'lucide-vue-next'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import type { FeedRecord, Page, Place } from '@/types'
import MateSuggestion from '@/components/MateSuggestion.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import { placeKind, type PlaceDetails, update } from './shared'
import FavoriteButton from '@/components/FavoriteButton.vue'
import ReportButton from '@/components/ReportButton.vue'
import Modal from '@/components/Modal.vue'
import PublicResults from './PublicResults.vue'

const route = useRoute()
const router = useRouter()
const app = useApp()
const place = ref<PlaceDetails>()
const publicRecords = ref<FeedRecord[]>([])
const parentPlace = ref<Place | null>(null)
const subscribed = ref(false)
const error = ref('')
const saving = ref(false)
const correction = ref('')
const name = ref('')
const description = ref('')
const modal = ref(false)
const search = ref('')
const tabs = [
  { key: 'records', label: '公开足迹', placeholder: '搜索这里的足迹和体验' },
  { key: 'questions', label: '问答', placeholder: '搜索这里的问题与回答' },
]
const current = computed(() => tabs.find((t) => t.key === route.query.tab) ?? tabs[0])
const uid = computed(() => String(route.params.id))
const isPrivate = computed(() => place.value?.scope === 'private')
const keyword = computed(() => route.query.q?.toString().trim() || '')
const business = ref<{address: string; hours: string}>()
const fetchingBusiness = ref(false)
async function loadBusiness() {
  const id = uid.value
  fetchingBusiness.value = true
  try {
    const result = await post<{address: string; hours: string}>('/maps/places/' + id)
    if (uid.value === id) business.value = result
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    fetchingBusiness.value = false
  }
}
const childLimit = ref(6)
let generation = 0
let timer: ReturnType<typeof setTimeout>

function switchTab(key: string) {
  clearTimeout(timer)
  search.value = ''
  router.replace({ query: { tab: key } })
}
function runSearch() {
  clearTimeout(timer)
  router.replace({ query: { tab: current.value.key, q: search.value.trim() || undefined } })
}
function schedule() {
  clearTimeout(timer)
  timer = setTimeout(runSearch, 320)
}
async function load() {
  const n = ++generation
  error.value = ''
  subscribed.value = false
  modal.value = false
  correction.value = ''
  place.value = undefined
  business.value = undefined
  publicRecords.value = []
  try {
    const data = await api<PlaceDetails>('/places/' + uid.value)
    if (generation !== n) return
    place.value = data
    parentPlace.value = data.path?.at(-2) || null
    name.value = data.name
    description.value = data.description
    // The default view already loads these records in PublicResults.
    if (data.scope === 'public' && (current.value.key !== 'records' || keyword.value)) {
      api<Page<FeedRecord>>('/search?scope=records&node_id=' + data.id)
        .then(({ items }) => {
          if (generation === n) publicRecords.value = items
        })
        .catch(() => {})
    }
    if (app.me && data.scope === 'public') {
      const response = await api('/subscriptions?node_id=' + data.id)
      if (generation === n) subscribed.value = !!response.items.length
    }
  } catch (e) {
    if (generation === n) error.value = (e as Error).message
  }
}
async function manage(action: 'save' | 'follow' | 'delete' | 'publish') {
  if (!app.requireLogin() || !place.value || saving.value) return
  const item = place.value
  if (action === 'delete' && !(await app.confirm('移除这个私人地点？以前记录中的这个位置会同时移除。')))
    return
  if (
    action === 'publish' &&
    !(await app.confirm('将这个地点的名称、描述、上级区域和坐标作为新条目加入公共目录？'))
  )
    return
  saving.value = true
  try {
    if (action === 'follow') {
      await api('/subscriptions/places/' + item.id, { method: subscribed.value ? 'DELETE' : 'PUT' })
      subscribed.value = !subscribed.value
      app.toast(subscribed.value ? '已关注，有新问题时将收到提醒' : '已取消关注')
    } else if (action === 'delete') {
      await update('/places/' + item.id, 'DELETE', item.version)
      router.replace('/me/places')
    } else if (action === 'publish') {
      const created = await post('/places', {
        name: item.name,
        description: item.description,
        scope: 'public',
        kind: 'place',
        parent_id: item.parent_id,
        lat: item.lat,
        lon: item.lon,
      })
      app.toast('已加入公共目录，个人足迹仍按原范围展示')
      router.replace('/places/' + created.id)
    } else if (isPrivate.value) {
      await update('/places/' + item.id, 'PATCH', item.version, {
        name: name.value,
        description: description.value,
        parent_id: parentPlace.value?.id || null,
      })
      modal.value = false
      await load()
    } else {
      await post('/places/' + item.id + '/corrections', { body: correction.value.trim() })
      correction.value = ''
      modal.value = false
      app.toast('已提交地点纠错')
    }
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    saving.value = false
  }
}
watch([uid, () => app.me?.id], load, { immediate: true })
watch(
  keyword,
  (value) => {
    search.value = value
  },
  { immediate: true },
)
onUnmounted(() => {
  generation++
  clearTimeout(timer)
})
</script>

<template>
  <section class="page stack">
    <div v-if="error" class="empty">
      <p>{{ error }}</p>
      <RouterLink to="/search" class="btn">返回搜索</RouterLink>
    </div>
    <div v-else-if="!place" class="empty" role="status">正在加载地点…</div>
    <template v-else>
      <nav class="row wrap small muted" aria-label="地点层级">
        <RouterLink v-if="isPrivate" to="/me/places">私人地点簿</RouterLink>
        <RouterLink v-else to="/home/discover">发现</RouterLink>
        <template v-for="parent in place.path?.slice(0, -1)" :key="parent.id">
          <ChevronRight :size="14" /><RouterLink :to="'/places/' + parent.id">{{ parent.name }}</RouterLink>
        </template>
      </nav>
      <div class="card place-header stack">
        <div class="row between">
          <h1>{{ place.name }}</h1>
          <span v-if="isPrivate" class="pill row"><LockKeyhole :size="14" />仅自己</span>
          <div v-else class="row">
            <FavoriteButton kind="place" :id="place.id" /><ReportButton kind="place" :id="place.id" />
          </div>
        </div>
        <p v-if="place.description" class="muted text">{{ place.description }}</p>
        <div v-if="place.amap_linked && app.config.amap_services" class="small muted">
          <button v-if="!business" class="chip" :disabled="fetchingBusiness" @click="loadBusiness">
            {{ fetchingBusiness ? '查询中…' : '查看高德地址与营业时间' }}
          </button>
          <p v-else>高德地图 · {{ business.address || '暂无地址' }} · {{ business.hours || '暂无营业时间' }}</p>
        </div>
        <p v-if="place.aliases.length" class="muted small">也叫 {{ place.aliases.join('、') }}</p>
        <div class="row wrap">
          <RouterLink class="btn" :to="{ path: '/record', query: { node_id: place.id } }"
            ><PencilLine :size="17" />记一笔</RouterLink
          >
          <RouterLink v-if="place.kind === 'place'" class="btn" :to="{ path: '/me/capsules', query: { write: place.id } }">写时光胶囊</RouterLink>
          <template v-if="!isPrivate">
            <template v-if="app.config.visits_enabled && place.kind === 'place'">
              <RouterLink class="btn" :to="{path:'/visits/new',query:{place_id:place.id}}">帮我看看</RouterLink>
              <RouterLink class="btn" :to="{path:'/visits',query:{place_id:place.id}}">这里的求助</RouterLink>
            </template>
            <RouterLink
              class="btn primary"
              :to="{ path: '/questions/new', query: { node_id: place.id, q: keyword || undefined } }"
              ><MessageCircleQuestion :size="17" />提个问题</RouterLink
            >
            <RouterLink class="btn" :to="{ path: '/home/discover', query: { node_id: place.id } }"
              ><Map :size="17" />看地图</RouterLink
            >
          </template>
          <button v-else class="btn" :disabled="saving" @click="manage('publish')">加入公共目录</button>
        </div>
        <div class="row wrap small">
          <button
            v-if="!isPrivate"
            class="chip"
            :class="{ active: subscribed }"
            :disabled="saving"
            @click="manage('follow')"
          >
            <BellRing v-if="subscribed" :size="15" /><Bell v-else :size="15" />{{
              subscribed ? '已关注新问题' : '关注新问题'
            }}
          </button>
          <button class="chip" @click="modal = app.requireLogin()">
            {{ isPrivate ? '编辑地点' : '地点纠错' }}
          </button>
          <button v-if="isPrivate" class="btn danger sm" :disabled="saving" @click="manage('delete')">
            移除
          </button>
        </div>
        <MateSuggestion v-if="!isPrivate" :place="place" :records="publicRecords" />
      </div>
      <template v-if="!isPrivate">
        <div v-if="place.children.length" class="row wrap">
          <RouterLink
            v-for="child in place.children.slice(0, childLimit)"
            :key="child.id"
            class="chip"
            :to="'/places/' + child.id"
            >{{ child.name }}<ChevronRight :size="14"
          /></RouterLink>
          <button v-if="childLimit < place.children.length" class="chip" @click="childLimit += 12">
            更多
          </button>
        </div>
        <div class="tabs">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            :class="{ active: current.key === tab.key }"
            @click="switchTab(tab.key)"
          >
            {{ tab.label }}
          </button>
        </div>
        <form class="row" @submit.prevent="runSearch">
          <input
            v-model="search"
            type="search"
            class="grow"
            :placeholder="current.placeholder"
            @input="schedule"
            @compositionend="schedule"
          />
          <button class="icon-btn" title="搜索" aria-label="搜索"><Search :size="20" /></button>
        </form>
        <div v-if="search.trim() !== keyword" class="empty" role="status">正在查找…</div>
        <PublicResults
          v-show="search.trim() === keyword"
          :scope="current.key"
          :q="keyword"
          :node="place.id"
          @records="publicRecords = $event"
        >
          <template #empty>
            <p>{{ keyword ? '没有找到与「' + keyword + '」相关的内容' : '这里还没有' + current.label }}</p>
            <RouterLink
              v-if="current.key === 'questions'"
              class="btn primary"
              :to="{ path: '/questions/new', query: { node_id: place.id, q: keyword || undefined } }"
              >问问去过的人</RouterLink
            >
            <RouterLink v-else class="btn primary" :to="{ path: '/record', query: { node_id: place.id } }"
              >记录这里的体验</RouterLink
            >
          </template>
        </PublicResults>
      </template>
      <Modal v-model="modal" :title="isPrivate ? '编辑私人地点' : '提交地点纠错'">
        <form class="stack" @submit.prevent="manage('save')">
          <template v-if="isPrivate">
            <label class="field">名称<input v-model="name" maxlength="100" required /></label>
            <div class="field">
              所属城市或区域<PlacePicker
                v-model="parentPlace"
                parent-only
                public-only
                placeholder="选择或新建上级地区"
              />
            </div>
            <label class="field">描述<textarea v-model="description" maxlength="1000" rows="3" /></label>
          </template>
          <label v-else class="field"
            >{{ placeKind[place.kind] }} · {{ place.name
            }}<textarea
              v-model="correction"
              rows="4"
              maxlength="1000"
              placeholder="哪里有误？请提供正确名称、位置等信息"
              required
            />
          </label>
          <button class="btn primary" :disabled="saving || !(isPrivate ? name : correction).trim()">
            {{ isPrivate ? '保存' : '提交纠错' }}
          </button>
        </form>
      </Modal>
    </template>
  </section>
</template>

<style scoped>
.place-header {
  overflow-wrap: anywhere;
}
.place-header h1 {
  font-size: 24px;
  line-height: 1.4;
  margin: 0;
}
.place-header p {
  margin: 0;
  line-height: 1.7;
}
.place-header .btn {
  flex: 0 0 auto;
}
nav a:hover {
  color: var(--brand);
}
form input {
  min-width: 0;
}
</style>
