<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  Bell,
  Camera,
  ChevronRight,
  Clock3,
  Footprints,
  Images,
  LockKeyhole,
  MapPin,
  Navigation,
  Pause,
  Play,
  Route,
  ScanLine,
  Square,
} from 'lucide-vue-next'
import { localInput } from '@/time'
import { useCapture, minute, clock } from './capture'
import QuickSettings from './QuickSettings.vue'
import ReminderSettings from './ReminderSettings.vue'
import VisitStops from './VisitStops.vue'
import FocusHistory from './FocusHistory.vue'

const PhotoJournal = defineAsyncComponent(() => import('./PhotoJournal.vue'))
const route = useRoute()
const capture = useCapture()
const modes = [
  { id: 'quick', name: '随手记', icon: Camera },
  { id: 'remind', name: '提醒我', icon: Bell },
  { id: 'visit', name: '智能到访', icon: ScanLine },
  { id: 'focus', name: '专注行程', icon: Route },
]
const selected = computed(() => {
  const mode = route.query.mode
  if (mode === 'quick' || mode === 'photos' || mode === 'visit' || mode === 'remind' || mode === 'focus')
    return mode
  return capture.active || 'visit'
})
const visit = computed(() => selected.value === 'visit')
const here = computed(() => selected.value === capture.active)
const threshold = ref(15)
const endTime = ref(localInput(new Date(Date.now() + 120 * minute)))
watch(selected, () => {
  if (!capture.active) {
    capture.error = ''
    capture.hint = ''
  }
})
function start() {
  const end = visit.value ? Date.now() + 12 * 60 * minute : new Date(endTime.value).getTime()
  capture.start(visit.value ? 'visit' : 'focus', end, threshold.value)
}
</script>
<template>
  <section class="page stack journey">
    <header class="page-title mobile-toolbar">
      <h1>记录方式</h1>
      <div class="row links">
        <RouterLink v-if="selected === 'quick'" class="btn sm" to="/me/journey?mode=photos"
          ><Images :size="16" />整理今天</RouterLink
        >
        <RouterLink to="/me/records" class="btn sm"><Footprints :size="16" />我的足迹</RouterLink>
      </div>
    </header>
    <nav class="ways" aria-label="记录方式">
      <RouterLink
        v-for="way in modes"
        :key="way.id"
        replace
        :to="{ path: '/me/journey', query: { mode: way.id } }"
        :aria-current="selected === way.id ? 'page' : undefined"
        :class="[way.id, { chosen: selected === way.id }]"
      >
        <span
          ><component :is="way.icon" :size="22" /><i v-if="capture.active === way.id" aria-label="已开启"
        /></span>
        {{ way.name }}
      </RouterLink>
    </nav>
    <RouterLink
      v-if="capture.active && !here"
      class="row continue"
      replace
      :to="{ path: '/me/journey', query: { mode: capture.active } }"
    >
      <Navigation :size="18" /><strong class="grow"
        >{{ capture.active === 'visit' ? '智能到访' : '专注行程' }} ·
        {{ capture.paused ? '已暂停' : '正在记录' }}</strong
      >查看<ChevronRight :size="16" />
    </RouterLink>
    <RouterLink
      v-if="selected !== 'photos' && selected !== 'quick'"
      class="organize row"
      to="/me/journey?mode=photos"
    >
      <span><Images :size="24" /></span>
      <div class="grow">
        <h3>整理今天</h3>
        <small>从相册按时间、地点整理足迹</small>
      </div>
      <ChevronRight :size="20" />
    </RouterLink>
    <p v-if="capture.storageError" role="alert" class="error">{{ capture.storageError }}</p>
    <div class="stack pane" :key="selected">
      <PhotoJournal v-if="selected === 'photos'" />
      <QuickSettings v-else-if="selected === 'quick'" />
      <ReminderSettings v-else-if="selected === 'remind'" />
      <template v-else>
        <section class="card stack tracker" :class="{ live: here && capture.running }">
          <div class="between wrap">
            <h2 class="row">
              <component :is="visit ? MapPin : Navigation" :size="22" /> {{ visit ? '智能到访' : '专注行程' }}
            </h2>
            <span v-if="here" class="small"><Clock3 :size="15" /> {{ clock(capture.deadline) }} 结束</span>
          </div>
          <template v-if="!here">
            <p v-if="visit" class="muted">
              在 100 米范围内停留一段时间后，生成一条候选足迹。你来决定保留哪些。
            </p>
            <p v-else class="muted">前台每 10 秒定位一次，记录步行或骑行路线。暂停前后的轨迹分段保存。</p>
            <label v-if="visit" class="between"
              >最短停留时间
              <select aria-label="最短停留时间" v-model.number="threshold">
                <option v-for="n in [5, 10, 15, 30]" :value="n" :key="n">{{ n }} 分钟</option>
              </select>
            </label>
            <label v-else class="field"
              >自动结束时间
              <input
                type="datetime-local"
                required
                aria-label="自动结束时间"
                v-model="endTime"
                :min="localInput(new Date())"
              />
            </label>
          </template>
          <p v-if="capture.hint && (here || !capture.active)" role="status">{{ capture.hint }}</p>
          <div class="row wrap" v-if="!capture.active || here">
            <button v-if="!capture.running" class="btn primary grow" @click="start">
              <Play :size="17" />{{ capture.paused ? '继续定位' : visit ? '开启本次行程' : '开始专注行程' }}
            </button>
            <button v-else class="btn grow" @click="capture.pause"><Pause :size="17" />暂停</button>
            <button v-if="here" class="btn grow" @click="capture.finish('定位已停止。')">
              <Square :size="15" />结束行程
            </button>
          </div>
          <p v-else class="small muted">请先结束正在进行的行程。</p>
          <p v-if="capture.error && !capture.active" class="error" role="alert">{{ capture.error }}</p>
          <p class="small muted">
            <LockKeyhole :size="14" />
            {{
              visit ? '前台每分钟定位一次，最长 12 小时。' : '轨迹仅存本机。'
            }}切换应用即暂停，关闭网页即结束。
          </p>
        </section>
        <VisitStops v-if="visit" />
        <FocusHistory v-else />
      </template>
    </div>
    <p v-if="selected !== 'photos' && selected !== 'quick'" class="small muted terms">
      提醒、候选点和行程只保留在此浏览器，重新登录同一账号可查看。确认保留的足迹会同步到账号。
    </p>
  </section>
