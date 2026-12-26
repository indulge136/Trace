<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, CheckCheck, ChevronRight, LockKeyhole, MapPin, Merge, Trash2 } from 'lucide-vue-next'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { useApp } from '@/store'
import { requestKey } from '@/api/client'
import { localInput } from '@/time'
import type { FeedRecord, Place } from '@/types'
import PlacePicker from '@/components/PlacePicker.vue'
import { clock, dateLabel, distance, savePrivate, useCapture, type Stop } from './capture'

const app = useApp()
const capture = useCapture()
const selected = ref<string[]>([])
const editing = ref('')
const saved = ref<FeedRecord[]>([])
const busy = ref(false)
const error = ref('')
const chosen = computed(() => capture.stops.filter((s) => selected.value.includes(s.id)))
const allSelected = computed(() => chosen.value.length === capture.stops.length)
const allowLeaving = () => !busy.value
onBeforeRouteLeave(allowLeaving)
onBeforeRouteUpdate(allowLeaving)
function update(stop: Stop, change: Partial<Stop>) {
  capture.replaceStops([stop.id], { ...stop, ...change })
}
function setPlace(stop: Stop, place: Place | null) {
  update(stop, { place })
}
async function discard(ids: string[]) {
  if (!(await app.confirm('从本机删除选中的 ' + ids.length + ' 处候选点？'))) return
  capture.replaceStops(ids)
  selected.value = selected.value.filter((id) => !ids.includes(id))
}
async function merge() {
  error.value = ''
  const group = [...chosen.value].reverse()
  const first = group[0]
  if (!first) return
  const day = (s: Stop) => localInput(new Date(s.time), s.zone).slice(0, 10)
  if (
    group.some(
      (s) =>
        day(s) !== day(first) ||
        (distance(first, s) > 150 && (!first.place || s.place?.id !== first.place.id)),
    )
  ) {
    error.value = '可合并同一天、相距 150 米以内或选用了同一地点的停留。'
    return
  }
  if (!(await app.confirm('合并这些停留？保留最早的地点，合计实际停留时间。'))) return
  const ids = group.map((s) => s.id)
  const merged = {
    ...first,
    id: requestKey(),
    last: Math.max(...group.map((s) => s.last)),
    minutes: group.reduce((n, s) => n + s.minutes, 0),
    body: group
      .map((s) => s.body.trim())
      .filter(Boolean)
      .join('\n'),
  }
  if (merged.body.length > 3000 || merged.minutes > Math.floor((merged.last - first.time) / 60000)) {
    error.value = '停留时间重叠或文字超长，请分别保留。'
    return
  }
  capture.replaceStops(ids, merged)
  selected.value = []
  editing.value = merged.id
}
async function save(group: Stop[]) {
  if (busy.value) return
  const owner = capture.owner
  busy.value = true
  error.value = ''
  try {
    for (const stop of group) {
      if (!owner || app.me?.id !== owner) return
      const name = stop.place?.name || stop.name.trim()
      if (!name) {
        editing.value = stop.id
        throw new Error('请填写私人地点名称或选择已有地点。')
      }
      const item = await savePrivate(
        {
          name,
          location_id: stop.place?.id,
          lat: stop.lat,
          lon: stop.lon,
          body: stop.body,
          arrived_at: new Date(stop.time).toISOString(),
          departed_at: new Date(stop.last).toISOString(),
          duration_minutes: stop.minutes,
          timezone: stop.zone,
        },
        stop.id,
      )
      if (app.me?.id !== owner) return
      saved.value.unshift(item)
      capture.replaceStops([stop.id])
      selected.value = selected.value.filter((id) => id !== stop.id)
    }
    app.toast('已保存为私密足迹')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <header v-if="capture.stops.length" class="between">
    <h3>待整理 · {{ capture.stops.length }} 处</h3>
    <button
      v-if="capture.stops.length > 1"
      class="btn"
      :disabled="busy"
      @click="selected = allSelected ? [] : capture.stops.map((s) => s.id)"
    >
      <CheckCheck :size="16" />{{ allSelected ? '取消全选' : '全选' }}
    </button>
  </header>
  <div v-if="chosen.length" class="row wrap batch">
    <button class="btn primary" :disabled="busy" @click="save(chosen)">
      <LockKeyhole :size="16" />保留 {{ chosen.length }} 处
    </button>
    <button class="btn" v-if="chosen.length > 1" :disabled="busy" @click="merge">
      <Merge :size="16" />合并
    </button>
    <button class="btn danger" :disabled="busy" @click="discard([...selected])">
      <Trash2 :size="16" />删除
    </button>
  </div>
  <p v-if="error" role="alert" class="error">{{ error }}</p>
  <article
    v-for="stop in capture.stops"
    :key="stop.id"
    class="card stack stop"
    :class="{ chosen: selected.includes(stop.id) }"
  >
    <label class="row title">
      <MapPin :size="19" />
      <div class="grow">
        <h3>{{ stop.place?.name || stop.name }}</h3>
        <small class="muted"
          >{{ dateLabel(stop.time) }} {{ clock(stop.time) }}–{{ clock(stop.last) }} ·
          {{ stop.minutes }} 分钟</small
        >
      </div>
      <input
        v-if="capture.stops.length > 1"
        type="checkbox"
        v-model="selected"
        :value="stop.id"
        :disabled="busy"
      />
    </label>
    <template v-if="editing === stop.id">
      <small class="muted">纬度 {{ stop.lat.toFixed(5) }}　经度 {{ stop.lon.toFixed(5) }}</small>
      <PlacePicker
        :model-value="stop.place"
        @update:model-value="setPlace(stop, $event)"
        placeholder="选择已有地点（选填）"
      />
      <label v-if="!stop.place" class="field"
        >私人地点名称<input
          :value="stop.name"
          @input="update(stop, { name: ($event.target as HTMLInputElement).value })"
          :disabled="busy"
          maxlength="100"
      /></label>
      <textarea
        :value="stop.body"
        @input="update(stop, { body: ($event.target as HTMLTextAreaElement).value })"
        :disabled="busy"
        maxlength="3000"
        aria-label="停留感想"
        placeholder="写点什么，留空则记录停留时长"
      />
    </template>
    <div class="row wrap">
      <button class="btn primary" :disabled="busy" @click="save([stop])">仅自己保留</button>
      <button class="btn" :disabled="busy" @click="editing = editing === stop.id ? '' : stop.id">
        {{ editing === stop.id ? '收起' : '编辑' }}
      </button>
      <button class="btn" :disabled="busy" @click="discard([stop.id])">忽略</button>
    </div>
  </article>
  <RouterLink v-for="item in saved" :key="item.id" class="row card kept" :to="'/records/' + item.id"
    ><Check :size="18" /><strong class="grow">{{ item.place?.name }} · 已保留</strong
    ><ChevronRight :size="17"
  /></RouterLink>
</template>
<style scoped>
.stop {
  gap: 12px;
  animation: enter 0.22s ease-out;
}
.stop.chosen {
  border-color: var(--leaf);
}
.title {
  min-height: 44px;
  cursor: pointer;
}
.title svg,
.kept {
  color: var(--brand);
}
.kept {
  padding: 14px 16px;
}
.batch {
  gap: 6px;
}
.batch button,
.stop button {
  padding-inline: 12px;
}
@keyframes enter {
  from {
    opacity: 0.3;
    transform: translateY(7px);
  }
}
</style>
