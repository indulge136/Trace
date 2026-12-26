<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { isDay } from '@/time'
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  Images,
  Map as MapIcon,
  PencilLine,
  RotateCcw,
  Sprout,
  Users,
  CalendarDays,
} from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import { recordPreview } from '../records/shared'
import { useApp } from '@/store'
import Modal from '@/components/Modal.vue'
import {
  dateLabel,
  dayOf,
  minutesLabel,
  newPlaceIds,
  shift,
  spotsOf,
  topByFrequency,
  useJournal,
  within,
} from './journal'
import { drawPoster, themes, type Poster } from './poster'
import './life.css'

const app = useApp()
const { today, entries, loading, error, load } = useJournal()
const month = useRoute().query.month
const fromCalendar = typeof month === 'string' && isDay(month + '-01') && month + '-01' <= today
const unit = ref<'week' | 'month' | 'year'>(fromCalendar ? 'month' : 'week')
const labels = { week: '周报', month: '月报', year: '年报' }
const date = ref(fromCalendar ? month + '-01' : today)
function chooseDate(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.value && input.validity.valid) date.value = input.value
  else input.value = date.value
}
function start(day: string, offset = 0) {
  const d = new Date(day + 'T00:00:00Z')
  if (unit.value === 'week') return shift(day, (-(d.getUTCDay() + 6) % 7) + 7 * offset)
  if (unit.value === 'month') d.setUTCMonth(d.getUTCMonth() + offset, 1)
  else d.setUTCFullYear(d.getUTCFullYear() + offset, 0, 1)
  return d.toISOString().slice(0, 10)
}
const range = computed(() => ({ since: start(date.value), until: shift(start(date.value, 1), -1) }))
const first = computed(() => (entries.value.length ? dayOf(entries.value[entries.value.length - 1]) : today))
const current = computed(() => range.value.until >= today)
const periodLabel = computed(() => {
  const { since, until } = range.value
  if (unit.value === 'year') return since.slice(0, 4) + ' 年'
  if (unit.value === 'month') return since.slice(0, 4) + ' 年 ' + Number(since.slice(5, 7)) + ' 月'
  return since.slice(0, 4) + ' · ' + dateLabel(since) + ' — ' + dateLabel(until)
})
const entriesInPeriod = computed(() => entries.value.filter((row) => within(row, range.value)))
const onThisDay = computed(() =>
  entries.value.filter((e) => dayOf(e).slice(5) === today.slice(5) && dayOf(e) < today),
)
const places = computed(() =>
  spotsOf(entriesInPeriod.value).sort((a, b) => b.days - a.days || b.entries.length - a.entries.length),
)
const mostVisited = computed(() => places.value[0])
const newIds = computed(() => newPlaceIds(entries.value, range.value))
const totalMins = computed(() => places.value.reduce((sum, p) => sum + p.minutes, 0))
const topics = computed(() => topByFrequency(entriesInPeriod.value.flatMap((e) => e.topics)).slice(0, 3))
const cities = computed(() => [...new Set(places.value.flatMap((p) => p.city || []))])
const shares = computed(() =>
  topByFrequency(entriesInPeriod.value.flatMap((e) => Object.keys(e.shared_with))),
)
const firstFriend = computed(() => {
  if (!shares.value.length) return null
  const [id, count] = shares.value[0]
  const latest = entriesInPeriod.value.find((e) => e.shared_with[id])!
  return { id, count, name: latest.shared_with[id], date: dayOf(latest) }
})
const mapLink = computed(() => ({
  path: '/me/life',
  query: { since: range.value.since, until: current.value ? today : range.value.until },
}))
const photos = computed(() => entriesInPeriod.value.flatMap((entry) => entry.media_ids))
const stats = computed<Poster['stats']>(() => [
  [entriesInPeriod.value.length, '条足迹'],
  [places.value.length, '个地点'],
  [newIds.value.size, '个新发现'],
])
const title = ref('')
const theme = ref(0)
const selected = ref<string[]>([])
const editing = ref(false)
const draft = ref({ title: '', theme: 0, photos: [] as string[] })
const posterUrl = ref('')
const posterError = ref('')
const retry = ref(0)
function edit() {
  draft.value = { title: title.value, theme: theme.value, photos: [...selected.value] }
  editing.value = true
}
function toggle(id: string) {
  const index = draft.value.photos.indexOf(id)
  if (index >= 0) draft.value.photos.splice(index, 1)
  else if (draft.value.photos.length < 5) draft.value.photos.push(id)
}
function apply() {
  title.value = draft.value.title.trim()
  selected.value = [...draft.value.photos]
  theme.value = draft.value.theme
  editing.value = false
}
watch(
  entriesInPeriod,
  (rows) => {
    const name = app.me?.display_name || '我'
    title.value = Array.from(name).slice(0, 8).join('') + '的足迹' + labels[unit.value]
    selected.value = rows.flatMap((row) => row.media_ids.slice(0, 1)).slice(0, 4)
  },
  { immediate: true },
)
const poster = computed<Poster>(() => ({
  title: title.value,
  period: periodLabel.value,
  stats: stats.value,
  photos: selected.value,
  theme: theme.value,
}))
watch(
  [poster, retry],
  async ([data], _, cleanup) => {
    posterUrl.value = ''
    posterError.value = ''
    if (!entriesInPeriod.value.length) return
    let outdated = false
    let url = ''
    cleanup(() => {
      outdated = true
      if (url) URL.revokeObjectURL(url)
    })
    try {
      const blob = await drawPoster(data)
      if (!outdated) {
        url = URL.createObjectURL(blob)
        posterUrl.value = url
      }
    } catch {
      if (!outdated) posterError.value = '图片暂时无法生成，可重新选择照片或重试。'
    }
  },
  { flush: 'post' },
)
</script>
<template>
  <section class="page stack life-page">
    <header class="life-heading between">
      <RouterLink class="row" to="/me"
        ><ChevronLeft :size="19" />
        <h1>足迹回忆</h1></RouterLink
      >
      <RouterLink class="chip" :to="mapLink"><MapIcon :size="16" />这段时间的地图</RouterLink>
    </header>
    <div v-if="loading" class="empty" role="status">正在整理足迹…</div>
    <div v-else-if="error" class="empty">
      <p>{{ error }}</p>
      <button class="btn" @click="load">重试</button>
    </div>
    <template v-else>
      <div class="period-pick">
        <div class="report-tabs" aria-label="回顾周期" role="group">
          <button v-for="(label, key) in labels" :key="key" :aria-pressed="key === unit" @click="unit = key">
            {{ label }}
          </button>
        </div>
        <div class="row choose-date">
          <button
            class="icon-btn"
            aria-label="上一时段"
            :disabled="range.since <= first"
            @click="date = start(date, -1)"
          >
            <ChevronLeft :size="18" />
          </button>
          <label
            >{{ periodLabel
            }}<input
              :value="date"
              type="date"
              aria-label="回看指定日期"
              :min="first"
              :max="today"
              @change="chooseDate"
          /></label>
          <button class="icon-btn" aria-label="下一时段" :disabled="current" @click="date = start(date, 1)">
            <ChevronRight :size="18" />
          </button>
        </div>
      </div>
      <div v-if="entriesInPeriod.length" class="report-layout" :key="range.since + unit">
        <div class="poster">
          <img
            v-if="posterUrl"
            :src="posterUrl"
            :alt="title + '，' + periodLabel + '，' + stats.map(([value, label]) => value + label).join('，')"
            class="artwork"
          />
          <div v-else-if="posterError" class="empty" role="alert">
            <p>{{ posterError }}</p>
            <button class="btn sm" @click="retry++">重试</button>
          </div>
          <div v-else class="empty" role="status">生成回忆海报…</div>
          <div class="row controls">
            <button class="btn grow" @click="edit"><PencilLine :size="16" />编辑海报</button>
            <a
              v-if="posterUrl"
              class="btn primary grow"
              :href="posterUrl"
              :download="'Trace-' + range.since + '-' + labels[unit] + '.png'"
              ><Download :size="16" />保存图片</a
            >
          </div>
        </div>
        <div class="stack">
          <section class="card report-detail">
            <h2>生活片段</h2>
            <RouterLink
              v-if="mostVisited"
              class="life-row"
              :to="{ path: '/places/' + mostVisited.id, query: { tab: 'mine' } }"
            >
              <i><MapIcon :size="19" /></i
              ><span
                ><small>最常去 · 到访 {{ mostVisited.days }} 天</small><b>{{ mostVisited.name }}</b></span
              ><ChevronRight :size="17" />
            </RouterLink>
            <RouterLink class="life-row" :to="mapLink">
              <i><Sprout :size="20" /></i>
              <span
                ><small
                  >探索了 {{ newIds.size }} 个新地点{{
                    totalMins ? ' · 记录停留 ' + minutesLabel(totalMins) : ''
                  }}</small
                >
                <b>回看地图{{ cities.length ? ' · ' + cities.join(' · ') : '' }}</b></span
              ><ChevronRight :size="17" />
            </RouterLink>
            <RouterLink
              v-if="firstFriend"
              class="life-row"
              :to="{ path: '/me/pair/' + firstFriend.id, query: { date: firstFriend.date } }"
            >
              <i><Users :size="20" /></i
              ><span
                ><small>分享了 {{ firstFriend.count }} 条足迹给</small><b>{{ firstFriend.name }}</b></span
              ><ChevronRight :size="17" />
            </RouterLink>
            <div class="life-row">
              <i><Images :size="18" /></i
              ><span
                ><small>足迹相册</small
                ><b
                  >{{ photos.length }} 张照片 ·
                  {{ entriesInPeriod.filter((e) => e.kind === 'review').length }} 条探店</b
                ></span
              >
            </div>
            <div v-if="topics.length" class="row wrap topic-list">
              <span v-for="[tag, count] in topics" :key="tag">#{{ tag }} · {{ count }}</span>
            </div>
          </section>
          <button v-if="!current" type="button" class="text-link" @click="date = today">
            <RotateCcw :size="15" />回到本{{ labels[unit][0] }}
          </button>
        </div>
      </div>
      <article v-else class="card empty">
        <CalendarDays />
        <p>这段时间还没有足迹</p>
        <button v-if="!current" class="btn" @click="date = today">回到本{{ labels[unit][0] }}</button>
        <RouterLink class="btn primary" to="/me/journey?mode=photos">从相册整理</RouterLink>
      </article>
      <article v-if="onThisDay.length" class="card memories">
        <h2>往年今天</h2>
        <RouterLink v-for="row in onThisDay" :key="row.id" :to="'/records/' + row.id" class="life-row">
          <img v-if="row.media_ids.length" :src="mediaUrl(row.media_ids[0], true)" alt="" />
          <span
            ><small>{{ dayOf(row) }} · {{ row.place?.name || '往日足迹' }}</small
            ><b>{{ recordPreview(row, '回看这一天') }}</b></span
          ><ChevronRight :size="16" />
        </RouterLink>
      </article>
      <Modal v-model="editing" title="编辑海报">
        <form class="stack" @submit.prevent="apply">
          <label class="field">标题<input v-model="draft.title" maxlength="18" required /></label>
          <div class="row wrap" role="group" aria-label="配色">
            <button
              v-for="(color, index) in themes"
              type="button"
              :key="index"
              class="chip sample-color"
              :style="{ background: color.paper, color: color.ink }"
              :aria-pressed="draft.theme === index"
              @click="draft.theme = index"
            >
              <Check v-if="draft.theme === index" :size="15" />{{ color.name }}
            </button>
          </div>
          <p v-if="photos.length" class="small muted">先选封面，最多 5 张。图片仅保存到本机。</p>
          <div v-if="photos.length" class="photo-choice">
            <button
              v-for="(id, index) in photos"
              :key="id"
              type="button"
              :aria-label="'选择照片 ' + (index + 1)"
              :aria-pressed="draft.photos.includes(id)"
              :disabled="draft.photos.length === 5 && !draft.photos.includes(id)"
              @click="toggle(id)"
            >
              <img :src="mediaUrl(id, true)" alt="" loading="lazy" />
              <b v-if="draft.photos.includes(id)">{{ draft.photos.indexOf(id) + 1 }}</b>
            </button>
          </div>
          <button class="btn primary" :disabled="!draft.title.trim()">预览海报</button>
        </form>
      </Modal>
    </template>
  </section>
