<script setup lang="ts">
import { computed, ref } from 'vue'
import { Bell, BellOff, CalendarPlus, Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { requestKey } from '@/api/client'
import { localInput } from '@/time'
import { useApp } from '@/store'
import { useCapture, type Reminder } from './capture'

const app = useApp()
const capture = useCapture()
const days = ['日', '一', '二', '三', '四', '五', '六']
const week = [1, 2, 3, 4, 5, 6, 0]
const drafts = () => ({ time: '21:30', weekdays: [...week], id: '', enabled: true })
const draft = ref<Reminder>(drafts())
const editing = ref(!capture.reminders.length)
const error = ref('')
const system = ref(false)
const requesting = ref(false)
const available = !!window.Notification && window.isSecureContext
const enabled = computed(() => capture.reminders.filter((r) => r.enabled))
try {
  system.value =
    available &&
    Notification.permission === 'granted' &&
    localStorage.getItem(capture.prefix() + 'notify') === 'yes'
} catch {
  /* Optional system notifications may be disabled. */
}
function edit(rule?: Reminder) {
  draft.value = rule ? { ...rule, weekdays: [...rule.weekdays] } : drafts()
  editing.value = true
  error.value = ''
}
function save() {
  const { id, time, weekdays } = draft.value
  if (!time || !weekdays.length) {
    error.value = '请选择提醒时间和至少一天。'
    return
  }
  const others = capture.reminders.filter((r) => r.id !== id)
  if (others.some((r) => r.time === time && r.weekdays.some((day) => weekdays.includes(day)))) {
    error.value = '同一天已有这个时间的提醒。'
    return
  }
  capture.updateReminders([
    ...others,
    { ...draft.value, id: id || requestKey(), weekdays: week.filter((day) => weekdays.includes(day)) },
  ])
  editing.value = false
  error.value = ''
  app.toast('已保存提醒')
}
function toggle(rule: Reminder) {
  capture.updateReminders(
    capture.reminders.map((r) => (r.id === rule.id ? { ...r, enabled: !r.enabled } : r)),
  )
}
async function remove(rule: Reminder) {
  if (!(await app.confirm('删除 ' + rule.time + ' 的记录提醒？'))) return
  capture.updateReminders(capture.reminders.filter((r) => r.id !== rule.id))
}
async function toggleNotifications(event: Event) {
  const input = event.target as HTMLInputElement
  const owner = capture.owner
  const enabled = input.checked
  input.checked = system.value
  requesting.value = true
  error.value = ''
  try {
    if (enabled && (await Notification.requestPermission()) !== 'granted') {
      error.value = '浏览器通知权限已关闭，仍可使用站内提醒。'
      return
    }
    if (!owner || capture.owner !== owner) return
    localStorage.setItem(capture.prefix() + 'notify', enabled ? 'yes' : 'no')
    system.value = enabled
  } catch {
    error.value = '这个浏览器暂时无法开启通知，请使用日历提醒。'
  } finally {
    requesting.value = false
  }
}
function calendar() {
  const names = ['SU', 'MO', 'TU', 'WE', 'TH', 'FR', 'SA']
  const now = new Date()
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Trace//Reminders//ZH']
  for (const rule of enabled.value) {
    const start = new Date(localInput(now).slice(0, 10) + 'T' + rule.time)
    for (let offset = 0; offset <= 7; offset++) {
      if (start >= now && rule.weekdays.includes(start.getDay())) break
      start.setDate(start.getDate() + 1)
    }
    if (!rule.weekdays.includes(start.getDay())) {
      error.value = '请选择有效的提醒日期和时间。'
      return
    }
    lines.push(
      'BEGIN:VEVENT',
      'UID:' + rule.id + '@trace',
      'DTSTAMP:' + now.toISOString().replace(/[-:]|[.][0-9]+/g, ''),
      'DTSTART:' + localInput(start).replace(/[-:]/g, '') + '00',
      'DURATION:PT5M',
      'RRULE:FREQ=WEEKLY;BYDAY=' + rule.weekdays.map((day) => names[day]).join(','),
      'SUMMARY:Trace · 记录足迹',
      'URL:' + location.origin + '/record',
      'DESCRIPTION:整理今天的照片',
      '  ' + location.origin + '/me/journey?mode=photos',
      'BEGIN:VALARM',
      'TRIGGER:PT0M',
      'ACTION:DISPLAY',
      'DESCRIPTION:今天有什么想留住的？',
      'END:VALARM',
      'END:VEVENT',
    )
  }
  lines.push('END:VCALENDAR', '')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([lines.join('\r\n')], { type: 'text/calendar;charset=utf-8' }))
  a.download = 'Trace-reminders.ics'
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(a.href), 5000)
}
</script>
<template>
  <section class="card stack settings">
    <header class="between">
      <h2>提醒我</h2>
      <button class="btn" v-if="!editing" @click="edit()"><Plus :size="17" />新增提醒</button>
    </header>
    <p class="small muted">Trace 打开时，到点提醒你拍照或整理相册。提醒本身无需定位。</p>
    <form v-if="editing" class="stack" @submit.prevent="save">
      <label class="between"
        >提醒时间<input type="time" aria-label="提醒时间" required v-model="draft.time"
      /></label>
      <fieldset>
        <legend>每周重复</legend>
        <div class="week">
          <label v-for="day in week" :key="day">
            <input v-model="draft.weekdays" type="checkbox" :value="day" :aria-label="'周' + days[day]" />
            <span>{{ days[day] }}</span>
          </label>
        </div>
      </fieldset>
      <div class="row">
        <button
          class="btn"
          v-if="capture.reminders.length"
          type="button"
          @click="
            () => {
              editing = false
              error = ''
            }
          "
        >
          取消
        </button>
        <button type="submit" class="btn primary grow">保存提醒</button>
      </div>
    </form>
    <div v-else>
      <article class="row" v-for="rule in capture.reminders" :key="rule.id">
        <button class="grow edit" @click="edit(rule)">
          <b>{{ rule.time }} <Pencil :size="14" /></b>
          <small>{{
            rule.weekdays.length === 7 ? '每天' : '周' + rule.weekdays.map((day) => days[day]).join('、')
          }}</small>
        </button>
        <button class="btn" :aria-pressed="rule.enabled" @click="toggle(rule)">
          <component :is="rule.enabled ? Bell : BellOff" :size="16" />{{ rule.enabled ? '已开启' : '已关闭' }}
        </button>
        <button class="icon-btn" :aria-label="'删除 ' + rule.time + ' 提醒'" @click="remove(rule)">
          <Trash2 :size="18" />
        </button>
      </article>
      <p v-if="!capture.reminders.length" class="muted">暂无提醒</p>
    </div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <template v-if="enabled.length && !editing">
      <label class="row" v-if="available"
        ><input
          type="checkbox"
          :checked="system"
          :disabled="requesting"
          @change="toggleNotifications"
        />允许浏览器通知</label
      >
      <button class="btn" @click="calendar"><CalendarPlus :size="17" />导出日历提醒</button>
      <p class="muted small">
        将文件导入系统日历，关闭网页后也能按日历设置收到提醒。导入后请在日历中管理这些日程。
      </p>
    </template>
  </section>
