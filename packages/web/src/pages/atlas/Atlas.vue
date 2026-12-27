<script setup lang="ts">
import { provide, computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  BookHeart,
  Camera,
  Waypoints,
  Heart,
  Plus,
  ArrowLeft,
  ChevronRight,
  Settings2,
  Map,
  BookOpen,
  RefreshCw,
  LockKeyhole,
} from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import { createAtlas, atlasKey, photos, status, dateLabel } from './state'
import Overlap from './Overlap.vue'
import Duets from './Duets.vue'
import MeetHalfway from './MeetHalfway.vue'
import AtlasMap from './AtlasMap.vue'
import Highlights from './Highlights.vue'
import TripEditor from './TripEditor.vue'
import Reader from './Reader.vue'
import Dialogs from './Dialogs.vue'
import Members from './Members.vue'
import './atlas.css'
const a = createAtlas()
const route = useRoute()
const router = useRouter()
provide(atlasKey, a)
const invitations = computed(() => a.members.filter((m) => m.status === 'pending' && m.incoming))
const albums = computed(() => a.trips.filter((t) => t.finished))
const upcoming = computed(() => a.trips.filter((t) => !t.finished))
const recent = computed(() => albums.value[0] || upcoming.value[0])
const showMap = ref(false)
const overlap = ref(false)
const pairing = computed(() => !a.trip && route.query.view === 'duets')
const meeting = computed(() => !a.trip && route.query.view === 'meet')
const exploring = computed(() => meeting.value || pairing.value)
const incoming = computed(() => a.state.duets?.some((page) => !page.completed_at && page.sender_id !== a.uid))
const shared = computed(() => !a.trip && (showMap.value || !recent.value))
watch([() => a.member?.id, () => a.trip?.id, () => route.query.view], () => {
  showMap.value = !a.trip && route.query.view === 'map'
  overlap.value = false
})
function switchView(common: boolean) {
  a.resetMap()
  showMap.value = common
  if (exploring.value || (route.query.view === 'map' && !common)) {
    router.replace({ path: '/me/atlas', query: { space: a.member?.id, view: common ? 'map' : undefined } })
  }
}
function openView(view: 'duets' | 'meet') {
  if (route.query.view !== view) router.push({ path: '/me/atlas', query: { space: a.member?.id, view } })
}
function showCrossings() {
  switchView(true)
  a.filter = '都来过'
  requestAnimationFrame(() => document.querySelector('.atlas-map')?.scrollIntoView({ block: 'start' }))
}
</script>
<template>
  <section class="atlas stack">
    <header class="between wrap" :class="{ 'compact-views': exploring && !overlap && a.member }">
      <div class="row">
        <RouterLink v-if="!a.trip" to="/me" class="icon-btn" aria-label="返回我的"><ArrowLeft /></RouterLink>
        <button v-else class="icon-btn" aria-label="返回" @click="a.reading ? a.go(a.trip) : a.go()">
          <ArrowLeft />
        </button>
        <div>
          <h1>{{ a.trip?.title || '我们的地图册' }}</h1>
          <div v-if="a.member" class="muted small byline">
            {{
              a.trip ? dateLabel(a.trip) : a.app.me?.display_name + '  &  ' + a.member.partner.display_name
            }}
            · {{ a.member.demo ? '共享示例，请勿上传私人照片' : '仅两人可见' }}
          </div>
        </div>
      </div>
      <div class="row actions">
        <button v-if="!a.trip && a.member" class="btn sm" :aria-pressed="overlap" @click="overlap = !overlap">
          <Heart :size="15" />{{
            overlap ? (meeting ? '回到中间见' : pairing ? '回到同题一拍' : '回到地图册') : '时空重叠'
          }}
        </button>
        <button v-if="a.trip" class="btn sm" @click="a.go(a.trip, !a.reading)">
          <component :is="a.reading ? Map : BookOpen" :size="16" />{{ a.reading ? '编辑行程' : '翻阅纪念册' }}
        </button>
        <button v-else-if="a.member && !overlap && !exploring" class="btn primary" @click="a.open('trip')">
          <Plus :size="17" />新建旅行
        </button>
        <button class="icon-btn" aria-label="刷新地图册" @click="a.refresh()">
          <RefreshCw :size="17" />
        </button>
        <button v-if="a.member" class="icon-btn" aria-label="管理地图册" @click="a.open('manage')">
          <Settings2 :size="20" />
        </button>
      </div>
    </header>
    <p v-if="a.error && !a.dialog" class="atlas-error" role="alert">
      {{ a.error }}
    </p>
    <div v-if="!a.loaded && !a.error" class="empty">正在打开地图册…</div>
    <template v-else-if="!a.member">
      <div class="welcome">
        <BookHeart :size="41" />
        <h2>把一起走过的路，装进一本书</h2>
        <p>和一位好友共同选地点、排日程，把两部手机里的照片放进同一站。</p>
        <small><LockKeyhole :size="14" /> 对方确认后开启，仅从双方指定分享过的足迹中找交集。</small>
      </div>
      <Members />
    </template>
    <template v-else>
      <button v-if="invitations.length" class="btn" @click="a.open('manage')">
        有 {{ invitations.length }} 条待确认的地图册邀请
        <ChevronRight :size="16" />
      </button>
      <div v-if="!overlap" class="map-stage stack">
        <nav v-if="!a.trip" class="atlas-switch" aria-label="地图册视图">
          <button v-if="recent" :aria-pressed="!showMap && !exploring" @click="switchView(false)">
            <BookOpen :size="16" /> 旅行册
          </button>
          <button :aria-pressed="shared && !exploring" @click="switchView(true)">
            <Map :size="16" /> 共同地图
          </button>
          <button :aria-pressed="meeting" @click="openView('meet')"><Waypoints :size="16" /> 中间见</button>
          <button :aria-pressed="pairing" @click="openView('duets')">
            <Camera :size="16" /> 同题一拍<i
              v-if="incoming && !pairing"
              class="pending-photo"
              aria-hidden="true"
            />
          </button>
        </nav>
        <AtlasMap v-if="!exploring" :key="a.trip?.id || a.member.id" :shared="shared" />
      </div>
      <Overlap v-if="overlap" :key="a.member.id" />
      <MeetHalfway v-else-if="meeting" :key="a.member.id" />
      <Duets v-else-if="pairing" :key="a.member.id" />
      <Reader v-else-if="a.reading && a.trip" :key="a.trip.id" :trip="a.trip" />
      <TripEditor v-else-if="a.trip" :trip="a.trip" :key="a.trip.id" />
      <div v-else v-show="!showMap || !recent" class="atlas-layout">
        <Highlights :key="a.member.id" @crossings="showCrossings" />
        <div class="stack">
          <button v-if="recent" class="hero" @click="a.go(recent, recent.finished)">
            <img v-if="recent.cover" :src="mediaUrl(recent.cover, true)" alt="" />
            <div>
              <small><BookOpen :size="16" /> {{ recent.finished ? '最近的纪念册' : '继续整理' }}</small>
              <h2>{{ recent.title }}</h2>
              <p>{{ dateLabel(recent) }} · {{ recent.stops.length }} 站</p>
            </div>
            <ChevronRight />
          </button>
          <div v-else class="welcome">
            <BookOpen :size="32" />
            <h2>从一趟旅行开始</h2>
            <p>先收藏想去的地点，也可以补记以前的旅行。</p>
            <button class="btn" @click="a.open('trip')">创建第一趟旅行</button>
          </div>
          <div v-if="a.kept.length" class="keeps stack">
            <h3>留给下次 · {{ a.kept.length }}</h3>
            <button
              class="between"
              v-for="{ p, t } in a.kept"
              :key="p.id"
              @click="a.open('plan', { place: a.spots[p.place_id], source: p })"
            >
              <span
                ><b>{{ a.spots[p.place_id].name }}</b
                ><small>{{ p.reason || t.title }}</small></span
              ><span class="row">安排 <Plus :size="15" /></span>
            </button>
          </div>
          <div
            v-for="section in [
              { name: '旅行计划', books: upcoming },
              { name: '旅行册', books: albums },
            ]"
            :key="section.name"
          >
            <template v-if="section.books.length"
              ><h3 class="section-label">{{ section.name }} · {{ section.books.length }}</h3>
              <div class="paper">
                <div v-for="t in section.books" :key="t.id" class="row trip-row">
                  <button class="row grow" @click="a.go(t, t.finished)">
                    <img v-if="t.cover" :src="mediaUrl(t.cover, true)" alt="" loading="lazy" /><span
                      v-else
                      class="paper-icon"
                      ><Map :size="22"
                    /></span>
                    <span class="grow"
                      ><b>{{ t.title }}</b
                      ><small
                        >{{ t.start }} ·
                        {{
                          t.finished
                            ? t.stops.length + ' 站 · ' + photos(t).length + ' 张照片'
                            : status(t) + ' · ' + t.plans.length + ' 项计划'
                        }}</small
                      ></span
                    >
                  </button>
                  <button class="chip" @click="a.go(t)">
                    {{ t.finished ? '整理' : '查看' }}
                  </button>
                </div>
              </div></template
            >
          </div>
        </div>
      </div>
    </template>
    <Dialogs v-if="a.dialog" :key="a.dialog" />
  </section>
</template>
