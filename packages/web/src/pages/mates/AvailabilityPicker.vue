<script setup lang="ts">
import { computed, ref } from 'vue'
import { CalendarClock, Check, Plus, X } from 'lucide-vue-next'
import type { Availability, MealType } from './mates'
import { instant, localInput, localZone, weekNames, windowLabel } from './mates'

const props = defineProps<{ search?: boolean; timezone?: string; meal?: MealType }>()
const windows = defineModel<Availability[]>({ required: true })
const expanded = ref(false)
const kind = ref<'weekly' | 'once'>(props.meal ? 'once' : 'weekly')
const weekdays = ref<number[]>([])
const from = ref('19:00')
const to = ref('21:00')
const validFrom = ref('')
const validUntil = ref('')
const zone = ref(props.timezone || localZone)
const zones = Intl.supportedValuesOf('timeZone')
const fold = ref<'auto' | '0' | '1'>('auto')
const start = ref('')
const end = ref('')
const issue = ref('')
const minutes = (v: string) => Number(v.slice(0, 2)) * 60 + Number(v.slice(3))
const hints = computed(() => props.search && windows.value.some((window) => window.kind === 'weekly'))

const hours = {
  早餐: ['08:00', '09:00'],
  午餐: ['12:00', '13:00'],
  下午茶: ['15:00', '16:30'],
  晚餐: ['18:00', '19:30'],
  夜宵: ['21:00', '22:30'],
}
function setDay(offset: number) {
  try {
    const today = localInput(new Date(), zone.value).slice(0, 10)
    const date = new Date(Date.parse(today + 'T00:00Z') + offset * 86400000).toISOString().slice(0, 10)
    start.value = date + 'T' + (start.value.slice(11) || from.value)
    const overnight = end.value && end.value.slice(11) < start.value.slice(11)
    const until = overnight
      ? new Date(Date.parse(date + 'T00:00Z') + 86400000).toISOString().slice(0, 10)
      : date
    end.value = until + 'T' + (end.value.slice(11) || to.value)
    issue.value = ''
  } catch {
    issue.value = '请输入有效时区'
  }
}
function begin() {
  issue.value = ''
  if (props.meal && props.meal !== '不限餐次') {
    const [a, b] = hours[props.meal]
    from.value = a
    to.value = b
    start.value = ''
    end.value = ''
    setDay(0)
    if (!issue.value && start.value <= localInput(new Date(), zone.value)) setDay(1)
  } else if (!start.value) {
    const first = new Date(Date.now() + 3600000)
    first.setMinutes(0, 0, 0)
    start.value = localInput(first, zone.value)
    end.value = localInput(new Date(first.getTime() + 7200000), zone.value)
  }
  expanded.value = true
}

function toggle(day: number) {
  weekdays.value = weekdays.value.includes(day)
    ? weekdays.value.filter((x) => x !== day)
    : [...weekdays.value, day]
}

function commit(): boolean {
  if (!expanded.value) return true
  try {
    new Intl.DateTimeFormat('zh-CN', { timeZone: zone.value })
    const occurrence = fold.value === 'auto' ? undefined : fold.value === '0' ? 0 : 1
    if (kind.value === 'once') {
      const a = instant(start.value, zone.value, occurrence)
      const b = instant(end.value, zone.value, occurrence)
      if (b <= a) throw new Error('结束时间要晚于开始时间')
      windows.value = [...windows.value, { kind: 'once', timezone: zone.value, start_at: a, end_at: b }]
    } else {
      if (!weekdays.value.length) throw new Error('请选择星期')
      if (!from.value || !to.value) throw new Error('请选择起止时间')
      if (validFrom.value && validUntil.value && validUntil.value < validFrom.value)
        throw new Error('截止日期要晚于或等于起始日期')
      const duration = (minutes(to.value) - minutes(from.value) + 1440) % 1440 || 1440
      const periods = weekdays.value
        .sort((a, b) => a - b)
        .map(
          (day): Availability => ({
            kind: 'weekly',
            timezone: zone.value,
            iso_weekday: day,
            start_minute: minutes(from.value),
            duration_min: duration,
            valid_from: validFrom.value || undefined,
            valid_until: validUntil.value || undefined,
            fold: occurrence,
          }),
        )
      windows.value = [
        ...windows.value,
        ...periods.filter((p) => !windows.value.some((v) => JSON.stringify(v) === JSON.stringify(p))),
      ]
      weekdays.value = []
    }
    expanded.value = false
    issue.value = ''
    return true
  } catch (error) {
    issue.value = error instanceof RangeError ? '请输入有效时区' : (error as Error).message
    return false
  }
}

defineExpose({ commit })
</script>

