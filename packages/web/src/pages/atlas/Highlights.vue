<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  BookmarkCheck,
  CalendarHeart,
  ChevronDown,
  ChevronRight,
  Footprints,
  Heart,
  Image as ImageIcon,
  MapPin,
  PanelsTopLeft,
} from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import { useAtlas } from './state'
import { useRouter } from 'vue-router'
import Coincidences from '../records/Coincidences.vue'

const a = useAtlas()
const router = useRouter()
function replay(item: { id: string; occurred_at: string }) {
  return {
    path: '/me/pair/' + a.member?.partner.id,
    query: { date: item.occurred_at.slice(0, 10), moment: item.id },
  }
}
const emit = defineEmits<{ crossings: [] }>()
const year = ref('')
const years = computed(() => [...new Set(a.stopList.map(({ s }) => s.day.slice(0, 4)))].sort().reverse())
watch(years, (choices) => {
  if (!choices.includes(year.value)) year.value = ''
})
const entries = computed(() =>
  a.stopList
    .filter(({ s }) => s.day.startsWith(year.value))
    .sort((x, y) => Date.parse(x.s.at) - Date.parse(y.s.at)),
)
const first = computed(() => entries.value[0])
const places = computed(() => [...new Set(entries.value.map(({ s }) => s.place_id))].map((id) => a.spots[id]))
const cities = computed(() => [...new Set(places.value.map((p) => p.city).filter(Boolean))])
const photoCount = computed(() =>
  entries.value.reduce((n, { s }) => n + s.entries.reduce((acc, e) => acc + e.photos.length, 0), 0),
)
const expanded = ref(false)
const visible = computed(() => (expanded.value ? a.moments : a.moments.slice(0, 4)))
</script>
<template>
  <section v-if="a.member" class="highlights">
    <div class="heading">
      <RouterLink :to="'/me/pair/' + a.member.partner.id"
        ><PanelsTopLeft :size="17" />两人回看<ChevronRight :size="15"
      /></RouterLink>
      <button v-if="a.crossings.length" @click="emit('crossings')">
        <MapPin :size="16" />都来过 · {{ a.crossings.length }} 处<ChevronRight :size="15" />
      </button>
    </div>
    <div class="paper summary" v-if="first">
      <div class="between">
        <h3><CalendarHeart :size="17" /> 同行回顾</h3>
        <select v-model="year" aria-label="回顾年份">
          <option value="">全部年份</option>
          <option v-for="option in years" :key="option" :value="option">{{ option }} 年</option>
        </select>
      </div>
      <div class="row totals" aria-live="polite">
        <span
          ><MapPin /> <b>{{ places.length }}</b> 个地点</span
        >
        <span
          ><Heart /> <b>{{ entries.length }}</b> 次到访</span
        >
        <span
          ><ImageIcon /> <b>{{ photoCount }}</b> 张照片</span
        >
      </div>
      <button class="first" @click="a.go(first.t, true, first.s.id)">
        <span
          ><b>{{ year ? '当年第一站' : '第一站' }} · {{ a.spots[first.s.place_id].name }}</b>
          <small
            >{{ first.s.day
            }}<template v-if="cities.length">
              · {{ cities.length }} 座城市 · {{ cities.join('、') }}</template
            ></small
          > </span
        ><ChevronRight :size="16" />
      </button>
    </div>
    <div class="kept-moments" v-if="a.moments.length">
      <div class="between wrap">
        <h3><BookmarkCheck :size="17" /> 收录的瞬间 · {{ a.moments.length }}</h3>
        <Coincidences
          :moments="a.moments"
          :partner="a.member.partner"
          archive
          @jump="router.push(replay($event))"
        />
      </div>
      <div class="moments-grid">
        <RouterLink v-for="m in visible" :key="m.id" :to="replay(m)">
          <img v-if="m.media_id" :src="mediaUrl(m.media_id, true)" alt="" loading="lazy" />
          <span v-else class="no-photo"><Footprints :size="21" /></span>
          <b>{{ m.body || m.name || '查看足迹' }}</b>
          <small
            >{{ m.author_id === a.uid ? '我' : a.member.partner.display_name }} ·
            {{ m.occurred_at.slice(5, 10) }}</small
          >
        </RouterLink>
      </div>
      <button v-if="a.moments.length > 4" class="btn sm" @click="expanded = !expanded">
        <ChevronDown :size="16" />{{ expanded ? '收起' : '查看更多' }}
      </button>
    </div>
  </section>
</template>
<style scoped>
.highlights {
  display: grid;
  gap: 14px;
  grid-template-columns: minmax(0, 1fr);
}
.heading,
.heading a,
.heading button,
.first,
h3 {
  display: flex;
  align-items: center;
  gap: 6px;
}
.heading a,
.heading button {
  font-weight: 650;
  font-size: 14px;
  min-height: 44px;
  justify-content: center;
  flex: 1;
  color: var(--brand-strong);
  background: var(--soft);
  border-radius: 17px;
}
.heading button {
  color: #993856;
  background: #ffebf2;
}
.heading :is(a, button):hover,
.first:hover {
  text-decoration: underline;
}
.summary {
  padding: 8px 14px 10px;
}
.summary select {
  width: auto;
  min-height: 44px;
  border: none;
  font-size: 14px;
  color: var(--brand-strong);
  padding: 3px 6px;
  font-weight: 650;
}
h3 svg {
  color: var(--brand);
}
.totals {
  padding: 9px 0 13px;
}
.first {
  border-top: 1px dashed var(--line);
  text-align: left;
  width: 100%;
  justify-content: space-between;
  padding-top: 10px;
}
.first > span {
  min-width: 0;
  flex: 1;
}
.first b,
.first small,
.moments-grid b,
.moments-grid small {
  display: block;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 14px;
}
.first small,
.moments-grid small {
  color: var(--muted);
  font-size: 12px;
}
.first svg {
  color: var(--brand);
}
.moments-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 120px), 1fr));
  gap: 10px;
  margin: 8px 0;
}
.moments-grid a {
  min-width: 0;
  animation: moment-in 0.2s ease-out;
}
.moments-grid a:hover {
  color: var(--brand);
}
.moments-grid img,
.no-photo {
  width: 100%;
  height: 96px;
  object-fit: cover;
  border-radius: 16px;
  margin-bottom: 5px;
}
.no-photo {
  display: grid;
  place-items: center;
  background: var(--soft);
  color: var(--brand);
}
@keyframes moment-in {
  from {
    transform: translateY(4px);
    opacity: 0.4;
  }
}
@media (max-width: 379px) {
  .summary {
    padding-inline: 9px;
  }
  .heading a,
  .heading button {
    font-size: 13px;
    gap: 3px;
  }
  .totals span svg {
    display: none;
  }
}
</style>
