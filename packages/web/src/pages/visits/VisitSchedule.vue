<script setup lang="ts">
import { computed } from 'vue'
import { Clock3 } from 'lucide-vue-next'
import { isDay, shiftDay } from '@/time'
import { zoneLabel } from './timing'

const props = defineProps<{
  start: string
  end: string
  due: string
  zone: string
  next?: string
  action?: string
}>()
const date = computed(() => props.start.slice(0, 10))
function daySuffix(value: string) {
  const day = value.slice(0, 10)
  if (day === date.value) return ''
  if (isDay(date.value) && day === shiftDay(date.value, 1)) return '次日 '
  return day.slice(5).replace('-', '/') + ' '
}
</script>

<template>
  <div v-if="start && end && due" class="visit-stamp">
    <div class="stamp-date">
      <Clock3 :size="15" />
      <time :datetime="date">{{ date.replaceAll('-', '.') }}</time>
      <span>{{ zoneLabel(zone) }}</span>
    </div>
    <div class="stamp-hours">
      <span>观察时段</span>
      <span>提交截止</span>
      <strong>
        <time :datetime="start">{{ start.slice(11) }}</time>
        <span> – </span>
        <time :datetime="end"
          ><small>{{ daySuffix(end) }}</small
          >{{ end.slice(11) }}</time
        >
      </strong>
      <strong
        ><time :datetime="due"
          ><small>{{ daySuffix(due) }}</small
          >{{ due.slice(11) }}</time
        ></strong
      >
    </div>
    <p v-if="next && action && next !== due" class="stamp-next">
      {{ action }} {{ daySuffix(next) }}{{ next.slice(11) }}
    </p>
  </div>
</template>

<style scoped>
.visit-stamp {
  display: grid;
  gap: 8px;
  padding: 12px 15px;
  color: var(--brand-strong);
  background: linear-gradient(110deg, var(--soft), #f3faf4);
  border-radius: 15px;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.stamp-date {
  display: flex;
  align-items: center;
  gap: 7px;
  font-weight: 650;
}
.stamp-date span {
  margin-left: auto;
}
.stamp-hours {
  display: grid;
  grid-template-columns: 1.72fr minmax(65px, 1fr);
  line-height: 1.48;
  color: #426c52;
  align-items: end;
}
.stamp-hours > :nth-child(even) {
  border-left: 1px dashed #b3d9bd;
  padding-left: clamp(10px, 3vw, 24px);
}
.stamp-hours strong {
  font-size: 20px;
  font-weight: 800;
  color: var(--ink);
}
.stamp-hours strong span {
  color: var(--leaf);
}
.stamp-hours small {
  font-weight: 650;
  color: var(--brand);
}
.stamp-hours time {
  display: inline-block;
}
.stamp-next {
  border-top: 1px dashed #badcc4;
  padding-top: 7px;
}
@media (max-width: 370px) {
  .visit-stamp {
    padding: 10px 12px;
  }
  .stamp-hours strong {
    font-size: 17px;
  }
}
</style>