<template>
  <div class="availability stack">
    <div class="between wrap">
      <strong>{{ search ? '我有空的时段' : '可约时间' }}</strong>
      <button v-if="!expanded" type="button" class="btn sm" @click="begin">
        <Plus :size="16" />添加时段
      </button>
    </div>
    <p v-if="meal && !windows.length && !expanded && !search" class="muted small">时间可以商量</p>
    <div v-if="windows.length">
      <div v-for="(item, index) in windows" :key="index" class="selected row">
        <CalendarClock :size="17" />
        <span class="grow">{{ windowLabel(item) }}</span>
        <button
          type="button"
          class="icon-btn"
          aria-label="删除时段"
          @click="windows = windows.filter((_, i) => i !== index)"
        >
          <X :size="17" />
        </button>
      </div>
    </div>
    <p v-if="hints" class="small muted">每周时段将在未来 28 天内查找。</p>
    <div v-if="expanded" class="period stack">
      <div class="row wrap">
        <button type="button" class="chip" :class="{ active: kind === 'weekly' }" @click="kind = 'weekly'">
          每周重复
        </button>
        <button type="button" class="chip" :class="{ active: kind === 'once' }" @click="kind = 'once'">
          指定日期
        </button>
      </div>
      <template v-if="kind === 'weekly'">
        <div class="days">
          <button
            v-for="(label, i) in weekNames"
            :key="label"
            type="button"
            class="chip"
            :aria-pressed="weekdays.includes(i + 1)"
            :class="{ active: weekdays.includes(i + 1) }"
            @click="toggle(i + 1)"
          >
            {{ label }}
          </button>
        </div>
        <div class="row wrap presets">
          <button type="button" @click="weekdays = [1, 2, 3, 4, 5]">工作日</button>
          <button type="button" @click="weekdays = [6, 7]">周末</button>
          <button type="button" @click="weekdays = [1, 2, 3, 4, 5, 6, 7]">每天</button>
          <button
            type="button"
            @click="
              () => {
                from = '12:00'
                to = '13:00'
              }
            "
          >
            午间
          </button>
          <button
            type="button"
            @click="
              () => {
                from = '19:00'
                to = '21:00'
              }
            "
          >
            晚上
          </button>
        </div>
        <div class="pair">
          <label class="field">开始<input v-model="from" type="time" /></label>
          <label class="field"
            >{{ to <= from ? '次日结束' : '结束' }}<input v-model="to" type="time"
          /></label>
        </div>
        <div v-if="!search" class="pair">
          <label class="field">生效日（选填）<input v-model="validFrom" type="date" /></label>
          <label class="field"
            >最后一天（选填）<input v-model="validUntil" :min="validFrom" type="date"
          /></label>
        </div>
        <p v-else class="muted small">按所选时区查找未来 28 天的相同时段。</p>
      </template>
      <template v-else>
        <div v-if="meal" class="row presets">
          <button type="button" @click="setDay(0)">今天</button
          ><button type="button" @click="setDay(1)">明天</button
          ><button type="button" @click="setDay(2)">后天</button>
        </div>
        <label class="field">开始时间<input v-model="start" type="datetime-local" /></label>
        <label class="field">结束时间<input v-model="end" type="datetime-local" /></label>
      </template>
      <details>
        <summary>时区 · {{ zone }}</summary>
        <label class="field">当地时区<input v-model.trim="zone" list="mate-timezones" /></label>
        <datalist id="mate-timezones"><option v-for="tz in zones" :key="tz" :value="tz" /></datalist>
        <label class="field"
          >夏令时结束时的重复时刻
          <select v-model="fold">
            <option value="auto">跳过未指定的重复时刻</option>
            <option value="0">第一次</option>
            <option value="1">第二次</option>
          </select>
        </label>
      </details>
      <p v-if="issue" class="error" role="alert">{{ issue }}</p>
      <div class="row actions">
        <button type="button" class="btn sm" @click="expanded = false">取消</button>
        <button type="button" class="btn primary sm" @click="commit"><Check :size="16" />确定时段</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.availability {
  gap: 10px;
  min-width: 0;
}
.period {
  padding: 15px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--bg);
  font-size: 14px;
}
.selected {
  font-size: 14px;
  color: var(--brand);
  background: var(--soft);
  padding-left: 12px;
  border-radius: 12px;
}
.selected + .selected {
  margin-top: 6px;
}
.selected svg {
  flex-shrink: 0;
}
.days,
.pair {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 5px;
}
.days .chip {
  padding: 8px 0;
  min-height: 40px;
  border-radius: 12px;
  justify-content: center;
  font-size: 13px;
}
.days .chip.active {
  background: var(--brand);
  color: white;
}
.pair {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.pair label,
.period input,
.period select {
  min-width: 0;
  width: 100%;
}
.presets button {
  cursor: pointer;
  min-height: 36px;
  padding: 3px 4px;
  background: transparent;
  border: none;
  color: var(--brand);
  font-size: 13px;
}
.presets {
  gap: 4px 8px;
}
.actions {
  justify-content: flex-end;
}
summary {
  cursor: pointer;
  color: var(--muted);
}
details label {
  margin-top: 8px;
}
@media (max-width: 480px) {
  .period {
    padding: 11px;
  }
  .days {
    gap: 3px;
  }
  .days .chip {
    font-size: 12px;
  }
  .pair input {
    font-size: 13px;
    padding-inline: 5px;
  }
}
</style>
