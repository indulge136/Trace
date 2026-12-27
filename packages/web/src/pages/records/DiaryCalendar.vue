<script setup lang="ts">
import { computed, ref } from 'vue'
import { CalendarDays, ChevronDown, ChevronLeft, ChevronRight, CalendarCheck } from 'lucide-vue-next'
import { isDay } from '@/time'
import Modal from '@/components/Modal.vue'
import DiaryDays from './DiaryDays.vue'

const props = defineProps<{ day: string; today: string; partner?: { id: string; display_name: string } }>()
const label = computed(() => (props.partner ? '双人日历' : '足迹日历'))
const emit = defineEmits<{ choose: [day: string]; show: []; latest: [] }>()
const open = ref(false)
const month = ref('')
const currentMonth = computed(() => props.today.slice(0, 7))
const title = computed(() => {
  const [year, m, d] = props.day.split('-')
  const yearLabel = year === props.today.slice(0, 4) ? '' : year + '年'
  return yearLabel + Number(m) + '月' + Number(d) + '日'
})
const size = computed(() => {
  const end = new Date(month.value + '-01T00:00:00Z')
  end.setUTCMonth(end.getUTCMonth() + 1, 0)
  return end.getUTCDate()
})
function show() {
  emit('show')
  month.value = props.day.slice(0, 7)
  open.value = true
}
function step(by: number) {
  const date = new Date(month.value + '-01T00:00:00Z')
  date.setUTCMonth(date.getUTCMonth() + by)
  month.value = date.toISOString().slice(0, 7)
}
function jump(e: Event) {
  const input = e.target as HTMLInputElement
  if (isDay(input.value + '-01') && input.value <= currentMonth.value) month.value = input.value
  else input.value = month.value
}
function chooseLatest() {
  open.value = false
  emit('latest')
}
function choose(day: string) {
  open.value = false
  emit('choose', day)
}
</script>

<template>
  <button
    class="trigger"
    type="button"
    :aria-label="label"
    aria-haspopup="dialog"
    :aria-expanded="open"
    @click="show"
  >
    <CalendarDays :size="15" />{{ title }}<ChevronDown :size="13" />
  </button>
  <Modal v-model="open" :title="label">
    <div class="month-nav">
      <button
        type="button"
        class="icon-btn"
        aria-label="上个月"
        :disabled="month <= '0001-01'"
        @click="step(-1)"
      >
        <ChevronLeft :size="20" />
      </button>
      <label class="month-picker">
        {{ month.slice(0, 4) }} 年 {{ Number(month.slice(5)) }} 月 <ChevronDown :size="15" />
        <input type="month" aria-label="跳转到月份" :value="month" :max="currentMonth" @change="jump" />
      </label>
      <button
        type="button"
        class="icon-btn"
        aria-label="下个月"
        :disabled="month >= currentMonth"
        @click="step(1)"
      >
        <ChevronRight :size="20" />
      </button>
    </div>
    <DiaryDays
      month
      :partner="partner"
      :start="month + '-01'"
      :size="size"
      :today="today"
      :selected="day"
      @choose="choose"
    />
    <template #footer>
      <div class="month-exit">
        <button type="button" class="btn" @click="choose(today)"><CalendarCheck :size="17" />回到今天</button>
        <button v-if="partner" type="button" class="btn primary" @click="chooseLatest">
          最近有分享的一天
        </button>
        <RouterLink v-else :to="{ path: '/me/recap', query: { month } }" class="btn primary"
          >查看本月回忆<ChevronRight :size="16"
        /></RouterLink>
      </div>
    </template>
  </Modal>
</template>

<style scoped>
.trigger,
.month-nav,
.month-picker,
.month-exit {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 44px;
}
.trigger {
  color: var(--brand);
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.month-nav,
.month-exit {
  justify-content: space-between;
}
.month-nav {
  margin: -6px -5px 10px;
}
.month-picker {
  position: relative;
  font-size: 18px;
  font-weight: 750;
}
.month-picker:focus-within {
  outline: 2px solid var(--leaf);
  border-radius: 8px;
}
.month-picker input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
  opacity: 0;
}
.month-picker input::-webkit-calendar-picker-indicator {
  width: 100%;
  height: 100%;
  inset: 0;
  position: absolute;
  cursor: pointer;
}
@media (max-width: 370px) {
  .trigger {
    font-size: 12px;
    gap: 2px;
  }
  .month-exit .btn {
    padding-inline: 9px;
    font-size: 13px;
  }
}
</style>
