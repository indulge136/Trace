<script setup lang="ts">
import { ref, computed } from 'vue'
import { Plus, GripVertical, ArrowUp, ArrowDown, BookOpen, MapPin, Camera, PencilLine } from 'lucide-vue-next'
import { useAtlas, groupDays, front, stamp, photos, type Book, type Plan, type Stop } from './state'
import { mediaUrl } from '@/api/client'
const props = defineProps<{ trip: Book }>()
const a = useAtlas()
const drag = ref('')
const pending = computed(() => props.trip.plans.filter((p) => p.status === 'pending'))
const visited = (p: Plan) => props.trip.stops.find((s) => s.plan_id === p.id)
function sort(items: Plan[], index: number, to: number) {
  if (index < 0 || to < 0 || to >= items.length || index === to) return
  const updated = [...items]
  updated.splice(to, 0, ...updated.splice(index, 1))
  a.send(
    '/atlas-trips/' + props.trip.id + '/order',
    { day: items[0].day, ids: updated.map((x) => x.id), versions: updated.map((x) => x.version) },
    'PUT',
  )
}
async function undo(s: Stop) {
  if (await a.app.confirm('撤销本站到访并移除本站的个人投稿？关联计划将恢复待确认。'))
    a.send('/atlas-stops/' + s.id, undefined, 'DELETE', s.version)
}
</script>
<template>
  <div class="between wrap editor-bar">
    <span class="muted small"
      >{{ trip.plans.length }} 项计划 · {{ trip.stops.length }} 次到访 ·
      {{ photos(trip).length }} 张照片</span
    >
    <button class="chip" @click="a.open('edit', { trip })"><PencilLine :size="14" />编辑旅行</button>
  </div>
  <div class="row wrap">
    <button class="btn primary" @click="a.open('plan', { trip })"><Plus :size="16" />安排地点</button>
    <button class="btn" @click="a.open('visit', { trip })"><Camera :size="16" />临时加一站</button>
  </div>
  <div v-if="a.kept.some((x) => x.t.id !== trip.id && x.p.day < trip.end)" class="keeps stack">
    <h3>上次留给我们的地方</h3>
    <button
      v-for="{ p, t } in a.kept.filter((x) => x.t.id !== trip.id && x.p.day < trip.end)"
      :key="p.id"
      class="between"
      @click="a.open('plan', { trip, place: a.spots[p.place_id], source: p })"
    >
      <span
        >{{ a.spots[p.place_id].name }}<small>{{ t.title }} · {{ p.reason }}</small></span
      ><Plus :size="17" />
    </button>
  </div>
  <div class="atlas-layout editor-days">
    <section class="stack">
      <h2>
        每日计划 <small class="muted">{{ pending.length }} 站待确认</small>
      </h2>
      <p class="muted" v-if="!trip.plans.length">先安排想去的地方，或直接补记去过的一站。</p>
      <div class="paper" v-for="g in groupDays(trip.plans)" :key="g.day">
        <h3 class="day-heading">{{ g.day }}</h3>
        <div
          v-for="(p, i) in g.items"
          :key="p.id"
          :id="'page-' + p.id"
          class="plan-row"
          :class="{ chosen: a.selected === p.id }"
          draggable="true"
          @dragstart="drag = p.id"
          @dragover.prevent
          @drop.prevent="
            sort(
              g.items,
              g.items.findIndex((x) => x.id === drag),
              i,
            )
          "
          @dragend="drag = ''"
        >
          <div class="row">
            <GripVertical v-if="g.items.length > 1" :size="15" class="muted" />
            <button class="grow" @click="a.focus(a.spots[p.place_id], p)">
              <MapPin :size="16" /> <b>{{ a.spots[p.place_id].name }}</b>
            </button>
            <span class="pill">{{
              p.status === 'visited'
                ? '已到访'
                : p.status === 'pending'
                  ? '待确认'
                  : p.later_stop_id
                    ? '后来去了'
                    : p.decision === 'keep'
                      ? '留给下次'
                      : '本次未去'
            }}</span>
            <template v-if="g.items.length > 1"
              ><button aria-label="上移" :disabled="!i" @click="sort(g.items, i, i - 1)">
                <ArrowUp :size="16" />
              </button>
              <button aria-label="下移" :disabled="i === g.items.length - 1" @click="sort(g.items, i, i + 1)">
                <ArrowDown :size="16" /></button
            ></template>
          </div>
          <p v-if="p.reason" class="muted small">{{ p.reason }}</p>
          <div class="row wrap">
            <button
              v-if="p.status === 'pending'"
              class="chip active"
              @click="a.open('visit', { trip, plan: p, place: a.spots[p.place_id] })"
            >
              我们去过了
            </button>
            <button v-if="p.status !== 'visited'" class="chip" @click="a.open('revise', { trip, plan: p })">
              {{ p.status === 'pending' ? '改期 / 这次没去' : '调整计划' }}
            </button>
            <button v-else class="chip" @click="a.open('photos', { trip, stop: visited(p) })">补照片</button>
            <button
              v-if="p.source_id || p.next_plan_id"
              class="chip"
              @click="a.open('placeInfo', { place: a.spots[p.place_id] })"
            >
              查看书签
            </button>
          </div>
        </div>
      </div>
    </section>
    <section class="stack">
      <div class="between">
        <h2>实际到访</h2>
        <button v-if="trip.stops.length" class="btn sm primary" @click="a.open('finish', { trip })">
          <BookOpen :size="15" />{{ trip.finished ? '调整封面' : '整理成册' }}
        </button>
      </div>
      <div v-if="!trip.stops.length" class="paper empty">到访后，可以一起上传照片。</div>
      <div class="paper" v-for="g in groupDays(trip.stops)" :key="g.day">
        <h3 class="day-heading">{{ g.day }}</h3>
        <div
          v-for="s in g.items"
          :key="s.id"
          :id="'page-' + s.id"
          class="plan-row"
          :class="{ chosen: a.selected === s.id }"
        >
          <button class="row" @click="a.focus(a.spots[s.place_id], s)">
            <img v-if="front(s)" :src="mediaUrl(front(s)!, true)" alt="" loading="lazy" />
            <span
              ><b>{{ a.spots[s.place_id].name }}</b
              ><small
                >{{ stamp(s) }} · {{ s.plan_id ? '计划内' : '临时加站' }} ·
                {{ s.entries.flatMap((e) => e.photos).length }} 张照片</small
              ></span
            >
          </button>
          <div class="row wrap">
            <button class="chip active" @click="a.open('photos', { trip, stop: s })">我的照片与配文</button>
            <button class="chip" @click="a.go(trip, true, s.id)">翻到这页</button>
            <button class="chip" @click="undo(s)">撤销到访</button>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
