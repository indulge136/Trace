<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowUpRight,
  Check,
  ChevronRight,
  Clock3,
  Heart,
  Inbox,
  LockKeyhole,
  Mail,
  MailOpen,
  MapPin,
  PenLine,
  Send,
  Trash2,
  Undo2,
} from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, post } from '@/api/client'
import Avatar from '@/components/Avatar.vue'
import Modal from '@/components/Modal.vue'
import { useApp } from '@/store'
import { localInput } from '@/time'
import { hasExpired, useExpiry } from './expiry'
import { scheduleUnlock } from './placeLetters'
import LetterComposer from './LetterComposer.vue'

type Envelope = components['schemas']['Envelope']
type Sent = components['schemas']['SentEnvelope']
const app = useApp()
const route = useRoute()
const router = useRouter()
const root = '/me/capsules'
const received = ref<Envelope[]>([])
const sent = ref<Sent[]>([])
const busy = ref(false)
const loading = ref(true)
const error = ref('')
const reading = ref<{ envelope: Envelope; body: string }>()
const writing = computed(() => !!(route.query.write || route.query.to || route.query.compose))
const outbox = computed(() => route.query.box === 'sent')
const pending = (row: Envelope) => !!row.sender && !row.accepted_at
const ready = computed(() => received.value.filter((c) => c.ready && !c.opened_at).length)
const awaiting = computed(() => received.value.filter(pending).length)
const missing = computed(() => route.query.letter && !received.value.some((c) => c.id === route.query.letter))
const date = (s: string) => localInput(s).replace('T', ' ')
const isHere = (c: Envelope) => c.id === route.query.letter || c.place_id === route.query.at
function priority(c: Envelope) {
  const status = c.opened_at ? 0 : c.ready ? 3 : pending(c) ? 2 : 1
  return status + (isHere(c) ? 4 : 0)
}
const rows = computed(() => [...received.value].sort((a, b) => priority(b) - priority(a)))
const headline = computed(() => {
  if (outbox.value) return sent.value.length ? '已寄出 ' + sent.value.length + ' 封信' : '给好友留一封信'
  if (ready.value) return '有 ' + ready.value + ' 封信可以拆开'
  if (awaiting.value) return '有 ' + awaiting.value + ' 封新来信'
  return '把信留在一个地方'
})
const summary = computed(() => {
  if (outbox.value) return '这里可以撤回信件。对方是否收下、到访或拆信，只有对方知道。'
  if (awaiting.value && ready.value) return '还有 ' + awaiting.value + ' 封好友来信，等你决定是否收下。'
  if (awaiting.value) return '先看看地点，再决定要不要收下。'
  return '给好友或未来的自己写信，等下次在这里记足迹时再拆开。'
})
let generation = 0
let timer = 0
let poll = 0
let stopped = false
function closeLetter() {
  reading.value = undefined
}
function expire() {
  received.value = received.value.filter((c) => !hasExpired(c))
  sent.value = sent.value.filter((c) => !hasExpired(c))
  if (reading.value && hasExpired(reading.value.envelope)) closeLetter()
}
useExpiry(() => [...received.value, ...sent.value], expire)
async function reload() {
  if (stopped || writing.value || route.path !== root) return
  const revision = ++generation
  try {
    const [incoming, outgoing] = await Promise.all([api<Envelope[]>(root), api<Sent[]>(root + '/sent')])
    if (revision !== generation) return
    received.value = incoming.filter((c) => !hasExpired(c))
    sent.value = outgoing.filter((c) => !hasExpired(c))
    if (reading.value && !received.value.some((c) => c.id === reading.value!.envelope.id && c.ready)) {
      closeLetter()
      app.toast('这封信已失效')
    }
    error.value = ''
    clearTimeout(timer)
    timer = scheduleUnlock(incoming, reload)
  } catch (e) {
    if (revision !== generation) return
    if (reading.value?.envelope.sender) closeLetter()
    error.value = (e as Error).message
  } finally {
    if (revision === generation) loading.value = false
  }
}
function refresh() {
  if (!document.hidden && !busy.value) reload()
}
function visibility() {
  if (document.hidden && reading.value?.envelope.sender) closeLetter()
  else refresh()
}
watch(
  () => route.fullPath,
  () => {
    generation++
    closeLetter()
    error.value = ''
    if (!writing.value) reload()
  },
  { immediate: true },
)
onMounted(() => {
  window.addEventListener('focus', refresh)
  document.addEventListener('visibilitychange', visibility)
  poll = window.setInterval(() => {
    if (reading.value?.envelope.sender) refresh()
  }, 8000)
})
onBeforeUnmount(() => {
  generation++
  stopped = true
  clearTimeout(timer)
  clearInterval(poll)
  window.removeEventListener('focus', refresh)
  document.removeEventListener('visibilitychange', visibility)
})
function mailbox(showSent: boolean) {
  router.replace({ path: root, query: showSent ? { box: 'sent' } : {} })
}
async function action(run: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  generation++
  error.value = ''
  try {
    await run()
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    busy.value = false
    await reload()
  }
}
function accept(c: Envelope) {
  action(async () => {
    const updated = await post<Envelope>(root + '/' + c.id + '/accept')
    received.value = received.value.map((item) => (item.id === c.id ? updated : item))
    app.toast('已收下，下次在这里记足迹就可以拆信')
    app.refresh()
  })
}
function read(c: Envelope) {
  action(async () => {
    const { letter } = await post<{ letter: string }>(root + '/' + c.id + '/open')
    if (!stopped && !document.hidden && !hasExpired(c) && !outbox.value && !writing.value)
      reading.value = { envelope: c, body: letter }
  })
}
async function remove(c: Envelope | Sent) {
  const outgoing = 'recipient' in c
  const prompt = outgoing
    ? '撤回这封信？对方将无法继续查看。'
    : pending(c)
      ? '婉拒这封信？信件将删除，对方不会收到通知。'
      : '永久删除这封信？删除后无法恢复。'
  if (!(await app.confirm(prompt))) return
  action(async () => {
    await api(root + (outgoing ? '/sent/' : '/') + c.id, { method: 'DELETE' })
    if (outgoing) sent.value = sent.value.filter((item) => item.id !== c.id)
    else received.value = received.value.filter((item) => item.id !== c.id)
    if (route.query.letter === c.id) mailbox(false)
    app.toast(outgoing ? '已撤回信件' : '信件已移除')
    app.refresh()
  })
}
</script>

