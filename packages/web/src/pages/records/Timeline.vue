<script setup lang="ts">
import { computed, ref, shallowRef, onMounted, watch, onBeforeUnmount } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import {
  BookHeart,
  CalendarDays,
  ChevronRight,
  Footprints,
  Map,
  MapPinned,
  Play,
  Plus,
  Search,
  PanelsTopLeft,
  SlidersHorizontal,
  SmilePlus,
  UsersRound,
} from 'lucide-vue-next'
import { useApp } from '@/store'
import { api, serverNow } from '@/api/client'
import type { Audience, User, Group, FeedRecord } from '@/types'
import { dayLength, localInput } from '@/time'
import { allPages, permissions, reactions, recordPreview } from './shared'
import { reactionIcon } from '@/components/reactions'
import { markRead, readHistory } from '../places/freshness'
import Modal from '@/components/Modal.vue'
import ReactionBar from './ReactionBar.vue'
import Avatar from '@/components/Avatar.vue'
import RecordCard from '@/components/RecordCard.vue'
import GeoMap from '@/components/GeoMap.vue'
import FootprintMap from './FootprintMap.vue'
import FriendPins from './FriendPins.vue'
import { buildDayTrail } from '@/components/footprints'
import { hasExpired, useExpiry } from './expiry'
const router = useRouter(),
  view = useRoute(),
  app = useApp()
const friends = ref<User[]>([]),
  groups = ref<Group[]>([])
const faces = ref<HTMLElement>()
const mine = view.path === '/me/records' || view.params.userId === app.me?.id
const friendsHome = view.path === '/home/friends'
const scope = mine ? 'mine' : 'inbox'
const currentDay = () => localInput(new Date(serverNow()), mine ? undefined : app.me?.timezone).slice(0, 10)
const today = ref(currentDay())
const previous = history.state?.traceTimeline
const restored = previous?.path === view.fullPath && previous?.account === app.me?.id ? previous : undefined
const date = ref(String(restored?.date ?? view.query.date ?? ''))
const author = ref(String(restored?.author ?? view.params.userId ?? view.query.author_id ?? ''))
const search = ref(String(restored?.search || '')),
  group = ref(String(restored?.group || '')),
  visibility = ref<Audience | ''>(restored?.visibility || ''),
  loading = ref(false),
  error = ref('')
const items = ref<FeedRecord[]>([]),
  segments = ref<string[][]>([]),
  active = ref('')
const filtersOpen = ref(!!restored?.filtersOpen)
const mapOpen = ref(!!restored?.mapOpen)
const selectedShare = ref(String(restored?.selectedShare || ''))
const reacting = ref('')
const read = shallowRef(readHistory(app.me?.id))
const dayMode = computed(() => date.value && (mine || !!author.value) && !search.value && !visibility.value)
const selectedGroup = computed(() => groups.value.find((g) => g.id === group.value))
const groupIds = computed(() => (group.value ? (selectedGroup.value?.member_ids ?? []) : undefined))
const filterDescription = computed(() =>
  [
    date.value !== today.value && date.value,
    search.value,
    selectedGroup.value?.name,
    visibility.value && permissions[visibility.value],
  ]
    .filter(Boolean)
    .join(' · '),
)
const people = computed(() => friends.value.filter((u) => !groupIds.value || groupIds.value.includes(u.id)))
const chosenFriend = computed(() =>
  friendsHome && !date.value && !search.value
    ? people.value.find((friend) => friend.id === author.value)
    : undefined,
)
const records = computed(() =>
  items.value.filter((r) => !groupIds.value || groupIds.value.includes(r.author.id)),
)
// Each pin represents one shared post. Never connect different people's locations
// or replace an approximate city-level share with precise coordinates.
const mapMode = computed(() => mapOpen.value && friendsHome && !author.value)
const pins = computed(() => {
  const authors = new Set<string>()
  return records.value.filter((record) => {
    const place = record.place
    const id = record.author.id
    if (
      authors.has(id) ||
      record.visibility !== 'selected' ||
      place?.kind !== 'place' ||
      place.scope !== 'public' ||
      place.lat == null ||
      place.lon == null
    )
      return false
    authors.add(id)
    return true
  })
})
const mapped = computed(() => pins.value.find((r) => r.id === selectedShare.value) ?? pins.value[0])
const displayed = computed(() => (mapMode.value ? (mapped.value ? [mapped.value] : []) : records.value))
const replyingTo = computed(() => displayed.value.find((r) => r.id === reacting.value))
const fresh = computed(() => {
  const ids = new Set<string>()
  const cutoff = serverNow() - dayLength
  for (const r of records.value) {
    if (
      !r.my_reaction &&
      read.value.get(r.id) !== r.version &&
      Date.parse(r.published_at || r.created_at) >= cutoff
    )
      ids.add(r.author.id)
  }
  return ids
})
const trail = computed(() => buildDayTrail(records.value, segments.value))
let timer = 0,
  refresh = 0