</template>
<style scoped>
.journey {
  max-width: 720px;
}
.page-title {
  margin-bottom: 0;
}
.ways {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}
.ways a {
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 7px;
  padding: 12px 0;
  font-size: 14px;
  border-radius: 18px;
  border: 1px solid var(--line);
  font-weight: 650;
  background: var(--surface);
  transition:
    background 0.2s,
    border-color 0.2s;
}
.ways span {
  position: relative;
  display: grid;
  place-items: center;
  background: var(--soft);
  color: var(--brand);
  width: 42px;
  height: 42px;
  border-radius: 15px;
  transition: transform 0.2s;
}
.ways i {
  position: absolute;
  right: -2px;
  top: -2px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 2px solid var(--surface);
  background: var(--leaf);
}
.ways .quick span {
  color: #ac441d;
  background: #ffeadb;
}
.ways .remind span {
  color: #845906;
  background: #fff3c4;
}
.ways .focus span {
  color: #255e9e;
  background: #dfedff;
}
.ways .chosen {
  background: var(--soft);
  border-color: var(--leaf);
  color: var(--brand-strong);
}
.ways .chosen span {
  background: var(--brand);
  color: var(--surface);
  transform: rotate(-6deg);
}
.ways a:active span {
  transform: scale(0.94);
}
.continue {
  background: var(--soft);
  color: var(--brand-strong);
  border-radius: 15px;
  padding: 12px 15px;
}
.organize {
  border-radius: var(--radius);
  padding: 14px 17px;
  gap: 14px;
  background:
    radial-gradient(ellipse 60% 170% at 95% -40%, #ffda6545 65%, transparent 66%),
    linear-gradient(110deg, #fff6d7, #ffeedf);
  color: #693e19;
  transition: transform 0.2s;
}
.organize span {
  width: 45px;
  height: 45px;
  border-radius: 15px;
  background: var(--surface);
  display: grid;
  place-items: center;
  transform: rotate(-6deg);
  color: #ae552b;
  box-shadow: 0 3px 8px #a96f2521;
  transition: transform 0.2s;
}
.organize:active span {
  transform: rotate(4deg);
}
.tracker {
  gap: 14px;
}
.tracker select {
  width: auto;
  min-width: 110px;
}
.tracker h2 svg,
.tracker [role='status'] {
  color: var(--brand);
  font-weight: 650;
}
.tracker.live {
  background: linear-gradient(145deg, var(--soft), var(--surface) 70%);
}
.terms {
  padding-inline: 5px;
}
.pane {
  animation: journey-appear 0.22s ease-out;
}
@keyframes journey-appear {
  from {
    opacity: 0.45;
    transform: translateY(6px);
  }
}
@media (max-width: 470px) {
  .links {
    gap: 5px;
  }
  .links .btn {
    gap: 4px;
    min-height: 44px;
    padding-inline: 9px;
  }
  .ways {
    gap: 5px;
  }
  .ways a {
    font-size: 13px;
  }
  .journey,
  .pane {
    gap: 12px;
  }
  .organize {
    padding: 12px 14px;
    gap: 10px;
  }
  .organize small {
    font-size: 12px;
  }
}
@media (max-width: 350px) {
  .links .btn svg {
    display: none;
  }
  .ways a {
    font-size: 12px;
  }
  .ways span {
    width: 37px;
    height: 37px;
  }
  .organize {
    padding-inline: 10px;
  }
}
</style>