<template>
  <section class="page stack letters">
    <header class="between mobile-toolbar">
      <RouterLink class="muted only-desktop" to="/me">‹ 我的</RouterLink>
      <h1>{{ writing ? '写一封信' : '地点时光胶囊' }}</h1>
      <button
        v-if="!writing"
        class="btn primary"
        :disabled="busy"
        @click="router.replace({ path: root, query: { compose: '1' } })"
      >
        <PenLine :size="16" />写一封信
      </button>
      <small v-else class="muted"><LockKeyhole :size="14" /> 私人信件</small>
    </header>
    <LetterComposer
      v-if="writing"
      :key="route.fullPath"
      :place-id="route.query.write ? String(route.query.write) : undefined"
      :friend-id="route.query.to ? String(route.query.to) : undefined"
      @cancel="mailbox(false)"
      @saved="mailbox"
    />
    <template v-else>
      <div class="scene">
        <div class="copy">
          <h2>{{ headline }}</h2>
          <p>{{ summary }}</p>
        </div>
        <div aria-hidden="true" class="illustration">
          <div class="trail" />
          <div class="envelope">
            <div class="sheet"><Heart fill="currentColor" :size="17" /></div>
          </div>
          <span><MapPin :size="32" fill="currentColor" /></span>
        </div>
      </div>
      <nav class="box-switch" aria-label="我的信箱">
        <button :aria-pressed="!outbox" @click="mailbox(false)">
          <Inbox :size="17" />收信箱 <b>{{ received.length }}</b>
        </button>
        <button :aria-pressed="outbox" @click="mailbox(true)">
          <Send :size="16" />已寄出 <b>{{ sent.length }}</b>
        </button>
      </nav>
      <p v-if="error" role="alert">{{ error }} <button class="btn sm" @click="reload">重试</button></p>
      <p v-if="loading" role="status" class="muted">正在取信…</p>
      <template v-else-if="outbox">
        <p v-if="!sent.length && !error" class="empty"><Send />你寄给好友的信会出现在这里。</p>
        <article v-for="c in sent" :key="c.id" class="envelope-card">
          <div class="row">
            <Avatar :user="c.recipient" :size="38" />
            <div class="grow">
              <b>寄给 {{ c.recipient.display_name }}</b
              ><small>{{ date(c.created_at) }} 寄出</small>
            </div>
            <button class="btn sm" :disabled="busy" @click="remove(c)"><Undo2 :size="15" />撤回</button>
          </div>
          <RouterLink class="destination" :to="'/places/' + c.place_id"
            ><MapPin :size="18" />{{ c.place_name }}<ChevronRight :size="16"
          /></RouterLink>
          <small><Clock3 :size="14" /> {{ date(c.expires_at) }} 到期</small>
        </article>
      </template>
      <template v-else>
        <p v-if="!error && missing" role="status" class="muted">这封信已撤回或失效。</p>
        <p v-else-if="!received.length && !error" class="empty">
          <Mail />好友的来信和你写给自己的信都会在这里。
        </p>
        <article
          v-for="c in rows"
          :key="c.id"
          class="envelope-card"
          :class="{ invited: pending(c), ready: c.ready && !c.opened_at, current: isHere(c) }"
        >
          <div class="row">
            <Avatar v-if="c.sender" :user="c.sender" :size="38" />
            <div v-else class="personal"><LockKeyhole :size="19" /></div>
            <div class="grow">
              <b>{{ c.sender ? c.sender.display_name : '过去的我' }}</b>
              <small>{{ date(c.created_at) }} {{ c.sender ? '寄出' : '封存' }}</small>
            </div>
            <span class="seal"
              ><component
                :is="c.opened_at ? MailOpen : c.ready ? Mail : pending(c) ? Send : Clock3"
                :size="14"
              />
              {{
                c.opened_at
                  ? '已读'
                  : c.ready
                    ? '可拆信'
                    : pending(c)
                      ? '待收下'
                      : c.unlock_at
                        ? '定时开启'
                        : '等你再来'
              }}
            </span>
          </div>
          <RouterLink class="destination" :to="'/places/' + c.place_id"
            ><MapPin :size="18" />{{ c.place_name }}<ChevronRight :size="16"
          /></RouterLink>
          <p v-if="pending(c)">收下后，在这里新记一条足迹就能拆信。你可以只记给自己。</p>
          <p v-else-if="!c.ready && !c.unlock_at">在这里新记一条足迹就能拆信，私密记录也可以。</p>
          <div class="between foot">
            <small v-if="c.expires_at"><Clock3 :size="14" /> {{ date(c.expires_at) }} 到期</small>
            <small v-else-if="c.unlock_at && !c.ready"
              ><Clock3 :size="14" /> {{ date(c.unlock_at) }} 开启</small
            >
            <small v-else><LockKeyhole :size="14" /> 仅自己可见</small>
            <button
              v-if="!pending(c)"
              class="icon-btn"
              aria-label="删除信件"
              :disabled="busy"
              @click="remove(c)"
            >
              <Trash2 :size="16" />
            </button>
          </div>
          <div v-if="pending(c)" class="row controls">
            <button class="btn" :disabled="busy" @click="remove(c)">婉拒</button>
            <button class="btn primary grow" :disabled="busy" @click="accept(c)">
              <Check :size="17" />收下这封信
            </button>
          </div>
          <button
            v-else-if="c.ready"
            class="btn controls"
            :class="{ primary: !c.opened_at }"
            :disabled="busy"
            @click="read(c)"
          >
            <MailOpen :size="17" />{{ c.opened_at ? '再读一遍' : '拆信' }}
          </button>
          <RouterLink
            v-else-if="!c.unlock_at"
            class="btn controls"
            :to="{ path: '/record', query: { node_id: c.place_id, from: c.sender ? 'letter' : undefined } }"
            ><PenLine :size="16" />在这里记一笔</RouterLink
          >
        </article>
        <p v-if="received.some((c) => c.sender)" class="privacy">
          <LockKeyhole :size="14" />收下、到访和拆信都不会通知寄件人。
        </p>
      </template>
    </template>
    <Modal :model-value="!!reading" title="拆开地点信" @update:model-value="closeLetter">
      <div v-if="reading" class="paper">
        <div class="row">
          <Avatar v-if="reading.envelope.sender" :user="reading.envelope.sender" :size="42" />
          <div class="grow">
            <b>来自{{ reading.envelope.sender?.display_name || '过去的你' }}</b>
            <small>{{ date(reading.envelope.created_at) }}</small>
          </div>
          <Heart :size="22" fill="currentColor" />
        </div>
        <p>{{ reading.body }}</p>
        <span><MapPin :size="15" /> {{ reading.envelope.place_name }}</span>
      </div>
      <template v-if="reading?.envelope.sender" #footer>
        <div class="between">
          <button class="btn" @click="closeLetter">收好</button>
          <RouterLink
            class="btn primary"
            :to="{ path: root, query: { to: reading.envelope.sender.id, write: reading.envelope.place_id } }"
            >也写一封<ArrowUpRight :size="16"
          /></RouterLink>
        </div>
      </template>
    </Modal>
  </section>