let request: AbortController | undefined
if (restored?.scroll) {
  const restorePosition = watch(
    [items, friends],
    () => {
      if (!items.value.length || (friendsHome && !friends.value.length)) return
      window.scrollTo({ top: restored.scroll, behavior: 'instant' })
      restorePosition()
    },
    { flush: 'post' },
  )
}
watch(
  [author, people, mapMode, () => mapped.value?.id],
  () => {
    const strip = faces.value
    const avatar = strip?.querySelector<HTMLElement>(mapMode.value && mapped.value ? '.pinned' : '.current')
    if (!strip || !avatar) return
    const { left, right } = avatar.getBoundingClientRect()
    const bounds = strip.getBoundingClientRect()
    if (left < bounds.left || right > bounds.right)
      strip.scrollBy({ left: (left + right - bounds.left - bounds.right) / 2 })
  },
  { flush: 'post' },
)
async function load() {
  clearTimeout(timer)
  request?.abort()
  const controller = new AbortController()
  request = controller
  const { signal } = controller
  loading.value = true
  error.value = ''
  const params = new URLSearchParams({ scope })
  if (author.value) params.set('author_id', author.value)
  if (date.value) params.set('date', date.value)
  if (search.value) params.set('q', search.value)
  if (visibility.value) params.set('visibility', visibility.value)
  try {
    const result = dayMode.value
      ? await api('/records/day?' + params, { signal })
      : {
          items: await allPages<FeedRecord>('/records?' + params, signal),
          segments: [],
        }
    if (!signal.aborted) {
      items.value = result.items
      segments.value = result.segments
    }
  } catch (e) {
    if (!signal.aborted) {
      error.value = (e as Error).message
      items.value = []
    }
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
function refreshTimeline() {
  if (document.hidden) return
  today.value = currentDay()
  read.value = readHistory(app.me?.id)
  if (!loading.value) load()
}
function viewDay(record: FeedRecord) {
  if (!view.params.userId) {
    router.push({ path: '/day/' + record.author.id, query: { date: record.occurred_at.slice(0, 10) } })
    return
  }
  author.value = record.author.id
  date.value = record.occurred_at.slice(0, 10)
  search.value = ''
  visibility.value = ''
  filtersOpen.value = false
  mapOpen.value = false
  window.scrollTo({ top: 0, behavior: 'instant' })
}
function replied(record: FeedRecord | undefined, kind: string | null) {
  if (!record) return
  record.my_reaction = kind
  read.value = markRead(app.me?.id, record.id, record.version)
  if (kind !== 'together' || record.place?.kind !== 'place') {
    reacting.value = ''
    app.toast(kind ? '已回应 · ' + reactions[kind] : '已收回回应')
  }
  load()
}
function focusPin(id: string) {
  active.value = id
  document.getElementById('r-' + id)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}
useExpiry(
  () => items.value,
  () => {
    items.value = items.value.filter((item) => !hasExpired(item))
    void load()
  },
)
function reset() {
  date.value = ''
  search.value = ''
  group.value = ''
  author.value = String(view.params.userId || '')
  visibility.value = ''
  mapOpen.value = false
  filtersOpen.value = false
}
watch([author, date, search, visibility], () => {
  request?.abort()
  clearTimeout(timer)
  items.value = []
  segments.value = []
  active.value = ''
  reacting.value = ''
  loading.value = true
  error.value = ''
  timer = window.setTimeout(load, 180)
})
watch(group, () => {
  author.value = ''
})
watch(replyingTo, (record) => {
  if (!record) reacting.value = ''
})
onBeforeRouteLeave(() => {
  if (history.state?.current !== view.fullPath) return
  const traceTimeline = {
    account: app.me?.id,
    path: view.fullPath,
    scroll: window.scrollY,
    date: date.value,
    author: author.value,
    search: search.value,
    visibility: visibility.value,
    group: group.value,
    filtersOpen: filtersOpen.value,
    mapOpen: mapOpen.value,
    selectedShare: selectedShare.value,
  }
  history.replaceState({ ...history.state, traceTimeline }, '')
})
onMounted(async () => {
  window.addEventListener('focus', refreshTimeline)
  load()
  if (!mine) refresh = window.setInterval(refreshTimeline, 20000)
  if (friendsHome) {
    try {
      ;[friends.value, groups.value] = await Promise.all([
        allPages<User>('/friends'),
        allPages<Group>('/groups'),
      ])
      if (group.value && !selectedGroup.value) group.value = ''
    } catch (e) {
      error.value = (e as Error).message
    }
  }
})
onBeforeUnmount(() => {
  request?.abort()
  window.removeEventListener('focus', refreshTimeline)
  clearTimeout(timer)
  clearInterval(refresh)
})
</script>
<template>
  <section class="page timeline">
    <header class="page-title" :class="{ 'mobile-toolbar': !friendsHome }">
      <h1>{{ mine ? '我的足迹' : friendsHome ? '好友动态' : '好友足迹' }}</h1>
      <div class="row wrap shortcuts">
        <RouterLink v-if="!mine" class="btn sm atlas-link" to="/me/atlas"
          ><BookHeart :size="17" />我们的地图册</RouterLink
        >
        <RouterLink v-if="mine" class="btn sm" to="/me/journey"><Map :size="17" />记录方式</RouterLink
        ><RouterLink class="btn sm" :to="mine ? '/record' : '/me/friends'"
          ><component :is="mine ? Plus : UsersRound" :size="17" />{{
            mine ? '记一条' : '好友与分组'
          }}</RouterLink
        >
      </div>
    </header>
    <div class="stack">
      <div class="card stack finder">
        <div v-if="friendsHome" ref="faces" class="faces row">
          <button class="face" :class="{ current: !author }" :aria-pressed="!author" @click="author = ''">
            <span class="everyone"><UsersRound :size="22" /></span>全部
          </button>
          <button
            v-for="p in people"
            :key="p.id"
            class="face"
            :class="{
              current: author === p.id,
              fresh: fresh.has(p.id),
              pinned: mapMode && mapped?.author.id === p.id,
            }"
            :aria-description="fresh.has(p.id) ? '近一天有新分享' : undefined"
            :aria-pressed="author === p.id"
            @click="author = p.id"
          >
            <Avatar :user="p" :size="46" /><span class="name">{{ p.display_name }}</span>
          </button>
        </div>
        <div class="quick-filters">
          <button class="chip" :class="{ active: !date }" :aria-pressed="!date" @click="date = ''">
            全部日期</button
          ><button
            class="chip"
            :class="{ active: date === today }"
            :aria-pressed="date === today"
            @click="date = today"
          >
            今天
          </button>
          <button
            v-if="friendsHome && !author"
            type="button"
            class="chip map-choice"
            :class="{ active: mapOpen }"
            :aria-pressed="mapOpen"
            @click="mapOpen = !mapOpen"
          >
            <MapPinned :size="15" />好友地图
          </button>
          <button
            type="button"
            class="expand-filters"
            :class="{ filtered: !!filterDescription }"
            :aria-expanded="filtersOpen"
            aria-controls="timeline-filters"
            aria-label="筛选和搜索"
            @click="filtersOpen = !filtersOpen"
          >
            <SlidersHorizontal :size="16" />筛选
          </button>
        </div>
        <div v-show="filtersOpen" id="timeline-filters" class="extra-filters">
          <div class="row wrap filters">
            <input type="date" v-model="date" :max="today" aria-label="选择日期" />
            <select v-if="mine" v-model="visibility" aria-label="可见范围">
              <option value="">所有范围</option>
              <option v-for="(text, k) in permissions" :value="k" :key="k">
                {{ text }}
              </option>
            </select>
            <select v-else-if="groups.length" v-model="group" aria-label="按分组筛选">
              <option value="">全部分组</option>
              <option v-for="g in groups" :value="g.id" :key="g.id">
                {{ g.name }}
              </option>
            </select>
          </div>
          <div class="row keyword">
            <Search :size="18" /><input
              type="search"
              aria-label="搜索文字、地点和主题"
              placeholder="搜索文字、地点和主题"
              v-model.trim="search"
            /><button class="btn sm" @click="reset">重置</button>
          </div>
        </div>
        <button
          v-if="!filtersOpen && filterDescription"
          type="button"
          class="filter-info"
          @click="filtersOpen = true"
        >
          <span>{{ filterDescription }}</span
          ><ChevronRight :size="14" />
        </button>
      </div>
      <FriendPins
        v-if="mapMode && mapped"
        :items="pins"
        :active="mapped.id"
        @select="selectedShare = $event"
      />
      <FootprintMap
        v-if="chosenFriend"
        :key="chosenFriend.id"
        :author-id="chosenFriend.id"
        @access-lost="reset"
      >
        <template #action>
          <RouterLink class="profile-link" :to="'/users/' + chosenFriend.id"
            >个人主页<ChevronRight :size="16"
          /></RouterLink>
        </template>
      </FootprintMap>
      <RouterLink
        v-if="mine && dayMode && records.length"
        class="btn"
        :to="{ path: '/me/day', query: { date }, state: { playDiary: true } }"
        ><Play :size="16" />回看这天</RouterLink
      >
      <RouterLink
        v-if="!mine && author && !chosenFriend"
        :to="{ path: '/me/pair/' + author, query: { date: date || undefined } }"
        class="btn"
      >
        <PanelsTopLeft :size="17" />两人回看
      </RouterLink>
      <div v-if="dayMode && trail.points.length" class="map-wrap">
        <GeoMap :trail="trail" :active="active" @select="focusPin" /><span class="pill map-note"
          ><Map :size="14" />记录点连线</span
        >
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <div v-else-if="!records.length && !loading" class="card empty">
        <Footprints :size="32" />
        <h2>{{ mine ? '还没有符合条件的足迹' : '还没有收到这里的分享' }}</h2>
        <button
          v-if="date || search || (author && friendsHome) || group || visibility"
          class="btn"
          @click="reset"
        >
          看看全部</button
        ><RouterLink v-else-if="!mine && !friendsHome" class="btn" to="/home/friends">查看好友动态</RouterLink
        ><RouterLink v-else class="btn" :to="mine ? '/record' : '/me/friends'">{{
          mine ? '记下第一条足迹' : '添加好友'
        }}</RouterLink>
      </div>
      <div v-else-if="mapMode && !mapped && !loading" class="card empty">
        <MapPinned :size="30" />
        <h2>这些分享里还没有具体地点</h2>
        <button type="button" class="btn" @click="mapOpen = false">查看动态</button>
      </div>
      <div v-else-if="loading && !records.length" class="pending-records" role="status">正在读取足迹…</div>
      <div
        v-for="r in displayed"
        :key="r.id"
        :id="'r-' + r.id"
        class="timeline-item"
        @mouseenter="active = r.id"
      >
        <RecordCard :record="r" :class="{ 'dated-card': dayMode }" @change="Object.assign(r, $event)">
          <template v-if="!dayMode || !mine" #actions>
            <button v-if="!dayMode" type="button" class="day-link" @click="viewDay(r)">
              <CalendarDays :size="15" />
              <time :datetime="r.occurred_at" :title="r.occurred_at.slice(0, 16).replace('T', ' ')">{{
                r.occurred_at.slice(5, 16).replace('-', '/').replace('T', ' ')
              }}</time>
              查看这一天<ChevronRight :size="14" />
            </button>
            <RouterLink v-else :to="'/users/' + r.author.id" class="day-link"
              >个人主页<ChevronRight :size="14"
            /></RouterLink>
            <RouterLink
              v-if="mine"
              :to="{
                path: '/me/day',
                query: { date: r.occurred_at.slice(0, 10) },
                state: { playDiary: true },
              }"
              class="reply-link"
              ><Play :size="14" />回看</RouterLink
            >
            <button
              v-else-if="r.visibility === 'selected'"
              type="button"
              class="reply-link"
              :class="{ responded: !!r.my_reaction }"
              aria-haspopup="dialog"
              @click="reacting = r.id"
            >
              <component
                :is="r.my_reaction ? reactionIcon[r.my_reaction] : SmilePlus"
                :key="r.my_reaction || 'empty'"
                :size="17"
              />
              {{ r.my_reaction ? reactions[r.my_reaction] : '回应' }}
            </button>
          </template>
        </RecordCard>
      </div>
      <Modal :model-value="!!replyingTo" title="回应好友" @update:model-value="reacting = ''">
        <div v-if="replyingTo" class="reply-dialog">
          <div class="reply-author">
            <Avatar :user="replyingTo.author" :size="43" />
            <span
              ><b>{{ replyingTo.author.display_name }}</b
              ><small>{{ recordPreview(replyingTo, '在这里留下了足迹') }}</small></span
            >
          </div>
          <ReactionBar
            :key="replyingTo.id"
            :id="replyingTo.id"
            :value="replyingTo.my_reaction"
            @change="replied(replyingTo, $event)"
            @unavailable="load()"
          />
          <small v-if="replyingTo.my_reaction" class="muted">再点一次已选的回应即可收回</small>
        </div>
      </Modal>
    </div>
  </section>
