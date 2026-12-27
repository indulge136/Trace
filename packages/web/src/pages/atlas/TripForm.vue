<script setup lang="ts">
import TimeZoneField from '@/components/TimeZoneField.vue'
import { ref, computed, watch } from 'vue'
import { useAtlas, stamp, type Book, type Stop } from './state'
import { instant, localInput } from '@/time'
const a = useAtlas()
const { trip, plan, place, source, visit: fromVisit } = a.target
const edit = a.dialog === 'edit',
  isTrip = edit || a.dialog === 'trip',
  visit = a.dialog === 'visit',
  revise = a.dialog === 'revise'
const zone = ref(a.app.me?.timezone || 'Asia/Shanghai')
const now = localInput(new Date(), zone.value)
const today = now.slice(0, 10)
const title = ref(edit ? trip!.title : ''),
  start = ref(edit ? trip!.start : today),
  end = ref(edit ? trip!.end : today)
watch(start, (x) => {
  if (end.value < x) end.value = x
})
const options = computed(() =>
  a.trips.filter((t) => !source || (t.end > source.day && !t.plans.some((p) => p.id === source.id))),
)
const tripId = ref(trip?.id || options.value.find((t) => !t.finished)?.id || options.value[0]?.id || '')
const current = computed(() => a.trips.find((t) => t.id === tripId.value))
const pid = ref(place?.id || plan?.place_id || '')
const day = ref(plan?.day || '')
const sourceId = ref(source?.id || '')
const kept = computed(() =>
  a.kept.filter((x) => x.p.place_id === pid.value && x.p.day < day.value && x.t.id !== tripId.value),
)
const time = ref(now.slice(11))
const selected = ref(plan?.status || 'pending'),
  reason = ref(plan?.reason || ''),
  choice = ref(plan?.status === 'missed' ? plan.decision : 'keep'),
  alt = ref(plan?.alternative_id || '')
