<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CalendarDays, ChevronRight } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { zoneLabel } from '@/time'
import { api } from '@/api/client'
import Modal from '@/components/Modal.vue'
import { localZone, mealTypes, weekNames, type Once, type MealType } from './mates'

type Week = components['schemas']['MealWeek']
type Day = Week['days'][number]
const props = defineProps<{
  filters: Partial<components['schemas']['MateSearch']>
  timezone: string
  selected?: string
  meal: MealType
}>()
const emit = defineEmits<{ pick: [meal: MealType, window?: Once] }>()
const open = ref(false)
const retry = ref(0)
const data = ref<Week>()
const error = ref('')
const columns = mealTypes.slice(1)
const rows = computed(() =>
  (data.value?.days ?? []).map((day, index) => {
    const label = ['今天', '明天'][index] || weekNames[(new Date(day.day + 'T00:00Z').getUTCDay() + 6) % 7]
    const date = day.day.slice(5).replace('-', '/')
    return { day, label, date, total: Object.values(day.counts || {}).reduce((n, m) => n + m, 0) }
  }),
)
const empty = computed(() => !rows.value.some((row) => row.total))
watch([open, retry], async ([show], _, cleanup) => {
  if (!show) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  data.value = undefined
  error.value = ''
  try {
    const result = await api<Week>('/mates/week', {
      method: 'POST',
      signal: controller.signal,
      body: JSON.stringify({ timezone: props.timezone, filters: props.filters }),
    })
    if (!controller.signal.aborted) data.value = result
  } catch (e) {
    if (!controller.signal.aborted) error.value = (e as Error).message
  }
})
function choose(day?: Day, meal: MealType = '不限餐次') {
  open.value = false
  emit(
    'pick',
    meal,
    day ? { kind: 'once', timezone: props.timezone, start_at: day.start_at, end_at: day.end_at } : undefined,
  )
}
</script>
<template>
  <button
    type="button"
    class="week-trigger"
    aria-haspopup="dialog"
    :class="{ used: selected }"
    @click="open = true"
  >
    <CalendarDays :size="16" />饭点表
  </button>
  <Modal v-model="open" title="七天饭点表">
    <p v-if="error" role="alert" class="error">
      {{ error }} <button class="btn sm" @click="retry++">重新加载</button>
    </p>
    <p v-else-if="!data" class="muted" role="status">正在查找可约时段…</p>
    <div v-else class="week-body">
      <p v-if="empty">按当前条件，未来七天还没有定好时间的饭约。</p>
      <p v-else>点数字看这一餐，点日期看当天全部饭约。</p>
      <small v-if="timezone !== localZone" class="muted">按{{ zoneLabel(timezone) }}显示</small>
      <table v-if="!empty" aria-label="未来七天可约的饭约数">
        <thead>
          <tr>
            <th scope="col">日期</th>
            <th v-for="type in columns" :key="type" scope="col">{{ type }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="({ day, label, date, total }, i) in rows" :key="day.day" :style="{ '--day-index': i }">
            <th scope="row">
              <button
                type="button"
                :disabled="!total"
                class="date"
                :aria-label="day.day + ' 全部 ' + total + ' 条饭约'"
                :aria-pressed="selected === day.day && meal === '不限餐次'"
                @click="choose(day, '不限餐次')"
              >
                <span
                  >{{ label }}<small>{{ date }}</small></span
                ><ChevronRight :size="13" />
              </button>
            </th>
            <td v-for="type in columns" :key="type">
              <button
                type="button"
                :aria-pressed="selected === day.day && meal === type"
                :disabled="!day.counts?.[type]"
                :aria-label="day.day + ' ' + type + ' ' + (day.counts?.[type] || 0) + ' 条饭约'"
                :class="{ busy: day.counts?.[type] === 2, popular: (day.counts?.[type] || 0) >= 3 }"
                @click="choose(day, type)"
              >
                {{ day.counts?.[type] || '–' }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
      <div class="summary">
        <small v-if="data.flexible_count">另有 {{ data.flexible_count }} 条时间可商量</small>
        <small v-else>按发布者选择的餐次统计</small>
        <button class="btn sm" @click="choose()">不限时间</button>
      </div>
    </div>
  </Modal>
</template>
<style scoped>
.week-trigger {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  white-space: nowrap;
  background: #fff9e9;
  color: #7d4b0c;
  min-height: 37px;
  font-size: 13px;
  font-weight: 650;
  padding: 3px 10px;
  border: 1px solid #f4e2b1;
  border-radius: 22px;
  transition:
    background 0.16s,
    transform 0.16s;
}
.week-trigger.used,
.week-trigger:hover {
  background: #ffe79c;
  border-color: #f1c143;
}
.week-trigger:active {
  transform: scale(0.96);
}
.week-body {
  display: grid;
  gap: 10px;
  font-size: 14px;
  line-height: 1.45;
}
table {
  table-layout: fixed;
  border-collapse: separate;
  border-spacing: 4px 5px;
  width: calc(100% + 8px);
  margin-inline: -4px;
  font-variant-numeric: tabular-nums;
}
th,
td {
  padding: 0;
}
thead th {
  color: var(--muted);
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  padding-bottom: 3px;
}
thead th:first-child {
  width: 62px;
}
tbody tr {
  animation: week-in 0.22s ease-out backwards;
  animation-delay: calc(var(--day-index) * 23ms);
}
tbody button {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 46px;
  line-height: 1.28;
  border-radius: 11px;
  font-size: 16px;
  font-weight: 750;
  background: #dcf4df;
  color: #106033;
  transition:
    transform 0.16s,
    background 0.16s;
}
tbody button.busy {
  background: #b8ecc4;
}
tbody button.popular {
  background: #98e1aa;
  color: #10482a;
}
tbody button:disabled {
  background: var(--bg);
  color: #87988b;
  opacity: 1;
  font-weight: 500;
  font-size: 13px;
}
tbody button.date {
  font-size: 13px;
  background: none;
  text-align: left;
  gap: 4px;
  color: var(--ink);
}
.date small {
  display: block;
  color: var(--muted);
  font-size: 11px;
  margin-top: 2px;
  font-weight: 600;
}
.date svg {
  color: var(--brand);
}
.date:disabled {
  color: var(--muted);
}
.date:disabled svg {
  visibility: hidden;
}
tbody button[aria-pressed='true'],
tbody button:enabled:hover {
  background: #ffe393;
  color: #653708;
}
tbody button:active:enabled {
  transform: scale(0.92);
}
.summary {
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
  color: var(--muted);
}
.summary small {
  font-size: 13px;
}
.summary .btn {
  color: var(--brand);
  flex: none;
}
@keyframes week-in {
  from {
    opacity: 0.2;
    transform: translateY(5px);
  }
}
@media (max-width: 370px) {
  .week-trigger {
    gap: 3px;
    padding-inline: 7px;
    font-size: 12px;
  }
  table {
    border-spacing: 3px 4px;
  }
  thead th {
    font-size: 12px;
  }
  thead th:first-child {
    width: 51px;
  }
  .date {
    gap: 1px;
  }
}
</style>
