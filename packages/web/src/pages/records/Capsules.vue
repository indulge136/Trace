<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Clock3, LockKeyhole, Mail, MailOpen, MapPin, PenLine, Trash2 } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import { instant, localInput, localZone, zoneLabel } from '@/time'
import type { Place } from '@/types'
import PlacePicker from '@/components/PlacePicker.vue'
import Modal from '@/components/Modal.vue'

type Envelope = components['schemas']['Envelope']
const app = useApp(),
  route = useRoute(),
  router = useRouter()
const root = '/me/capsules'
const rows = ref<Envelope[]>([]),
  place = ref<Place | null>(null)
const writing = ref(!!route.query.write),
  byDate = ref(false),
  busy = ref(false),
  loading = ref(true)
const error = ref(''),
  text = ref(''),
  when = ref(localInput(new Date(Date.now() + 86400000 * 365)))
const letter = ref(''),
  reading = ref<Envelope>()
const show = ref(false)
const priority = (r: Envelope) => (r.ready && !r.opened_at ? 2 : 0) + Number(r.place_id === route.query.at)
const sorted = computed(() => [...rows.value].sort((a, b) => priority(b) - priority(a)))
const date = (s: string) => localInput(s).replace('T', ' ')
let timer = 0,
  generation = 0
async function reload() {
  const key = ++generation
  try {
    const result = await api<Envelope[]>(root)
    if (key !== generation) return
    rows.value = result
    window.clearTimeout(timer)
    const times = result.filter((c) => !c.ready && c.unlock_at).map((c) => Date.parse(c.unlock_at!))
    if (times.length)
      timer = window.setTimeout(
        reload,
        Math.max(5000, Math.min(86400000, Math.min(...times) - Date.now() + 250)),
      )
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}
onMounted(async () => {
  window.addEventListener('focus', reload)
  reload()
  if (route.query.write) {
    try {
      place.value = await api<Place>('/places/' + encodeURIComponent(String(route.query.write)))
    } catch (e) {
      error.value = (e as Error).message
    }
  }
})
onBeforeUnmount(() => {
  generation++
  window.clearTimeout(timer)
  window.removeEventListener('focus', reload)
})
async function action(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await fn()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
function leaveEditor() {
  writing.value = false
  text.value = ''
  place.value = null
  error.value = ''
  if (route.query.write) router.replace(root)
}
function seal() {
  action(async () => {
    if (place.value?.kind !== 'place') throw Error('请选择一个具体地点')
    const unlock_at = byDate.value ? instant(when.value, localZone) : null
    await post(root, { place_id: place.value.id, letter: text.value.trim(), unlock_at })
    leaveEditor()
    app.toast('已封存，只有你能拆开这封信')
    await reload()
  })
}
function read(c: Envelope) {
  action(async () => {
    letter.value = (await post<{ letter: string }>(root + '/' + c.id + '/open')).letter
    reading.value = c
    show.value = true
    await reload()
  })
}
async function discard(c: Envelope) {
  if (!(await app.confirm('永久删除这封信？删除后无法恢复。'))) return
  action(async () => {
    await api(root + '/' + c.id, { method: 'DELETE' })
    await reload()
  })
}
</script>
<template>
  <section class="page stack letters">
    <header class="between mobile-toolbar">
      <RouterLink class="muted only-desktop" to="/me">‹ 我的</RouterLink>
      <h1>地点时光胶囊</h1>
      <small><LockKeyhole :size="14" /> 仅自己可见</small>
    </header>
    <div class="intro stack">
      <small v-if="app.config.demo_enabled">展示账号由多人共用。请用独立账号写私人信件。</small>
      <p>给未来的自己写封信，等某一天，或等你再回到这里。</p>
      <button v-if="!writing" class="btn primary" @click="writing = true">
        <PenLine :size="16" />写一封信
      </button>
    </div>
    <form v-if="writing" class="card stack" @submit.prevent="seal">
      <PlacePicker v-model="place" placeholder="把信留在哪个地点？" />
      <label class="stack"
        >给未来的自己
        <textarea
          v-model="text"
          rows="6"
          required
          maxlength="2000"
          placeholder="再次回到这里时，希望你还记得今天的……"
        />
      </label>
      <div class="between">
        <b>什么时候可以拆信？</b><small class="muted">{{ text.length }} / 2000</small>
      </div>
      <div class="row wrap">
        <button
          type="button"
          class="chip"
          :class="{ active: !byDate }"
          :aria-pressed="!byDate"
          @click="byDate = false"
        >
          <MapPin :size="15" />下次到访
        </button>
        <button
          type="button"
          class="chip"
          :class="{ active: byDate }"
          :aria-pressed="byDate"
          @click="byDate = true"
        >
          <Clock3 :size="15" />指定时间
        </button>
      </div>
      <label v-if="byDate" class="stack"
        >开启时间 · {{ zoneLabel(localZone) }}<input v-model="when" type="datetime-local" required
      /></label>
      <p v-else class="small muted">下次在同一地点新记一条足迹即可开启。私密足迹也可以，无需后台定位。</p>
      <div class="row">
        <button type="button" class="btn" :disabled="busy" @click="leaveEditor">取消</button>
        <button class="btn primary grow" :disabled="busy || !text.trim() || !place">封存这封信</button>
      </div>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="!writing">
      <h2>我的信箱 · {{ rows.length }}</h2>
      <p v-if="!loading && !rows.length && !error" class="muted">
        还没有信。想想看，第一次来到这座城市时，你最想问未来的自己什么？
      </p>
      <article v-for="c in sorted" :key="c.id" class="card stack">
        <div class="between">
          <h3><component :is="c.opened_at ? MailOpen : Mail" :size="19" /> {{ c.place_name }}</h3>
          <button class="icon-btn" aria-label="删除信件" :disabled="busy" @click="discard(c)">
            <Trash2 :size="16" />
          </button>
        </div>
        <small class="muted"
          >{{ date(c.created_at) }} 封存 ·
          {{
            c.opened_at
              ? '已读'
              : c.ready
                ? '可以拆信'
                : c.unlock_at
                  ? date(c.unlock_at) + ' 开启'
                  : '等你再来'
          }}</small
        >
        <button
          class="btn"
          :class="{ primary: !c.opened_at }"
          v-if="c.ready"
          :disabled="busy"
          @click="read(c)"
        >
          {{ c.opened_at ? '再读一遍' : '拆信' }}
        </button>
        <RouterLink
          v-else-if="!c.unlock_at"
          class="btn"
          :to="{ path: '/record', query: { node_id: c.place_id } }"
          >在这里记一笔</RouterLink
        >
      </article>
    </template>
    <Modal v-model="show" title="来自过去的你">
      <div class="paper stack" v-if="reading">
        <small>{{ reading.place_name }} · {{ date(reading.created_at) }}</small>
        <p>{{ letter }}</p>
      </div>
    </Modal>
  </section>
</template>
<style scoped>
.letters {
  max-width: 700px;
}
.intro {
  padding: 24px;
  border-radius: 20px;
  background: linear-gradient(125deg, #dbf3e8, #fff3da);
  justify-items: start;
}
.intro p {
  color: #415f54;
}
textarea,
.paper {
  padding: 16px;
  background: #fffaf0;
  line-height: 2;
  border-radius: 12px;
}
.paper {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
h3,
label,
form,
input {
  min-width: 0;
  overflow-wrap: anywhere;
}
[role='alert'] {
  color: var(--danger);
}
</style>