</template>
<style scoped>
.timeline {
  max-width: 760px;
}
.shortcuts .atlas-link {
  color: var(--brand);
  background: var(--soft);
  border-color: transparent;
}
.shortcuts .atlas-link:hover {
  border-color: var(--leaf);
}
.finder {
  gap: 10px;
  padding: 14px 18px;
  background: linear-gradient(152deg, #f4fff5, white 52%);
}
.quick-filters,
.expand-filters,
.filter-info,
.reply-author,
.reply-link {
  display: flex;
  align-items: center;
}
.quick-filters {
  gap: 8px;
}
.quick-filters button {
  white-space: nowrap;
  gap: 5px;
  font-size: 13px;
  min-height: 38px;
}
.quick-filters .chip {
  padding-inline: 13px;
}
.map-choice.active {
  background: var(--brand);
  border-color: var(--brand);
  color: white;
}
.expand-filters {
  margin-left: auto;
  font-weight: 600;
  color: var(--muted);
  padding-inline: 6px;
  border-radius: 12px;
}
.expand-filters[aria-expanded='true'],
.expand-filters.filtered,
.expand-filters:hover {
  color: var(--brand);
  background: var(--soft);
}
.extra-filters {
  display: grid;
  gap: 9px;
  animation: disclose 0.2s ease-out;
}
@keyframes disclose {
  from {
    transform: translateY(-5px);
    opacity: 0.45;
  }
}
.filter-info {
  width: fit-content;
  max-width: 100%;
  color: var(--brand);
  font-size: 13px;
  min-height: 32px;
}
.filter-info span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.filter-info svg {
  flex: none;
}
.pending-records {
  text-align: center;
  color: var(--muted);
  padding: 32px 12px;
  font-size: 14px;
}
.filters input,
.filters select {
  width: auto;
  flex: 1;
  min-height: 40px;
  padding: 6px 9px;
  min-width: 125px;
  font-size: 14px;
}
.faces {
  overflow-x: auto;
  gap: 14px;
  scrollbar-width: thin;
  overscroll-behavior-inline: contain;
}
.face {
  position: relative;
  display: grid;
  gap: 7px;
  justify-items: center;
  flex-shrink: 0;
  min-width: 62px;
  font-size: 13px;
  color: var(--muted);
  padding: 6px 3px;
  border-radius: 14px;
}
.face .name {
  max-width: 6em;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.face.current {
  font-weight: 700;
  color: var(--brand);
}
.face.fresh::after {
  content: '';
  position: absolute;
  width: 10px;
  height: 10px;
  top: 5px;
  left: calc(50% + 12px);
  background: var(--leaf);
  box-shadow: 0 0 0 2px white;
  border-radius: 50%;
}
.face.pinned {
  background: var(--soft);
  color: var(--brand-strong);
  font-weight: 700;
}
.face > span:first-child {
  box-shadow:
    0 0 0 2px var(--surface),
    0 0 0 3px var(--line);
  transition: box-shadow 0.18s ease;
}
.face:hover > span:first-child,
.face.current > span:first-child {
  box-shadow:
    0 0 0 2px var(--surface),
    0 0 0 5px var(--leaf);
}
.everyone {
  width: 46px;
  height: 46px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: var(--brand);
  background: var(--soft);
}
.current .everyone {
  background: var(--brand);
  color: white;
}
.profile-link {
  display: flex;
  align-items: center;
  min-height: 44px;
  margin-left: auto;
  flex: none;
  color: var(--brand);
  font-size: 14px;
  font-weight: 600;
}
.map-wrap {
  height: 280px;
  border-radius: var(--radius);
  overflow: hidden;
  position: relative;
}
.map-note {
  position: absolute;
  top: 10px;
  left: 10px;
  background: white;
}
.day-link {
  display: flex;
  align-items: center;
  gap: 5px;
  min-height: 44px;
  white-space: nowrap;
  color: var(--brand);
  font-size: 13px;
}
.day-link time {
  color: var(--muted);
  font-family: var(--display);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  margin-right: 5px;
}
.day-link:hover {
  text-decoration: underline;
}
.reply-link {
  justify-content: center;
  gap: 5px;
  padding: 0 12px;
  min-height: 36px;
  font-size: 13px;
  font-weight: 700;
  border-radius: 20px;
  white-space: nowrap;
  background: var(--soft);
  color: var(--brand-strong);
  transition:
    background 0.18s,
    transform 0.18s;
}
.reply-link:active {
  transform: scale(0.95);
}
.reply-link.responded,
.reply-link:hover {
  background: var(--brand);
  color: white;
}
.reply-link.responded svg {
  animation: acknowledge 0.32s ease-out;
}
@keyframes acknowledge {
  50% {
    transform: translateY(-2px) rotate(-12deg) scale(1.15);
  }
}
.reply-dialog {
  display: grid;
  gap: 16px;
  grid-template-columns: minmax(0, 1fr);
}
.reply-author {
  gap: 12px;
}
.reply-author span {
  min-width: 0;
}
.reply-author :is(small, b) {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.reply-author small {
  color: var(--muted);
  margin-top: 3px;
}
.reply-dialog :deep(.replies) {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
}
.reply-dialog :deep(.replies button) {
  flex-direction: column;
  gap: 6px;
  min-height: 76px;
  border-radius: 17px;
  padding: 8px 2px;
}
.reply-dialog :deep(.replies svg) {
  width: 23px;
  height: 23px;
}
.reply-dialog > small {
  text-align: center;
}
.timeline-item {
  min-width: 0;
}
.dated-card.illustrated :deep(header:has(.audience) time) {
  display: block;
  grid-column: 1/-1;
  margin: 0;
}
@media (max-width: 600px) {
  .dated-card.illustrated :deep(header:has(.audience)) {
    flex-wrap: wrap;
  }
  .dated-card.illustrated :deep(header:has(.audience) time) {
    width: 100%;
    order: 1;
  }
}
.keyword {
  position: relative;
  gap: 7px;
}
.keyword svg {
  position: absolute;
  left: 11px;
  color: var(--muted);
  pointer-events: none;
}
.keyword input {
  flex: 1;
  padding-left: 37px;
  background: var(--bg);
}
.keyword .btn {
  flex: none;
  white-space: nowrap;
  min-height: 40px;
}
@media (max-width: 899px) {
  .timeline .page-title {
    margin-bottom: 14px;
    gap: 10px;
  }
  .timeline .finder {
    gap: 10px;
    padding: 12px;
  }
  .faces {
    gap: 7px;
  }
  .quick-filters {
    gap: 5px;
  }
  .quick-filters .chip {
    padding-inline: 10px;
  }
  .shortcuts {
    gap: 6px;
    margin-left: auto;
  }
  .shortcuts .btn {
    gap: 4px;
    padding-inline: 9px;
    font-size: 12px;
  }
}
@media (max-width: 499px) {
  .filters {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 7px;
  }
  .filters input:last-child {
    grid-column: 1 / -1;
  }
  .filters input,
  .filters select {
    width: 100%;
    min-width: 0;
  }
}
@media (max-width: 379px) {
  .shortcuts svg {
    display: none;
  }
  .shortcuts .btn {
    padding-inline: 7px;
  }
  .quick-filters button {
    font-size: 12px;
    gap: 3px;
  }
  .quick-filters .chip {
    padding-inline: 7px;
  }
  .expand-filters {
    padding-inline: 2px;
  }
  .day-link {
    gap: 3px;
    font-size: 12px;
  }
  .day-link time {
    margin-right: 1px;
  }
  .day-link svg:first-child {
    display: none;
  }
  .reply-link {
    gap: 4px;
    padding-inline: 9px;
    font-size: 12px;
  }
  .reply-dialog :deep(.replies) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
