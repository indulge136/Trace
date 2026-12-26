<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Bell,
  BellRing,
  ChevronRight,
  LockKeyhole,
  Mail,
  Map,
  MapPin,
  SearchCheck,
  Store,
  MessageCircleQuestion,
  PencilLine,
  Search,
  Radio,
} from 'lucide-vue-next'
import { api, mediaUrl, post, serverNow } from '@/api/client'
import { useApp } from '@/store'
import type { FeedRecord, Page, Place } from '@/types'
import MateSuggestion from '@/components/MateSuggestion.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import { placeKind, type PlaceDetails, update } from './shared'
import FavoriteButton from '@/components/FavoriteButton.vue'
import ReportButton from '@/components/ReportButton.vue'
import Modal from '@/components/Modal.vue'
import PublicResults from './PublicResults.vue'
import { hasExpired, useExpiry } from '../records/expiry'

const route = useRoute()
const router = useRouter()
const app = useApp()
const place = ref<PlaceDetails>()
const publicRecords = ref<FeedRecord[]>([])
const coverId = computed(() => publicRecords.value.find((record) => record.media_ids.length)?.media_ids[0])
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
  { key: 'now', label: '此刻', placeholder: '搜索近 24 小时发布的动态' },
  { key: 'note', label: '足迹', placeholder: '搜索大家的足迹' },
  { key: 'review', label: '探店', placeholder: '搜索探店体验' },
  { key: 'mine', label: '我的回忆', placeholder: '搜索我在这里的记录' },
  { key: 'questions', label: '问答', placeholder: '搜索这里的问题与回答' },
] as const
const current = computed(() => {
  if (isPrivate.value) return tabs[3]
  const tab = tabs.find((t) => t.key === route.query.tab)
  if (tab) return tab
  if (publicRecords.value.some((r) => r.published_at && serverNow() - Date.parse(r.published_at) < 86400000))
    return tabs[0]
  if (publicRecords.value[0]?.kind === 'review') return tabs[2]
  return tabs[1]
})
const uid = computed(() => String(route.params.id))
const isPrivate = computed(() => place.value?.scope === 'private')
const keyword = computed(() => route.query.q?.toString().trim() || '')
const business = ref<{ address: string; hours: string }>()
const fetchingBusiness = ref(false)
async function loadBusiness() {
  const id = uid.value
  fetchingBusiness.value = true
  try {
    const result = await post<{ address: string; hours: string }>('/maps/places/' + id)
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
  if (key === 'mine' && !app.requireLogin()) return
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
async function loadPreview() {
  const n = generation
  publicRecords.value = publicRecords.value.filter((item) => !hasExpired(item))
  const posts = await api<Page<FeedRecord>>('/search?scope=records&node_id=' + uid.value).catch(() => null)
  if (generation === n) publicRecords.value = posts?.items ?? []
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
    parentPlace.value = data.path?.at(-2) || null
    name.value = data.name
    description.value = data.description
    if (data.scope === 'public') {
      await loadPreview()
      if (generation !== n) return
    }
    place.value = data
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
useExpiry(() => publicRecords.value, loadPreview, loadPreview)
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
        <div class="row place-intro">
          <div class="place-photo" aria-hidden="true">
            <img v-if="coverId" :src="mediaUrl(coverId, true)" alt="" />
            <MapPin v-else :size="29" />
          </div>
          <div class="grow">
            <h1>{{ place.name }}</h1>
            <p v-if="place.aliases.length" class="muted small">也叫 {{ place.aliases.join('、') }}</p>
          </div>
          <span v-if="isPrivate" class="pill row"><LockKeyhole :size="14" />仅自己</span>
          <div v-else class="row tools">
            <FavoriteButton kind="place" :id="place.id" /><ReportButton kind="place" :id="place.id" />
          </div>
        </div>
        <p v-if="place.description" class="muted text">{{ place.description }}</p>
        <div v-if="place.amap_linked && app.config.amap_services" class="small muted">
          <button v-if="!business" class="chip" :disabled="fetchingBusiness" @click="loadBusiness">
            {{ fetchingBusiness ? '查询中…' : '查看高德地址与营业时间' }}
          </button>
          <p v-else>
            高德地图 · {{ business.address || '暂无地址' }} · {{ business.hours || '暂无营业时间' }}
          </p>
        </div>
        <div class="row wrap primary-actions">
          <RouterLink class="btn" :to="{ path: '/record', query: { node_id: place.id } }"
            ><PencilLine :size="17" />记一笔</RouterLink
          >
          <RouterLink
            v-if="place.kind === 'place'"
            class="btn"
            :to="{ path: '/me/capsules', query: { write: place.id } }"
            ><Mail :size="17" />写时光胶囊</RouterLink
          >
          <template v-if="!isPrivate">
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
        <div v-if="!isPrivate && app.config.visits_enabled && place.kind === 'place'" class="row visit-links">
          <RouterLink :to="{ path: '/visits/new', query: { place_id: place.id } }"
            ><SearchCheck :size="17" />帮我看看</RouterLink
          >
          <RouterLink :to="{ path: '/visits', query: { place_id: place.id } }"
            ><Store :size="17" />这里的求助</RouterLink
          >
        </div>
        <div class="row wrap small place-options">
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
          <button class="edit-link" @click="modal = app.requireLogin()">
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
      </template>
      <div v-if="!isPrivate" class="tabs place-tabs" aria-label="地点内容">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          :class="{ active: current.key === tab.key }"
          :aria-pressed="current.key === tab.key"
          @click="switchTab(tab.key)"
        >
          {{ tab.label }}
        </button>
      </div>
      <section class="place-stream stack" :key="current.key">
        <div v-if="current.key === 'now'" class="live-heading row"><Radio :size="17" />近 24 小时发布</div>
        <h2 v-if="isPrivate">我的回忆</h2>
        <form class="row lookup" @submit.prevent="runSearch">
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
        <div v-if="current.key === 'mine' && !app.me" class="empty">
          <button class="btn primary" @click="app.requireLogin()">登录查看我的回忆</button>
        </div>
        <PublicResults
          v-else
          v-show="search.trim() === keyword"
          :scope="current.key === 'questions' ? 'questions' : 'records'"
          :record-view="current.key === 'questions' ? undefined : current.key"
          :q="keyword"
          :node="place.id"
        >
          <template #empty>
            <p v-if="keyword">没有找到与「{{ keyword }}」相关的内容</p>
            <p v-else-if="current.key === 'now'">近 24 小时还没有新动态</p>
            <p v-else-if="current.key === 'mine'">你还没有在这里记过足迹</p>
            <p v-else>这里还没有{{ current.label }}</p>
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
      </section>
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
.place-tabs {
  gap: 2px;
  justify-content: space-between;
}
.place-tabs button {
  flex: 1 0 auto;
  font-size: 14px;
  padding-inline: 4px;
}
.place-tabs .active {
  position: relative;
  border-color: transparent;
  color: var(--brand-strong);
}
.place-tabs .active::after {
  content: '';
  width: 24px;
  height: 4px;
  border-radius: 6px;
  background: var(--leaf);
  position: absolute;
  left: calc(50% - 12px);
  bottom: -3px;
}
.place-stream {
  gap: 12px;
  animation: show-stream 0.22s ease-out;
}
.live-heading {
  color: var(--brand);
  font-size: 13px;
  gap: 6px;
  font-weight: 700;
}
@keyframes show-stream {
  from {
    opacity: 0.3;
    transform: translateY(5px);
  }
}
.place-header {
  gap: 12px;
  background: linear-gradient(145deg, var(--soft), white 48%);
}
.place-intro {
  gap: 15px;
  padding-block: 4px;
}
.place-photo {
  display: grid;
  place-items: center;
  flex: none;
  width: 74px;
  aspect-ratio: 1;
  border: 3px solid white;
  border-radius: 20px;
  background: var(--leaf);
  color: white;
  transform: rotate(-5deg);
  box-shadow: 0 3px 10px #2445261c;
  overflow: hidden;
}
.place-photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.tools {
  gap: 1px;
  align-self: flex-start;
}
.place-header p {
  line-height: 1.7;
}
.place-options {
  gap: 5px 16px;
  color: var(--muted);
}
.edit-link {
  padding: 9px 0;
}
.visit-links {
  background: #fff7e6;
  color: #884720;
  border-radius: 16px;
  padding: 0 10px;
  font-size: 14px;
  gap: 0;
  width: fit-content;
  max-width: 100%;
}
.visit-links a {
  display: flex;
  align-items: center;
  gap: 6px;
  justify-content: center;
  padding: 10px;
  min-height: 42px;
}
.visit-links a + a {
  border-left: 1px dashed #e9dac4;
}
.visit-links a:hover {
  text-decoration: underline;
}
nav a:hover,
.edit-link:hover {
  color: var(--brand);
}
.lookup {
  position: relative;
}
.lookup input {
  border-radius: 25px;
  padding-right: 50px;
}
.lookup button {
  position: absolute;
  right: 4px;
  color: var(--brand);
}
@media (max-width: 560px) {
  .place-photo {
    width: 54px;
    border-radius: 15px;
  }
  .place-intro {
    gap: 10px;
  }
  .place-header h1 {
    font-size: 20px;
  }
  .primary-actions {
    gap: 6px;
  }
  .primary-actions .btn {
    padding: 0 6px;
    flex: 1 0 auto;
    gap: 4px;
    font-size: 13px;
  }
  .visit-links {
    font-size: 13px;
    width: 100%;
    padding-inline: 2px;
  }
  .visit-links a {
    padding: 8px 4px;
    flex: 1;
    gap: 4px;
  }
}
@media (max-width: 425px) {
  .primary-actions:has(> :nth-child(4)) {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 359px) {
  .primary-actions .btn svg {
    display: none;
  }
  .tools {
    gap: 0;
  }
  .tools :deep(.icon-btn) {
    width: 36px;
  }
}
</style>