</template>

<style scoped>
.letters {
  max-width: 724px;
  gap: 14px;
}
.scene {
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: center;
  overflow: hidden;
  min-height: 130px;
  gap: 10px;
  border: 1px solid #d2ecd5;
  background: linear-gradient(112deg, #e4f7dc 15%, #c2f0d1);
  padding: 18px 20px;
  border-radius: 22px;
}
.scene::before,
.scene::after {
  content: '';
  z-index: -1;
  position: absolute;
  background: #a3e8ac;
  border-radius: 50%;
  width: 80%;
  height: 88%;
  top: 73%;
  right: -26%;
  transform: rotate(-13deg);
}
.scene::after {
  background: #81d792;
  right: -16%;
  top: 90%;
  transform: rotate(8deg);
}
.copy {
  flex: 1;
}
.copy h2 {
  font-size: clamp(17px, 4.8vw, 23px);
  line-height: 1.4;
  font-weight: 850;
  margin: 0 0 6px;
  color: #143f28;
}
.copy p {
  font-size: 13px;
  color: #41634c;
  max-width: 24em;
}
.illustration {
  width: 112px;
  height: 83px;
  flex: none;
  margin-right: 8px;
  position: relative;
}
.trail {
  width: 120px;
  height: 48px;
  border-radius: 50%;
  position: absolute;
  border: 2px dashed #499561;
  border-bottom-color: transparent;
  inset: 8px 0 auto -10px;
  transform: rotate(-24deg);
}
.illustration span {
  position: absolute;
  top: -3px;
  right: -6px;
  color: var(--brand);
  transform: rotate(18deg);
}
.illustration svg {
  stroke: white;
  stroke-width: 1.4;
}
.envelope {
  width: 84px;
  height: 56px;
  position: absolute;
  bottom: 0;
  left: 11px;
  background: #fc8b4d;
  border: 3px solid white;
  border-radius: 10px;
  transform: rotate(-10deg);
  box-shadow: 0 6px 0 #18452e15;
  animation: mail-in 0.55s cubic-bezier(0.25, 0.95, 0.35, 1.25);
}
.envelope::before,
.envelope::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 7px;
}
.envelope::before {
  background: #ffbd4b;
  clip-path: polygon(0 0, 50% 52%, 100% 0, 100% 100%, 0 100%);
  z-index: 1;
}
.envelope::after {
  background: #ffdb64;
  clip-path: polygon(0 100%, 40% 46%, 60% 46%, 100% 100%);
  z-index: 1;
}
.sheet {
  position: absolute;
  inset: -12px 8px 4px;
  border-radius: 5px;
  background: #fffdf3;
  text-align: center;
  padding: 6px;
  color: #f16942;
  animation: sheet-in 0.45s 0.22s backwards;
}
.box-switch {
  display: flex;
  gap: 24px;
  padding-left: 3px;
  border-bottom: 1px solid var(--line);
}
.box-switch button {
  position: relative;
  min-height: 44px;
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--muted);
  font-size: 15px;
  font-weight: 700;
}
.box-switch b {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.box-switch button[aria-pressed='true'] {
  color: var(--brand-strong);
}
.box-switch button[aria-pressed='true']::after {
  content: '';
  position: absolute;
  bottom: -1px;
  inset-inline: 6px;
  height: 3px;
  border-radius: 2px;
  background: var(--leaf);
  animation: tab-in 0.23s ease;
}
.empty {
  display: grid;
  justify-items: center;
  gap: 12px;
  padding: 42px 12px;
  text-align: center;
  color: var(--muted);
  font-size: 14px;
}
.empty svg {
  color: var(--brand);
}
.envelope-card {
  display: grid;
  position: relative;
  gap: 8px;
  grid-template-columns: minmax(0, 1fr);
  border: 1px solid var(--line);
  background: white;
  box-shadow: var(--shadow);
  padding: 17px 18px;
  border-radius: var(--radius);
  animation: card-in 0.28s ease-out;
}
.envelope-card.ready {
  background: linear-gradient(110deg, #fffaf0, white);
  border-color: #f0d9ab;
}
.envelope-card.current {
  box-shadow: 0 0 0 2px #65bd81;
}
.envelope-card b,
.paper b {
  display: block;
  line-height: 1.4;
  font-weight: 780;
}
.envelope-card small,
.paper small,
.privacy {
  display: block;
  color: var(--muted);
  font-size: 12px;
}
small svg,
.privacy svg,
.paper span svg {
  vertical-align: -2px;
}
.envelope-card p {
  color: #465c4f;
  font-size: 13px;
}
.personal {
  display: grid;
  place-items: center;
  background: var(--soft);
  border-radius: 50%;
  width: 38px;
  height: 38px;
  color: var(--brand);
}
.seal {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border-radius: 8px;
  background: #f0f4f2;
  color: #526458;
  padding: 4px 9px;
  font-weight: 700;
  font-size: 12px;
  flex: none;
}
.ready .seal {
  background: #ffe8bd;
  color: #8c490a;
}
.invited .seal {
  background: #e4f6e6;
  color: #19663a;
}
.destination {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--ink);
  font-size: 17px;
  font-weight: 800;
  padding: 7px 0 0;
  border-top: 1px dashed #dbe4da;
}
.destination svg {
  color: var(--brand);
  flex-shrink: 0;
}
.destination svg:last-child {
  color: var(--muted);
  margin-left: auto;
}
.destination:hover {
  color: var(--brand);
}
.foot {
  min-height: 20px;
}
.foot button {
  color: var(--muted);
  margin: -9px -10px -9px 0;
}
.foot button:hover {
  color: var(--danger);
  background: #fff4ef;
}
.controls {
  margin-top: 5px;
}
.privacy {
  text-align: center;
}
[role='alert'] {
  color: var(--danger);
}
.paper {
  overflow-wrap: anywhere;
  background: #fffaf0;
  border: 1px solid #ede0c8;
  border-radius: 16px;
  padding: 20px;
  color: #503f28;
  position: relative;
  animation: unfold 0.48s cubic-bezier(0.23, 0.94, 0.34, 1.12);
  transform-origin: 50% 100%;
}
.paper .row svg {
  color: #ec704c;
  transform: rotate(12deg);
}
.paper p {
  line-height: 32px;
  font-size: 16px;
  white-space: pre-wrap;
  background: repeating-linear-gradient(transparent 0 31px, #e9dfca 31px 32px);
  margin: 24px 0 28px;
}
.paper span {
  display: block;
  text-align: right;
  font-size: 13px;
  color: #725737;
}
@keyframes mail-in {
  from {
    transform: translateY(20px) rotate(-23deg) scale(0.85);
    opacity: 0.3;
  }
}
@keyframes sheet-in {
  from {
    transform: translateY(12px);
  }
}
@keyframes card-in {
  from {
    opacity: 0.4;
    transform: translateY(7px);
  }
}
@keyframes tab-in {
  from {
    transform: scaleX(0.25);
  }
}
@keyframes unfold {
  from {
    opacity: 0.25;
    transform: translateY(24px) rotate(1deg) scale(0.96);
  }
}
@media (max-width: 480px) {
  .scene {
    padding: 14px 16px;
    min-height: 112px;
    gap: 3px;
  }
  .illustration {
    margin-right: 0;
    width: 104px;
    transform: scale(0.87);
  }
  .envelope-card {
    padding: 15px;
  }
  .letters {
    gap: 12px;
  }
}
@media (max-width: 359px) {
  .illustration {
    width: 86px;
    transform: scale(0.73);
    transform-origin: left center;
  }
  .scene {
    padding-inline: 12px;
  }
  .envelope-card {
    padding: 13px;
  }
  .envelope-card small {
    font-size: 11px;
  }
}
</style>
