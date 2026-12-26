<script setup lang="ts">
import { computed } from 'vue'
import { CalendarPlus, Check, ChevronRight, MapPin, Soup } from 'lucide-vue-next'
import { calendarText, calendarUTC, downloadCalendar } from '@/calendar'
import { localInput, localZone, zoneLabel } from '@/time'
import { useApp } from '@/store'
import type { MealDecision, MealPlan } from './common'

const props = defineProps<{ plan: MealPlan; busy: boolean }>()
const emit = defineEmits<{ decide: [action: MealDecision] }>()
const app = useApp()
const mine = computed(() => props.plan.sender_id === app.me?.id)
const zone = computed(() => app.me?.timezone || localZone)
const day = computed(() =>
  new Date(props.plan.starts_at).toLocaleDateString('zh-CN', {
    timeZone: zone.value,
    month: 'short',
    day: 'numeric',
    weekday: 'short',
  }),
)
const clock = computed(() => localInput(props.plan.starts_at, zone.value).slice(11))
const state = computed(
  () =>
    ({
      pending: mine.value ? '等对方确认' : '等你确认',
      accepted: '已约好',
      cancelled: '已取消',
      declined: '已婉拒',
      expired: '邀请已过期',
      elapsed: '约定时间已过',
    })[props.plan.status],
)

function save() {
  const plan = props.plan
  downloadCalendar('Meal', [
    'BEGIN:VEVENT',
    'UID:' + plan.id + '@trace',
    'DTSTAMP:' + calendarUTC(new Date()),
    'DTSTART:' + calendarUTC(new Date(plan.starts_at)),
    'DURATION:PT1H',
    'SUMMARY:Trace · ' + plan.meal_type,
    'LOCATION:' + calendarText(plan.venue),
    'END:VEVENT',
  ])
}
</script>

<template>
  <article class="meal-ticket" :data-state="plan.status" aria-label="约饭卡">
    <header>
      <span><Soup :size="20" />{{ plan.meal_type }}邀请</span>
      <b aria-live="polite"><Check v-if="plan.status === 'accepted'" :size="14" />{{ state }}</b>
    </header>
    <div class="meal-info">
      <time :datetime="plan.starts_at"
        ><strong>{{ clock }}</strong> {{ day }}</time
      >
      <small v-if="zone !== localZone">{{ zoneLabel(zone) }}</small>
      <component
        :is="plan.place_id ? 'RouterLink' : 'span'"
        class="meeting"
        :to="plan.place_id ? '/places/' + plan.place_id : undefined"
      >
        <MapPin :size="16" />{{ plan.venue }}<ChevronRight v-if="plan.place_id" :size="15" />
      </component>
      <span v-if="plan.note" class="note">{{ plan.note }}</span>
    </div>
    <footer v-if="plan.status === 'pending' || plan.status === 'accepted'">
      <template v-if="plan.status === 'accepted'">
        <button class="quiet" type="button" :disabled="busy" @click="emit('decide', 'cancelled')">
          取消饭约
        </button>
        <button class="btn primary sm" type="button" @click="save">
          <CalendarPlus :size="16" />导出日历
        </button>
      </template>
      <button
        v-else-if="mine"
        type="button"
        class="quiet"
        :disabled="busy"
        @click="emit('decide', 'cancelled')"
      >
        撤回邀请
      </button>
      <template v-else>
        <button type="button" class="quiet" :disabled="busy" @click="emit('decide', 'declined')">
          这次不了
        </button>
        <button type="button" class="btn primary sm" :disabled="busy" @click="emit('decide', 'accepted')">
          <Check :size="16" />确认饭约
        </button>
      </template>
    </footer>
  </article>
</template>

<style scoped>
.meal-ticket {
  color: var(--ink);
  width: 100%;
  min-width: 0;
  border-radius: 20px;
  overflow: hidden;
  background: var(--surface);
  border: 1px solid #e7dfc4;
  box-shadow: 0 6px 18px #473d090a;
  line-height: 1.45;
  font-size: 14px;
}
header,
header span,
b,
.meeting,
time,
footer {
  display: flex;
  align-items: center;
  gap: 6px;
}
header {
  justify-content: space-between;
  flex-wrap: wrap;
  padding: 11px 14px;
  font-weight: 740;
  background: linear-gradient(115deg, #ffdc79, #fff4cc);
  color: #69411b;
}
.meal-ticket[data-state='accepted'] header {
  background: linear-gradient(115deg, #c1f0c7, #edfaed);
  color: var(--brand-strong);
}
.meal-ticket:not([data-state='accepted'], [data-state='pending']) header {
  background: #f0f2ec;
  color: var(--muted);
}
b {
  gap: 2px;
  padding: 3px 8px;
  font-size: 12px;
  font-weight: 650;
  background: #ffffffbd;
  border-radius: 20px;
  animation: confirm 0.22s ease-out;
}
.meal-info {
  display: grid;
  gap: 8px;
  padding: 12px 14px 14px;
  overflow-wrap: anywhere;
}
time {
  flex-wrap: wrap;
  gap: 4px 9px;
  font-weight: 650;
  font-size: 13px;
}
strong {
  font-size: 25px;
  letter-spacing: -0.04em;
  line-height: 1.3;
  font-variant-numeric: tabular-nums;
}
.meeting {
  text-wrap: balance;
  font-weight: 650;
  align-items: flex-start;
  line-height: 1.5;
}
.meeting svg {
  flex: none;
  margin-top: 2px;
  color: var(--brand);
}
a.meeting {
  color: var(--brand-strong);
}
.note,
small {
  color: var(--muted);
  font-size: 13px;
  white-space: pre-wrap;
}
footer {
  justify-content: space-between;
  gap: 4px;
  flex-wrap: wrap;
  border-top: 1px dashed #d6dbc9;
  padding: 6px 10px;
}
footer button {
  flex: 1;
  min-height: 40px;
  white-space: nowrap;
  font-size: 13px;
  padding-inline: 8px;
}
.quiet {
  color: #536357;
  background: transparent;
  font-weight: 600;
  border-radius: 24px;
}
.quiet:hover {
  background: #f0f4ed;
}
@keyframes confirm {
  from {
    transform: translateY(2px) scale(0.96);
    opacity: 0.5;
  }
}
@media (max-width: 355px) {
  header {
    padding: 9px 10px;
    font-size: 13px;
  }
  .meal-info {
    padding: 10px;
  }
  footer {
    padding: 5px;
  }
  footer button {
    padding-inline: 5px;
  }
}
</style>
