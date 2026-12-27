<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Bell,
  BellRing,
  ChevronRight,
  Globe2,
  Mail,
  Map,
  SearchCheck,
  Store,
  MessageCircleQuestion,
  PencilLine,
  Search,
  Radio,
} from 'lucide-vue-next'
import { api, post, serverNow } from '@/api/client'
import { useApp } from '@/store'
import type { FeedRecord, Page, Place } from '@/types'
import MateSuggestion from '@/components/MateSuggestion.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import { placeKind, type PlaceDetails, update } from './shared'
import PlaceCover from './PlaceCover.vue'
import SignalBoard from './SignalBoard.vue'
import PlaceHistory from '../life/PlaceHistory.vue'
import Modal from '@/components/Modal.vue'
import PublicResults from './PublicResults.vue'
import { hasExpired, useExpiry } from '../records/expiry'
import { usePlaceLetters } from '../records/placeLetters'
import RelayLink from '../records/RelayLink.vue'

const route = useRoute()
const router = useRouter()
const app = useApp()
const place = ref<PlaceDetails>()
const publicRecords = ref<FeedRecord[]>([])
const { hint: letterHint } = usePlaceLetters(() =>
  app.me && place.value?.kind === 'place' ? place.value.id : undefined,
)
const nearbyRelay = computed(
  () => publicRecords.value.find((record) => record.place?.id === place.value?.id && record.relay)?.relay,
)
const canVisit = computed(
  () => app.config.visits_enabled && place.value?.kind === 'place' && place.value.scope === 'public',
)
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
let previewSequence = 0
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
  const request = ++previewSequence
  publicRecords.value = publicRecords.value.filter((item) => !hasExpired(item))
  const posts = await api<Page<FeedRecord>>('/search?scope=records&node_id=' + uid.value).catch(() => null)
  if (generation === n && request === previewSequence)
    publicRecords.value = posts?.items.filter((r) => r.visibility === 'public' && !hasExpired(r)) ?? []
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
      <nav class="row wrap small muted breadcrumb" aria-label="地点层级">
        <RouterLink v-if="isPrivate" to="/me/places">私人地点簿</RouterLink>
        <RouterLink v-else to="/home/discover">发现</RouterLink>
        <template v-for="parent in place.path?.slice(0, -1)" :key="parent.id">
          <ChevronRight :size="14" /><RouterLink :to="'/places/' + parent.id">{{ parent.name }}</RouterLink>
        </template>
      </nav>
      <div class="card place-header">
        <PlaceCover :place="place" :records="publicRecords" @refresh="loadPreview" />
        <div v-if="place.amap_linked && app.config.amap_services" class="small muted hours">
          <button v-if="!business" class="chip" :disabled="fetchingBusiness" @click="loadBusiness">
            {{ fetchingBusiness ? '查询中…' : '查看高德地址与营业时间' }}
          </button>
          <p v-else>
            高德地图 · {{ business.address || '暂无地址' }} · {{ business.hours || '暂无营业时间' }}
          </p>
        </div>
        <nav class="primary-actions" aria-label="地点操作">
          <RouterLink :to="{ path: '/record', query: { node_id: place.id } }"
            ><PencilLine />记一笔</RouterLink
          >
          <template v-if="!isPrivate">
            <RouterLink
              :to="{ path: '/questions/new', query: { node_id: place.id, q: keyword || undefined } }"
              ><MessageCircleQuestion />提个问题</RouterLink
            >
            <RouterLink v-if="canVisit" :to="{ path: '/visits/new', query: { place_id: place.id } }"
              ><SearchCheck />帮我看看</RouterLink
            >
            <RouterLink :to="{ path: '/home/discover', query: { node_id: place.id } }"
              ><Map />看地图</RouterLink
            >
          </template>
          <template v-else>
            <RouterLink :to="{ path: '/me/capsules', query: { write: place.id } }"
              ><Mail />写时光胶囊</RouterLink
            >
            <button type="button" :disabled="saving" @click="manage('publish')">
              <Globe2 />加入公共目录
            </button>
          </template>
        </nav>
        <div class="place-options">
          <template v-if="!isPrivate">
            <RouterLink
              v-if="place.kind === 'place'"
              :to="{ path: '/me/capsules', query: { write: place.id } }"
              ><Mail :size="14" />写时光胶囊</RouterLink
            >
            <RouterLink v-if="canVisit" :to="{ path: '/visits', query: { place_id: place.id } }"
              ><Store :size="14" />这里的求助</RouterLink
            >
            <button
              :class="{ active: subscribed }"
              type="button"
              :aria-pressed="subscribed"
              :disabled="saving"
              @click="manage('follow')"
            >
              <component :is="subscribed ? BellRing : Bell" :size="14" />{{
                subscribed ? '已关注新问题' : '关注新问题'
              }}
            </button>
          </template>
          <button @click="modal = app.requireLogin()">{{ isPrivate ? '编辑地点' : '地点纠错' }}</button>
          <button v-if="isPrivate" class="remove" :disabled="saving" @click="manage('delete')">移除</button>
        </div>
        <SignalBoard v-if="!isPrivate && place.kind === 'place'" :place="place" :key="place.id" />
        <RouterLink
          v-if="letterHint"
          class="row mail-hint"
          :to="{ path: '/me/capsules', query: { at: place.id } }"
        >
          <Mail :size="17" /><span class="grow">{{ letterHint }}</span
          ><ChevronRight :size="16" />
        </RouterLink>
        <RelayLink v-if="nearbyRelay" class="place-relay" :relay="nearbyRelay" />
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
        <PlaceHistory
          v-if="app.me && current.key === 'mine' && !search.trim()"
          :key="place.id"
          :place-id="place.id"
        />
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
.place-relay {
  margin: 6px 12px 12px;
}
.mail-hint {
  margin: 4px 12px 12px;
  padding: 10px 13px;
  border-radius: 13px;
  background: #fff5d7;
  color: #784921;
  font-size: 14px;
  font-weight: 700;
}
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
  padding: 0;
  overflow: hidden;
}
.hours {
  padding: 8px 16px 0;
}
.primary-actions {
  display: flex;
  align-items: stretch;
  justify-content: space-evenly;
  padding: 5px 7px;
}
.primary-actions a,
.primary-actions button {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 68px;
  padding-block: 6px;
  font-size: 13px;
  font-weight: 650;
  border-radius: 12px;
}
.primary-actions svg {
  width: 34px;
  height: 34px;
  padding: 7px;
  background: var(--soft);
  color: var(--brand);
  border-radius: 13px;
  transition: transform 0.16s;
}
.primary-actions > :nth-child(2) svg {
  background: #eaf2fe;
  color: #3e70a1;
}
.primary-actions > :nth-child(3) svg {
  background: #fff1d4;
  color: #975920;
}
.primary-actions > :nth-child(4) svg {
  background: #f6edff;
  color: #7b4da0;
}
.primary-actions > :hover {
  background: #f7faf6;
}
.primary-actions > :active svg {
  transform: scale(0.92);
}
.place-options {
  border-top: 1px dashed var(--line);
  display: flex;
  flex-wrap: wrap;
  justify-content: space-evenly;
  align-items: center;
  gap: 1px 10px;
  margin-inline: 12px;
  color: var(--muted);
  font-size: 13px;
}
.place-options > * {
  display: flex;
  align-items: center;
  gap: 3px;
  min-height: 42px;
}
.place-options .active,
.place-options > :hover {
  color: var(--brand);
}
.place-options .remove {
  color: var(--danger);
}
.place-header :deep(.suggestion) {
  display: flex;
  justify-content: center;
  min-height: 38px;
  background: #f6fbf5;
}
.breadcrumb {
  gap: 6px;
}
.breadcrumb a:hover {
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
@media (min-width: 650px) {
  .primary-actions a,
  .primary-actions button {
    flex-direction: row;
    gap: 9px;
    font-size: 15px;
    min-height: 54px;
  }
  .place-options {
    justify-content: flex-start;
    gap: 20px;
    padding-inline: 10px;
  }
  .place-options > :last-child {
    margin-left: auto;
  }
}
@media (max-width: 899px) {
  .page.stack {
    gap: 12px;
  }
  .card.place-header {
    padding: 0;
  }
  .place-stream {
    gap: 9px;
  }
}
@media (max-width: 410px) {
  .place-options {
    font-size: 12px;
    margin-inline: 8px;
    column-gap: 5px;
  }
}
@media (max-width: 390px) {
  .place-options svg {
    display: none;
  }
}
@media (max-width: 355px) {
  .primary-actions a,
  .primary-actions button {
    font-size: 12px;
  }
  .place-options {
    margin-inline: 4px;
    column-gap: 4px;
  }
}
</style>
