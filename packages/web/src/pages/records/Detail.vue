<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  MapPin,
  PenLine,
  Trash2,
  CalendarDays,
  Footprints,
  ChevronLeft,
  NotebookPen,
  Clock3,
  PanelsTopLeft,
} from 'lucide-vue-next'
import type { FeedRecord } from '@/types'
import { api, mediaUrl } from '@/api/client'
import { localInput } from '@/time'
import { markRead, countdown, useMomentClock } from '../places/freshness'
import { useExpiry } from './expiry'
import { usePlaceLetters } from './placeLetters'
import ReactionBar from './ReactionBar.vue'
import SharedWishes from './SharedWishes.vue'
import RelayLink from './RelayLink.vue'
import RelayStart from './RelayStart.vue'
import { useApp } from '@/store'
import { permissions, reactions, recordTime } from './shared'
import Avatar from '@/components/Avatar.vue'
import RecordActions from '@/components/RecordActions.vue'
import PostKind from '@/components/PostKind.vue'
import MateSuggestion from '@/components/MateSuggestion.vue'
import Comments from './Comments.vue'
import ReportButton from '@/components/ReportButton.vue'
import PhotoViewer from '@/components/PhotoViewer.vue'
import PlaceHistory from '../life/PlaceHistory.vue'
const app = useApp(),
  route = useRoute(),
  router = useRouter()
const path = '/records/' + route.params.id
const clock = useMomentClock()
const item = ref<FeedRecord>(),
  error = ref(''),
  loading = ref(false),
  photo = ref('')