</template>
<style scoped>
.settings {
  gap: 14px;
}
.settings input[type='time'] {
  width: auto;
  font-size: 24px;
  font-weight: 800;
  color: var(--brand);
  text-align: center;
}
fieldset {
  border: 0;
  padding: 0;
  margin: 0;
  min-width: 0;
}
.week {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 4px;
  margin-top: 10px;
}
.week label {
  position: relative;
  display: grid;
  cursor: pointer;
  min-height: 44px;
  place-items: center;
}
.week input {
  opacity: 0;
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
}
.week span {
  display: grid;
  place-items: center;
  border-radius: 40px;
  background: var(--bg);
  width: 100%;
  max-width: 44px;
  aspect-ratio: 1;
  min-height: 33px;
  transition:
    color 0.18s,
    background 0.18s;
}
.week input:checked + span {
  background: var(--brand);
  color: var(--surface);
  font-weight: 800;
}
.week input:focus-visible + span {
  outline: 2px solid var(--leaf);
  outline-offset: 2px;
}
article {
  border-top: 1px solid var(--line);
  padding-block: 12px;
  gap: 6px;
}
.edit {
  display: grid;
  text-align: left;
}
.edit b {
  font-size: 23px;
  line-height: 1.2;
}
.edit small,
.edit svg {
  color: var(--muted);
}
article .btn {
  padding-inline: 12px;
}
article .icon-btn {
  width: 44px;
  height: 44px;
}
article [aria-pressed='true'] {
  color: var(--brand-strong);
  background: var(--soft);
  border-color: transparent;
}
@media (max-width: 359px) {
  .week {
    gap: 1px;
  }
  .week span {
    min-height: 28px;
  }
}
</style>