</template>
<style scoped>
.period-pick {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.report-tabs {
  display: flex;
  gap: 4px;
  border-radius: 20px;
  background: #e6eee7;
  padding: 4px;
}
.report-tabs button {
  min-height: 37px;
  min-width: 70px;
  color: var(--muted);
  font-weight: 650;
  border-radius: 16px;
  flex: 1;
}
.report-tabs [aria-pressed='true'] {
  color: var(--brand-strong);
  background: white;
  box-shadow: 0 2px 5px #214f3421;
}
.choose-date label {
  display: grid;
  place-items: center;
  position: relative;
  min-height: 42px;
  font-size: 14px;
  font-weight: 700;
}
.choose-date label:focus-within {
  outline: 2px solid var(--leaf);
}
.choose-date input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}
.choose-date input::-webkit-calendar-picker-indicator {
  width: 100%;
  height: 100%;
  position: absolute;
  inset: 0;
  cursor: pointer;
}
.report-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.12fr) minmax(0, 1fr);
  align-items: start;
  gap: 16px;
  animation: life-in 0.25s ease-out;
}
.artwork {
  width: 100%;
  border-radius: 22px;
  box-shadow: 0 4px 16px #2555450d;
}
.controls {
  margin-top: 12px;
}
.report-detail .life-row:nth-child(3) i {
  background: var(--paper);
}
.report-detail .life-row:nth-child(3) i svg {
  color: var(--apricot);
}
.topic-list {
  margin-top: 14px;
  font-size: 13px;
  color: var(--brand);
  font-weight: 650;
}
.photo-choice {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 7px;
}
.photo-choice button {
  position: relative;
  aspect-ratio: 1;
  border-radius: 13px;
  overflow: hidden;
}
.photo-choice img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.photo-choice b {
  position: absolute;
  right: 5px;
  top: 5px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--brand);
  color: white;
  width: 23px;
  height: 23px;
  border: 1px solid white;
}
.photo-choice button[aria-pressed='true'] {
  box-shadow: 0 0 0 2px var(--brand);
}
.sample-color {
  min-height: 40px;
  flex: 1;
}
@media (max-width: 700px) {
  .report-layout {
    grid-template-columns: minmax(0, 1fr);
  }
  .report-tabs,
  .choose-date {
    width: 100%;
  }
  .choose-date {
    justify-content: space-between;
  }
  .period-pick {
    gap: 4px;
  }
  .artwork {
    max-width: 420px;
    margin: auto;
  }
}
</style>