const mine = computed(() => !!item.value && item.value.author.id === app.me?.id)
const { hint: letterHint, unread: letters } = usePlaceLetters(() =>
  mine.value && item.value?.place?.kind === 'place' ? item.value.place.id : undefined,
)
const comments = ref<InstanceType<typeof Comments>>()
function back() {
  history.state?.back ? router.back() : router.replace('/')
}
let generation = 0
async function load() {
  const token = ++generation
  try {
    const result = await api<FeedRecord>(path)
    if (token !== generation) return
    if (result.visibility === 'public' || result.visibility === 'selected')
      markRead(app.me?.id, result.id, result.version)
    item.value = result
    if (!result.media_ids.includes(photo.value)) photo.value = ''
    error.value = ''
  } catch (e) {
    if (token === generation) {
      error.value = (e as Error).message
      item.value = undefined
      photo.value = ''
    }
  }
}
useExpiry(
  () => (item.value ? [item.value] : []),
  () => {
    const own = mine.value
    generation++
    item.value = undefined
    photo.value = ''
    if (own) void load()
    else error.value = '这条分享已到期'
  },
)
async function act(type: 'delete' | 'private') {
  if (!item.value || loading.value) return
  const record = item.value
  let message = type === 'delete' ? '确定删除这条足迹及关联图片吗？' : '收回后这条记录将仅自己可见。'
  if (record.relay) {
    message +=
      record.id === record.relay.source_id ? '这会结束你发起的街角接力。' : '这张照片也会移出街角接力。'
  }
  if (!(await app.confirm(message))) return
  if (!item.value) return
  loading.value = true
  try {
    if (type === 'delete') {
      await api(path, { method: 'DELETE' })
      router.replace('/me/records')
      return
    }
    await api(path + '/audience', {
      method: 'PUT',
      headers: { 'If-Match': String(item.value.version) },
      body: JSON.stringify({ visibility: 'private', recipient_ids: [] }),
    })
    await load()
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    loading.value = false
  }
}
let timer = 0
onMounted(() => {
  load()
  window.addEventListener('focus', load)
  timer = window.setInterval(() => {
    if (!document.hidden && !loading.value) load()
  }, 20000)
})
onBeforeUnmount(() => {
  window.removeEventListener('focus', load)
  clearInterval(timer)
})
</script>
<template>
  <section class="page entry">
    <header class="page-title" :class="{ own: mine, 'mobile-toolbar': mine }">
      <h1 v-if="mine" class="only-mobile">帖子详情</h1>
      <button class="btn sm desktop-back" @click="back"><ChevronLeft :size="17" />返回</button
      ><RouterLink v-if="mine" to="/record" class="btn sm"><Footprints :size="17" />再记一条</RouterLink>
    </header>
    <div v-if="error" class="empty card">{{ error }}<RouterLink to="/" class="btn">回到首页</RouterLink></div>
    <article v-else-if="item" class="card stack">
      <header class="between">
        <RouterLink :to="'/users/' + item.author.id" class="row author"
          ><Avatar :user="item.author" :size="44" /><span
            ><b>{{ item.author.display_name }}</b
            ><small class="muted">{{ recordTime(item) }} · {{ permissions[item.visibility] }}</small></span
          ></RouterLink
        >
        <div class="row">
          <PostKind :kind="item.kind" /><ReportButton v-if="!mine" kind="record" :id="item.id" />
        </div>
      </header>
      <div v-if="item.expires_at" class="timed">
        <Clock3 :size="16" />
        <span v-if="item.expired">分享已到期 · 已转为仅自己可见</span>
        <span v-else>限时分享 · {{ countdown(item.expires_at, clock) }}</span>
        <button v-if="!item.expired && mine" type="button" :disabled="loading" @click="act('private')">
          提前结束
        </button>
      </div>
      <div
        v-if="item.media_ids.length"
        class="gallery"
        :class="{
          single: item.media_ids.length === 1,
          pair: item.media_ids.length === 2 || item.media_ids.length === 4,
        }"
      >
        <button v-for="mid in item.media_ids" :key="mid" @click="photo = mid">
          <img :src="mediaUrl(mid, item.media_ids.length > 1)" alt="查看足迹照片" />
        </button>
      </div>
      <audio
        v-if="item.voice_ms"
        class="voice-clip"
        :src="'/api/v1' + path + '/voice?v=' + item.version"
        :aria-label="'语音足迹 · ' + Math.ceil(item.voice_ms / 1000) + ' 秒'"
        controls
        preload="none"
      />
      <p v-if="item.body || (!item.media_ids.length && !item.voice_ms)" class="body-text">
        {{ item.body || (!item.media_ids.length ? '在这里留了个足迹' : '') }}
      </p>
      <small v-if="mine && item.duration_minutes != null" class="muted"
        >停留 {{ item.duration_minutes }} 分钟</small
      >
      <div v-if="item.kind === 'review'" class="experience">
        <div class="row wrap">
          <b><NotebookPen :size="16" /> 地点体验</b
          ><span v-if="item.experience.cost_minor != null">人均 ¥{{ item.experience.cost_minor / 100 }}</span
          ><span v-if="item.experience.wait_min != null">等候 {{ item.experience.wait_min }} 分钟</span>
        </div>
        <p v-if="item.experience.highlights">亮点 · {{ item.experience.highlights }}</p>
        <p v-if="item.experience.tips">提醒 · {{ item.experience.tips }}</p>
      </div>
      <div v-if="item.place || item.topics.length" class="row wrap">
        <RouterLink v-if="item.place" class="chip active" :to="'/places/' + item.place.id"
          ><MapPin :size="15" />{{ item.place.name }}</RouterLink
        ><span class="pill" v-for="t in item.topics" :key="t.name">#{{ t.name }}</span>
      </div>
      <RecordActions :record="item" detail @comment="comments?.focus()" />
      <RelayLink v-if="item.relay" :relay="item.relay" :photo="item.id" />
      <MateSuggestion v-if="item.visibility === 'public'" :record="item" />
      <PlaceHistory
        v-if="mine && item.place && item.media_ids.length"
        :key="item.place.id"
        :place-id="item.place.id"
        :focus="item.id"
      />
      <section v-if="mine && item.recipients?.length" class="stack">
        <h3>仅分享给</h3>
        <div class="row wrap">
          <RouterLink
            v-for="r in item.recipients"
            :key="r.id"
            class="recipient row"
            :to="{
              path: '/me/pair/' + r.id,
              query: {
                date: localInput(item.occurred_at, app.me?.timezone).slice(0, 10),
                moment: item.id,
              },
            }"
            ><Avatar :user="r" :size="28" />{{ r.display_name
            }}<b v-if="r.reaction">· {{ reactions[r.reaction] }}</b
            ><PanelsTopLeft :size="15" aria-label="两人回看"
          /></RouterLink>
        </div>
        <SharedWishes
          v-if="item.recipients.some((r) => r.reaction === 'together')"
          :key="item.id"
          :id="item.id"
          @unavailable="load"
        />
      </section>
      <div v-if="!mine && item.visibility === 'selected'" class="reply-block">
        <div class="between">
          <h3>回应一下</h3>
          <RouterLink
            class="replay"
            :to="{
              path: '/me/pair/' + item.author.id,
              query: {
                date: localInput(item.occurred_at, app.me?.timezone).slice(0, 10),
                moment: item.id,
              },
            }"
            ><PanelsTopLeft :size="16" />两人回看</RouterLink
          >
        </div>
        <ReactionBar
          :id="item.id"
          :value="item.my_reaction"
          @change="item.my_reaction = $event"
          @unavailable="load"
        />
      </div>
      <footer v-if="mine" class="row wrap controls">
        <template v-if="item.place?.kind === 'place'">
          <RouterLink
            v-if="letters.length"
            class="btn primary sm"
            :to="{ path: '/me/capsules', query: { at: item.place.id } }"
            >{{ letterHint }}</RouterLink
          >
          <RouterLink class="btn sm" :to="{ path: '/me/capsules', query: { write: item.place.id } }"
            >写时光胶囊</RouterLink
          >
        </template>
        <RelayStart
          v-if="
            !item.relay &&
            item.visibility === 'public' &&
            item.kind === 'note' &&
            item.media_ids.length &&
            item.place?.kind === 'place' &&
            item.display_location_id === item.place.id
          "
          :record="item"
          @refresh="load"
        />
        <RouterLink class="btn sm" :to="'/record?edit=' + item.id"
          ><PenLine :size="15" />编辑与分享</RouterLink
        ><button
          class="btn sm"
          v-if="item.visibility !== 'private' && !item.expires_at"
          @click="act('private')"
        >
          收回</button
        ><RouterLink class="btn sm" :to="'/day/' + item.author.id + '?date=' + item.occurred_at.slice(0, 10)"
          ><CalendarDays :size="15" />查看这一天</RouterLink
        ><button type="button" class="icon-btn" aria-label="删除足迹" @click="act('delete')">
          <Trash2 :size="17" />
        </button>
      </footer>
    </article>
    <Comments
      v-if="item"
      ref="comments"
      :key="item.id + ':' + item.visibility"
      :record="item"
      @count="item.comment_count = $event"
      @unavailable="load"
    />
    <PhotoViewer v-if="photo && item" v-model="photo" :ids="item.media_ids" alt="足迹原图" />
  </section>
