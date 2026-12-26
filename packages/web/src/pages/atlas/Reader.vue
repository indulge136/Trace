<script setup lang="ts">
import { computed } from 'vue'
import { Camera, MapPin, Bookmark, ArrowUpRight } from 'lucide-vue-next'
import { useAtlas, front, groupDays, photos, stamp, short, type Book, type Plan, type Stop } from './state'
import { mediaUrl } from '@/api/client'
const props = defineProps<{ trip: Book }>()
const a = useAtlas()
const days = computed(() => groupDays(props.trip.stops))
const missed = computed(() => props.trip.plans.filter((p) => p.status === 'missed'))
function origin(s: Stop) {
  const id = props.trip.plans.find((p) => p.id === s.plan_id)?.source_id
  return a.planList.find((x) => x.p.id === id)
}
function later(p: Plan) {
  return a.stopList.find((x) => x.s.id === p.later_stop_id)
}
function comparison(p: Plan) {
  return [p.alternative_id, p.later_stop_id].flatMap((id) => {
    const row = a.stopList.find((x) => x.s.id === id)
    return row && front(row.s) ? [{ ...row, photo: front(row.s)! }] : []
  })
}
</script>
<template>
  <div class="reader">
    <aside class="stack">
      <div class="hero">
        <img v-if="trip.cover" :src="mediaUrl(trip.cover, true)" alt="旅行封面" />
        <div>
          <small>{{ trip.finished ? '旅行纪念册' : '旅行预览' }}</small>
          <h2>{{ trip.title }}</h2>
          <p>{{ days.length }} 个记录日 · {{ trip.stops.length }} 站 · {{ photos(trip).length }} 张照片</p>
        </div>
      </div>
      <div class="paper summary stack">
        <p>
          计划 {{ trip.plans.length }} 站，按计划去过
          {{ trip.stops.filter((x) => x.plan_id).length }} 站，临时增加
          {{ trip.stops.filter((x) => !x.plan_id).length }} 站。{{ missed.length }} 站本次未去，{{
            trip.plans.filter((x) => x.status === 'pending').length
          }}
          站待确认。
        </p>
        <div v-for="g in days" :key="g.day" class="row wrap">
          <b>{{ short(g.day) }}</b>
          <button v-for="s in g.items" :key="s.id" class="chip" @click="a.showPage(s.id)">
            {{ a.spots[s.place_id].name }}
          </button>
        </div>
        <button v-if="trip.stops.length" class="btn primary" @click="a.open('finish', { trip })">
          {{ trip.finished ? '调整封面' : '整理成册' }}
        </button>
      </div>
    </aside>
    <div class="stack">
      <div v-if="!days.length" class="paper empty">
        还没有到访记录。<button class="btn" @click="a.open('visit', { trip })">补记一站</button>
      </div>
      <section v-for="g in days" :key="g.day" class="stack">
        <h3>{{ g.day }}</h3>
        <article
          v-for="s in g.items"
          :key="s.id"
          :id="'page-' + s.id"
          class="paper stack spread"
          :class="{ chosen: a.selected === s.id }"
        >
          <div class="between wrap">
            <h2>{{ a.spots[s.place_id].name }}</h2>
            <button
              v-if="a.spots[s.place_id].lat != null"
              class="chip"
              @click="a.focus(a.spots[s.place_id], s)"
            >
              <MapPin :size="14" />{{ stamp(s) }} · 地图定位
            </button>
            <small v-else>{{ stamp(s) }} · 未标位置</small>
          </div>
          <button
            v-if="origin(s)"
            class="keeps"
            @click="a.go(origin(s)!.t, true, origin(s)!.p.alternative_id || origin(s)!.p.id)"
          >
            上一次没去成 · {{ origin(s)!.t.title }} <ArrowUpRight :size="16" />
          </button>
          <div class="twins" v-if="s.entries.some((e) => e.photos.length || e.caption)">
            <div v-for="entry in s.entries.filter((e) => e.photos.length || e.caption)" :key="entry.id">
              <button
                v-if="entry.photos.length"
                class="feature-photo"
                @click="a.open('lightbox', { photo: entry.pick || entry.photos[0] })"
              >
                <img :src="mediaUrl(entry.pick || entry.photos[0], true)" alt="代表照片" loading="lazy" />
              </button>
              <small>{{ entry.author_id === a.uid ? '我' : a.member?.partner.display_name }}</small>
              <p>{{ entry.caption }}</p>
              <div class="row wrap extra-pics" v-if="entry.photos.length > 1">
                <button
                  v-for="pic in entry.photos.filter((x) => x !== (entry.pick || entry.photos[0]))"
                  :key="pic"
                  @click="a.open('lightbox', { photo: pic })"
                >
                  <img :src="mediaUrl(pic, true)" alt="查看照片" loading="lazy" />
                </button>
              </div>
            </div>
          </div>
          <button class="btn sm" @click="a.open('photos', { trip, stop: s })">
            <Camera :size="15" />我的照片与配文
          </button>
          <div v-for="p in missed.filter((x) => x.alternative_id === s.id)" :key="p.id" class="keeps">
            {{ p.reason || '那天我们改了计划' }}<br />
            <div v-if="comparison(p).length === 2" class="then-now">
              <button v-for="item in comparison(p)" :key="item.s.id" @click="a.go(item.t, true, item.s.id)">
                <img :src="mediaUrl(item.photo, true)" alt="" loading="lazy" />
                <small>{{ item.s.day }} · {{ a.spots[item.s.place_id].name }}</small>
              </button>
            </div>
            <button v-if="later(p)" @click="a.go(later(p)!.t, true, p.later_stop_id!)">
              后来，我们去了 · {{ a.spots[p.place_id].name }} <ArrowUpRight :size="17" />
            </button>
          </div>
        </article>
      </section>
      <div v-if="missed.length" class="paper spread stack">
        <h2><Bookmark :size="19" /> 那次没去的地方</h2>
        <div v-for="p in missed" :key="p.id" class="stack note" :id="'page-' + p.id">
          <b>{{ a.spots[p.place_id].name }}</b>
          <p>{{ p.reason }}</p>
          <button v-if="later(p)" class="keeps" @click="a.go(later(p)!.t, true, p.later_stop_id!)">
            后来，我们去了 · {{ later(p)!.t.title }} ↗
          </button>
          <button
            v-else-if="p.decision === 'keep' && !p.next_plan_id"
            class="chip"
            @click="a.open('plan', { place: a.spots[p.place_id], source: p })"
          >
            留给下次 · 安排
          </button>
          <button
            v-else-if="p.next_plan_id"
            class="chip"
            @click="a.go(a.planList.find((x) => x.p.id === p.next_plan_id)?.t)"
          >
            查看后续安排
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
