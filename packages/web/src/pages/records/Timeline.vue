<script setup lang="ts">
import { computed, ref, onMounted, watch, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { CalendarDays, ChevronRight, Footprints, Map, Plus, Search, UsersRound } from 'lucide-vue-next'
import { useApp } from '@/store'
import { api } from '@/api/client'
import type { User, Group, FeedRecord } from '@/types'
import { localInput } from '@/time'
import { allPages, permissions } from './shared'
import Avatar from '@/components/Avatar.vue'
import RecordCard from '@/components/RecordCard.vue'
import GeoMap from '@/components/GeoMap.vue'
import FootprintMap from './FootprintMap.vue'
import { buildTrail } from '@/components/footprints'
const view = useRoute(),
  app = useApp()
const friends = ref<User[]>([]),
  groups = ref<Group[]>([])
const mine = view.path === '/me/records' || view.params.userId === app.me?.id
const scope = mine ? 'mine' : 'inbox'
const today = localInput(new Date(), mine ? undefined : app.me?.timezone).slice(0, 10)
const date = ref(String(view.query.date ?? ''))
const author = ref(String(view.params.userId || view.query.author_id || ''))
const search = ref(''),
  group = ref(''),
  visibility = ref(''),
  loading = ref(false),
  error = ref('')
const items = ref<FeedRecord[]>([]),
  segments = ref<string[][]>([]),
  active = ref('')
const dayMode = computed(() => date.value && (mine || !!author.value) && !search.value && !visibility.value)
const groupIds = computed(() => groups.value.find((g) => g.id === group.value)?.member_ids)
const people = computed(() => friends.value.filter((u) => !groupIds.value || groupIds.value.includes(u.id)))
const chosenFriend = computed(() =>
  view.path === '/home/friends' && !date.value && !search.value
    ? people.value.find((friend) => friend.id === author.value)
    : undefined,
)
const records = computed(() =>
  items.value.filter((r) => !groupIds.value || groupIds.value.includes(r.author.id)),
)
const trail = computed(() => {
  const points = records.value.flatMap((r) => {
    const p = r.place
    if (!p || p.kind !== 'place' || p.lat == null || p.lon == null) return []
    return [
      {
        id: r.id,
        place_id: p.id,
        name: p.name,
        lat: p.lat,
        lon: p.lon,
        occurred_at: r.occurred_at,
        media_id: r.media_ids[0] ?? null,
        body: r.body,
      },
    ]
  })
  return buildTrail({ points, segments: segments.value }, 'today')
})
let revision = 0,
  timer = 0,
  refresh = 0
async function load() {
  const rev = ++revision
  loading.value = true
  error.value = ''
  const params = new URLSearchParams({ scope })
  if (author.value) params.set('author_id', author.value)
  if (date.value) params.set('date', date.value)
  if (search.value) params.set('q', search.value)
  if (visibility.value) params.set('visibility', visibility.value)
  try {
    const result = dayMode.value
      ? await api('/records/day?' + params)
      : { items: await allPages<FeedRecord>('/records?' + params), segments: [] }
    if (rev === revision) {
      items.value = result.items
      segments.value = result.segments
    }
  } catch (e) {
    if (rev === revision) {
      error.value = (e as Error).message
      items.value = []
    }
  } finally {
    if (rev === revision) loading.value = false
  }
}
function focusPin(id: string) {
  active.value = id
  document.getElementById('r-' + id)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}
function reset() {
  date.value = ''
  search.value = ''
  group.value = ''
  author.value = ''
  visibility.value = ''
}
watch([author, date, search, visibility], () => {
  clearTimeout(timer)
  timer = window.setTimeout(load, 180)
})
watch(group, () => (author.value = ''))
onMounted(async () => {
  window.addEventListener('focus', load)
  load()
  if (!mine)
    refresh = window.setInterval(() => {
      if (!document.hidden) load()
    }, 20000)
  if (!mine) {
    try {
      ;[friends.value, groups.value] = await Promise.all([
        allPages<User>('/friends'),
        allPages<Group>('/groups'),
      ])
    } catch (e) {
      error.value = (e as Error).message
    }
  }
})
onBeforeUnmount(() => {
  window.removeEventListener('focus', load)
  clearTimeout(timer)
  clearInterval(refresh)
})
</script>
<template>
  <section class="page timeline">
    <header class="page-title">
      <h1>{{ mine ? '我的足迹' : '亲友动态' }}</h1>
      <div class="row wrap">
        <RouterLink v-if="!mine" class="btn sm" to="/me/atlas">我们的地图册</RouterLink>
        <RouterLink v-if="mine" class="btn sm" to="/me/journey">本次行程</RouterLink
        ><RouterLink class="btn sm" :to="mine ? '/record' : '/me/friends'"
          ><component :is="mine ? Plus : UsersRound" :size="17" />{{
            mine ? '记一条' : '好友与分组'
          }}</RouterLink
        >
      </div>
    </header>
    <div class="stack">
      <div class="card stack">
        <div v-if="!mine" class="faces row">
          <button class="face" :class="{ current: !author }" @click="author = ''">
            <span class="everyone"><UsersRound :size="20" /></span>全部
          </button>
          <button
            v-for="p in people"
            :key="p.id"
            class="face"
            :class="{ current: author === p.id }"
            @click="author = p.id"
          >
            <Avatar :user="p" :size="40" />{{ p.display_name }}
          </button>
        </div>
        <div class="row wrap filters">
          <button class="chip" :class="{ active: !date }" @click="date = ''">全部日期</button
          ><button class="chip" :class="{ active: date === today }" @click="date = today">今天</button>
          <input type="date" v-model="date" :max="today" aria-label="选择日期" />
          <select v-if="mine" v-model="visibility" aria-label="可见范围">
            <option value="">所有范围</option>
            <option v-for="(text, k) in permissions" :value="k" :key="k">{{ text }}</option>
          </select>
          <select v-else-if="groups.length" v-model="group" aria-label="按分组筛选">
            <option value="">全部分组</option>
            <option v-for="g in groups" :value="g.id" :key="g.id">{{ g.name }}</option>
          </select>
        </div>
        <div class="row keyword">
          <Search :size="18" /><input
            type="search"
            placeholder="搜索文字、地点和主题"
            v-model.trim="search"
          /><button class="btn sm" @click="reset">重置</button>
        </div>
      </div>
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
      <div v-if="dayMode && trail.points.length" class="map-wrap">
        <GeoMap :trail="trail" :active="active" @select="focusPin" /><span class="pill map-note"
          ><Map :size="14" />记录点连线</span
        >
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <div v-else-if="!records.length && !loading" class="card empty">
        <Footprints :size="32" />
        <h2>{{ mine ? '还没有符合条件的足迹' : '还没有收到这里的分享' }}</h2>
        <button v-if="date || search || author || group || visibility" class="btn" @click="reset">
          看看全部</button
        ><RouterLink v-else class="btn" :to="mine ? '/record' : '/me/friends'">{{
          mine ? '记下第一条足迹' : '添加好友'
        }}</RouterLink>
      </div>
      <div
        v-for="r in records"
        :key="r.id"
        :id="'r-' + r.id"
        class="timeline-item"
        @mouseenter="active = r.id"
      >
        <button
          v-if="!dayMode"
          class="day-link"
          @click="
            () => {
              author = r.author.id
              date = r.occurred_at.slice(0, 10)
              search = ''
              visibility = ''
            }
          "
        >
          <CalendarDays :size="15" /> {{ r.occurred_at.slice(0, 16).replace('T', ' ') }} · 查看这一天
        </button>
        <RecordCard :record="r" />
      </div>
    </div>
  </section>
</template>
<style scoped>
.timeline {
  max-width: 760px;
}
.filters input,
.filters select {
  width: auto;
  flex: 1;
  min-height: 36px;
  padding: 6px 10px;
  min-width: 120px;
  font-size: 14px;
}
.faces {
  overflow-x: auto;
  padding-bottom: 5px;
  gap: 22px;
}
.face {
  display: grid;
  gap: 4px;
  justify-items: center;
  flex-shrink: 0;
  font-size: 13px;
  color: var(--muted);
  padding: 5px;
}
.face.current {
  font-weight: 700;
  color: var(--brand);
}
.face.current > span {
  outline: 2px solid var(--brand);
  outline-offset: 2px;
}
.everyone {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--soft);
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
  border-radius: 17px;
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
  margin: 8px 0 9px;
  color: var(--brand);
  font-size: 13px;
}
.timeline-item {
  min-width: 0;
}
.keyword input {
  flex: 1;
}
.keyword .btn {
  flex: none;
  white-space: nowrap;
}
@media (max-width: 899px) {
  .timeline .page-title {
    margin-bottom: 14px;
  }
  .timeline .card.stack {
    gap: 10px;
    padding: 12px;
  }
  .faces {
    gap: 12px;
    padding-bottom: 0;
  }
  .face {
    padding-block: 5px;
  }
  .day-link {
    margin: 4px 0 7px;
  }
}
</style>