</template>
<style scoped>
.entry {
  max-width: 740px;
}
.voice-clip {
  width: min(100%, 390px);
  min-width: 0;
  height: 48px;
}
.reply-block {
  border-top: 1px solid var(--line);
  padding-top: 8px;
}
.reply-block :deep(.replies) {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.reply-block :deep(.shared-wishes) {
  margin-top: 12px;
}
@media (max-width: 520px) {
  .reply-block :deep(.replies button) {
    flex-direction: column;
    border-radius: 14px;
    padding: 9px 2px;
  }
}
@media (max-width: 355px) {
  .reply-block :deep(.replies) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.timed,
.recipient,
.replay {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--brand-strong);
  font-size: 13px;
  min-height: 44px;
}
.recipient,
.timed {
  background: var(--soft);
  padding: 6px 11px;
  border-radius: 15px;
}
.timed:has(button) {
  padding-block: 0;
}
.timed button {
  margin-left: auto;
  min-height: 44px;
  font-weight: 700;
}
.replay {
  font-weight: 650;
}
.recipient:hover,
.replay:hover,
.timed button:hover {
  color: var(--brand);
  text-decoration: underline;
}
.entry small {
  display: block;
}
.author b {
  font-size: 16px;
}
.author:hover b {
  color: var(--brand);
}
.body-text {
  white-space: pre-wrap;
  font-size: 17px;
  line-height: 1.8;
}
.body-text:empty {
  display: none;
}
.gallery {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
  border-radius: 16px;
  overflow: hidden;
}
.gallery button {
  border-radius: 7px;
  overflow: hidden;
  cursor: zoom-in;
  outline-offset: -4px;
}
.gallery button:focus-visible {
  outline: 3px solid var(--sun);
}
.gallery.pair {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.gallery img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  transition: transform 0.24s ease;
}
@media (hover: hover) {
  .gallery:not(.single) button:hover img {
    transform: scale(1.03);
  }
}
.gallery.single {
  grid-template-columns: 1fr;
}
.single img {
  aspect-ratio: auto;
  max-height: 510px;
  object-fit: contain;
  background: var(--bg);
}
.controls {
  padding-top: 18px;
  border-top: 1px solid var(--line);
}
.controls button:last-child {
  margin-left: auto;
  color: var(--danger);
}
.experience {
  background: #fff8e6;
  padding: 15px;
  border-radius: 16px;
  font-size: 14px;
  color: #85471d;
}
.experience .row {
  gap: 5px 14px;
}
.experience b {
  margin-right: auto;
}
.experience p {
  margin-top: 6px;
  color: #665240;
}
@media (max-width: 899px) {
  .desktop-back,
  .page-title:not(.own) {
    display: none;
  }
  .page-title.own {
    justify-content: flex-end;
    margin-bottom: 10px;
  }
  .entry .between {
    gap: 6px;
  }
  .entry .between .row {
    gap: 6px;
  }
  .entry .between .row:last-child {
    flex: none;
  }
  .entry small {
    font-size: 12px;
  }
  .controls {
    gap: 5px;
    padding-top: 12px;
  }
  .controls .btn {
    padding-inline: 9px;
    gap: 4px;
  }
  .body-text {
    font-size: 16px;
  }
}
</style>
