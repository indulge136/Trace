<script setup lang="ts">
import { computed, ref, onBeforeUnmount, onMounted } from 'vue'
import { ChevronDown, SlidersHorizontal, LockKeyhole } from 'lucide-vue-next'
import { quickSlots, quickTiming, zoneNames, type Timing } from './timing'
import VisitSchedule from './VisitSchedule.vue'

const timing = defineModel<Timing>({ required: true })
const now = ref(new Date())
const zoneChoice = ref(Object.hasOwn(zoneNames, timing.value.zone) ? timing.value.zone : 'other')
const advanced = ref(!!timing.value.planned || timing.value.zone !== 'Asia/Shanghai')
const slots = computed(() => {
  try {
    return quickSlots(timing.value.zone, now.value)
  } catch {
    return []
  }
})
let clock = 0
onMounted(() => {
  clock = window.setInterval(() => {
    now.value = new Date()
  }, 30000)
})
onBeforeUnmount(() => clearInterval(clock))

function preset(start = '', minutes = timing.value.minutes) {
  now.value = new Date()
  timing.value = { ...timing.value, ...quickTiming(timing.value.zone, minutes, start) }
}
function changeZone() {
  if (zoneChoice.value !== 'other') timing.value.zone = zoneChoice.value
  if (!slots.value.length || timing.value.mode === 'custom') return
  const time = timing.value.start.slice(11)
  const slot = slots.value.find((s) => s.start.endsWith(time))
  preset(timing.value.mode === 'slot' ? slot?.start : '')
}
</script>

<template>
  <section class="card stack timing">
    <div class="between">
      <h3>什么时候去看？</h3>
      <button
        type="button"
        class="v-link"
        :aria-pressed="timing.mode === 'custom'"
        @click="timing.mode = 'custom'"
      >
        <SlidersHorizontal :size="14" />自定义时段
      </button>
    </div>
    <template v-if="slots.length">
      <div class="time-options" role="group" aria-label="观察开始时间">
        <button type="button" :aria-pressed="timing.mode === 'now'" @click="preset()">现在</button>
        <button
          type="button"
          v-for="slot in slots"
          :key="slot.start"
          :aria-pressed="timing.mode === 'slot' && timing.start === slot.start"
          @click="preset(slot.start)"
        >
          {{ slot.label }}
        </button>
      </div>
      <div v-if="timing.mode !== 'custom'" class="time-options" role="group" aria-label="观察时长">
        <button
          type="button"
          v-for="length in [30, 60, 90, 120]"
          :key="length"
          :aria-pressed="timing.minutes === length"
          @click="preset(timing.mode === 'now' ? '' : timing.start, length)"
        >
          {{ length }} 分钟
        </button>
      </div>
      <div v-else class="v-grid custom-time">
        <label>观察开始<input v-model="timing.start" type="datetime-local" required /></label>
        <label>观察结束<input v-model="timing.end" type="datetime-local" required /></label>
        <label>最迟提交报告<input v-model="timing.due" type="datetime-local" required /></label>
        <p class="muted small">按目的地时间填写。观察 30 分钟至 4 小时，另留 15–60 分钟整理报告。</p>
      </div>
      <div aria-live="polite">
        <VisitSchedule :start="timing.start" :end="timing.end" :due="timing.due" :zone="timing.zone" />
      </div>
      <p class="muted small">观察结束前 15 分钟停止接单。</p>
    </template>
    <p v-else class="v-warn" role="alert">请填写有效的时区名称，例如 Asia/Shanghai</p>
    <button type="button" class="between time-more" :aria-expanded="advanced" @click="advanced = !advanced">
      <span>目的地时区与计划到访</span><ChevronDown :size="16" />
    </button>
    <div v-if="advanced || !slots.length" class="v-grid">
      <label
        >目的地时区
        <select v-model="zoneChoice" @change="changeZone">
          <option v-for="(name, key) in zoneNames" :value="key" :key="key">{{ name }}</option>
          <option value="other">其他时区</option>
        </select>
      </label>
      <label v-if="zoneChoice === 'other'"
        >时区名称
        <input v-model.trim="timing.zone" placeholder="例如 Asia/Dubai" required @change="changeZone" />
      </label>
      <label
        ><span><LockKeyhole :size="13" /> 计划到访 · 仅自己可见</span>
        <input v-model="timing.planned" type="datetime-local" />
      </label>
    </div>
  </section>
</template>

<style scoped>
.timing {
  gap: 9px;
}
.time-options {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 6px;
}
.time-options button {
  height: 38px;
  font-size: 13px;
  border: 1px solid var(--line);
  border-radius: 12px;
  transition:
    background-color 0.16s,
    color 0.16s,
    border-color 0.16s;
}
.time-options [aria-pressed='true'] {
  font-weight: 700;
  color: var(--brand-strong);
  background: var(--soft);
  border-color: var(--leaf);
}
.time-more {
  font-size: 13px;
  color: var(--muted);
  padding: 10px 0 2px;
  border-top: 1px solid var(--line);
}
.time-more svg {
  transition: transform 0.18s;
}
.time-more[aria-expanded='true'] svg {
  transform: rotate(180deg);
}
.custom-time {
  align-items: end;
}
@media (max-width: 365px) {
  .time-options {
    gap: 4px;
  }
  .time-options button,
  .v-link {
    font-size: 12px;
  }
}
</style>