const another = ref(false)
const matches = computed(
  () => current.value?.plans.filter((p) => p.status === 'pending' && p.place_id === pid.value) ?? [],
)
const linked = ref('')
watch(
  [pid, day, tripId],
  () => {
    linked.value = matches.value.find((p) => p.day === day.value)?.id || ''
  },
  { immediate: true },
)
const duplicates = computed(
  () => current.value?.stops.filter((s) => s.day === day.value && s.place_id === pid.value) || [],
)
watch([pid, day], () => {
  another.value = false
  if (!source && !kept.value.some((x) => x.p.id === sourceId.value)) sourceId.value = ''
})
watch(
  tripId,
  () => {
    if (plan) return
    const t = current.value
    if (t) day.value = t.start <= today && today <= t.end ? today : t.start
    if (source && day.value <= source.day && t) day.value = t.end
  },
  { immediate: true },
)
function addNewTrip() {
  a.open('trip', { place: place || a.spots[pid.value], source, visit })
}
function attach(s: Stop, t: Book) {
  a.open('photos', { trip: t, stop: s })
}
async function submit() {
  a.error = ''
  if (isTrip) {
    return a.send(
      edit ? '/atlas-trips/' + trip!.id : a.root + '/trips',
      { title: title.value, start: start.value, end: end.value },
      edit ? 'PATCH' : 'POST',
      edit ? trip!.version : undefined,
      (id) => {
        const t = a.trips.find((x) => x.id === id)
        if (t && !edit) {
          if (place) a.open(fromVisit ? 'visit' : 'plan', { place, source, trip: t })
          else a.go(t)
        }
      },
    )
  }
  if (revise)
    return a.send(
      '/atlas-plans/' + plan!.id,
      {
        status: selected.value,
        day: day.value,
        decision: choice.value,
        reason: reason.value,
        alternative_id: alt.value || null,
      },
      'PATCH',
      plan!.version,
    )
  const t = current.value
  if (!t) return
  const root = '/atlas-trips/' + t.id
  if (visit) {
    try {
      const at = instant(day.value + 'T' + time.value, zone.value)
      await a.send(
        root + '/stops',
        {
          place_id: pid.value,
          at,
          timezone: zone.value,
          plan_id: plan?.id || linked.value || undefined,
          another: another.value,
        },
        'POST',
        undefined,
        (id) => {
          const row = a.stopList.find((x) => x.s.id === id)
          if (row) attach(row.s, row.t)
        },
      )
    } catch (e) {
      a.error = (e as Error).message
    }
  } else {
    await a.send(
      root + '/plans',
      { place_id: pid.value, day: day.value, source_id: sourceId.value || undefined },
      'POST',
      undefined,
      () => a.go(t),
    )
  }
}
</script>
<template>
  <form @submit.prevent="submit" class="stack">
    <template v-if="isTrip">
      <label class="field"
        >旅行名称<input required v-model="title" placeholder="给这趟旅行取个名字" maxlength="80"
      /></label>
      <label class="field">开始日期<input required type="date" v-model="start" /></label>
      <label class="field">结束日期<input required type="date" :min="start" v-model="end" /></label>
    </template>
    <template v-else>
      <div class="between wrap" v-if="!plan">
        <b>选择旅行</b><button class="chip" type="button" @click="addNewTrip">新建旅行</button>
      </div>
      <select v-if="!plan" v-model="tripId" aria-label="选择旅行" required>
        <option value="">请先创建合适的行程</option>
        <option v-for="t in options" :key="t.id" :value="t.id">{{ t.title }} · {{ t.start }}</option>
      </select>
      <template v-if="current">
        <label v-if="!plan && !place" class="field"
          >选择地点<select v-model="pid" required>
            <option value="">请选择地点</option>
            <option v-for="p in a.state.places" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select></label
        >
        <b v-else>{{ a.spots[pid]?.name }}</b>
        <button
          v-if="!plan && !place"
          type="button"
          class="chip"
          @click="a.open('place', { trip: current, visit })"
        >
          添加新地点
        </button>
        <label class="field"
          >{{ visit ? '到访日期' : '计划日期'
          }}<input required type="date" :min="current.start" :max="current.end" v-model="day"
        /></label>
        <template v-if="visit">
          <label class="field" v-if="!plan && matches.length"
            >关联计划
            <select v-model="linked">
              <option value="">临时加站</option>
              <option v-for="p in matches" :key="p.id" :value="p.id">
                {{ p.day }} · {{ a.spots[p.place_id].name }}
              </option>
            </select>
          </label>
          <label class="field">到访时间<input required type="time" v-model="time" /></label>
          <TimeZoneField v-model="zone" label="所在地时区" />
          <div v-if="duplicates.length" class="stack keeps">
            当天已记录过这个地点
            <button type="button" class="btn" v-for="s in duplicates" :key="s.id" @click="attach(s, current)">
              补到已有一站 · {{ stamp(s) }}
            </button>
            <label class="row"><input type="checkbox" v-model="another" />这是另一次到访</label>
          </div>
          <small>保存后可以补充照片，也可以稍后再传。</small>
        </template>
        <template v-else-if="revise">
          <div class="row wrap">
            <button
              v-for="opt in [
                ['pending', '待确认 / 改期'],
                ['missed', '这次没去'],
                ['removed', '移出安排'],
              ]"
              :key="opt[0]"
              type="button"
              class="chip"
              :class="{ active: selected === opt[0] }"
              @click="selected = opt[0]"
            >
              {{ opt[1] }}
            </button>
          </div>
          <template v-if="selected === 'missed'">
            <input v-model="reason" maxlength="240" placeholder="没去成的原因（可选）" />
            <select v-model="alt" aria-label="改去了哪里">
              <option value="">关联实际去的一站（可选）</option>
              <option v-for="s in current.stops" :value="s.id" :key="s.id">
                {{ a.spots[s.place_id].name }} · {{ s.day }} {{ stamp(s) }}
              </option>
            </select>
            <select v-model="choice" aria-label="书签选择">
              <option value="keep">留给下次</option>
              <option value="later">稍后决定</option>
              <option value="drop">先放下</option>
            </select></template
          >
        </template>
        <template v-else-if="source"
          ><div class="keeps">接续上一次的书签 · {{ source.day }} {{ source.reason }}</div></template
        >
        <label v-else-if="kept.length"
          >上次留给我们的书签<select v-model="sourceId">
            <option value="">不关联旧计划</option>
            <option v-for="{ p, t } in kept" :value="p.id" :key="p.id">{{ t.title }} · {{ p.day }}</option>
          </select></label
        >
      </template></template
    >
    <button
      class="btn primary"
      :disabled="a.busy || (!isTrip && !current) || (visit && !!duplicates.length && !another)"
    >
      {{ isTrip ? (edit ? '保存旅行' : '创建旅行') : visit ? '确认到访' : revise ? '保存调整' : '加入行程' }}
    </button>
  </form>
</template>
