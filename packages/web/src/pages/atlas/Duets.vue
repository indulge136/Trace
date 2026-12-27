<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Camera, Heart, Images, LockKeyhole, Plus, Undo2 } from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import { localInput } from '@/time'
import Avatar from '@/components/Avatar.vue'
import DuetComposer from './DuetComposer.vue'
import DuetPrint from './DuetPrint.vue'
import { useAtlas, type Duet } from './state'

const a = useAtlas()
const route = useRoute()
const composing = ref(false)
const initial = ref('')
const answering = ref('')
const preview = ref('')
const pages = computed(() => a.state.duets ?? [])
const finished = computed(() => pages.value.filter((page) => page.completed_at && page.frames.length === 2))
const pending = computed(() =>
  pages.value
    .filter((page) => !page.completed_at)
    .sort((x, y) => Number(x.sender_id === a.uid) - Number(y.sender_id === a.uid)),
)
const reply = computed(() => pages.value.find((page) => page.id === answering.value))
const print = computed(() => finished.value.find((page) => page.id === preview.value))
const series = computed(() =>
  finished.value
    .filter((page) => page.prompt === print.value?.prompt)
    .sort((x, y) => Date.parse(x.completed_at!) - Date.parse(y.completed_at!)),
)
const inProgress = computed(() => pending.value.find((page) => page.prompt === print.value?.prompt))
const author = (id: string) => (id === a.uid ? a.app.me! : a.member!.partner)
const day = (at: string) => localInput(at, a.app.me?.timezone).slice(0, 10).replaceAll('-', '.')

function open(page?: Duet, topic = '') {
  a.error = ''
  initial.value = topic
  answering.value = page?.id || ''
  composing.value = true
}
function repeat() {
  const invitation = inProgress.value
  if (!print.value || invitation?.sender_id === a.uid) return
  const topic = print.value.prompt
  preview.value = ''
  open(invitation, topic)
}
function submitted(id: string) {
  composing.value = false
  answering.value = ''
  if (finished.value.some((page) => page.id === id)) preview.value = id
  else a.app.toast('照片已封好，等对方回应')
}
// The shared snapshot can finish refreshing before the original save resolves,
// including when the same person answered from another device.
watch(
  () => reply.value?.completed_at,
  (ready) => {
    if (ready && composing.value && answering.value) submitted(answering.value)
  },
)
async function withdraw(page: Duet) {
  const incoming = !page.completed_at && page.sender_id !== a.uid
  const question = incoming
    ? '这次跳过这个题目？对方的照片会退回自己的投稿。'
    : '撤回后双方都看不到这一页。各自的照片可在管理地图册里的「我的投稿」取回。'
  const path = a.root + '/duets/' + page.id
  if (await a.app.confirm(question)) await a.send(path, undefined, 'DELETE', page.version)
}
watch(
  () => pages.value.find((page) => page.id === route.query.duet)?.id,
  (target) => {
    if (!target) return
    if (finished.value.some((page) => page.id === target)) preview.value = target
    else
      requestAnimationFrame(() =>
        document.getElementById('duet-' + target)?.scrollIntoView({ block: 'nearest' }),
      )
  },
  { immediate: true, flush: 'post' },
)
</script>

<template>
  <div class="duets" v-if="a.member">
    <div class="duet-heading">
      <div>
        <h2>一人一张，拼在一起</h2>
        <p>各自拍照，交齐后一起揭晓。</p>
      </div>
      <button class="btn primary" :disabled="a.busy" @click="open()"><Plus :size="17" />发起同题</button>
    </div>
    <section v-if="pending.length" aria-label="进行中的同题" class="requests">
      <article
        v-for="page in pending"
        :key="page.id"
        :id="'duet-' + page.id"
        class="envelope"
        :class="{ outgoing: page.sender_id === a.uid }"
      >
        <div class="question">
          <div class="from">
            <Avatar :user="author(page.sender_id)" :size="24" /><span>{{
              page.sender_id === a.uid ? '我出的题' : author(page.sender_id).display_name + ' 邀你一起拍'
            }}</span>
          </div>
          <h3>{{ page.prompt }}</h3>
          <div class="answers" v-if="page.sender_id !== a.uid">
            <button class="btn primary sm" :disabled="a.busy" @click="open(page)">
              <Camera :size="16" />交一张照片
            </button>
            <button class="quiet" :disabled="a.busy" @click="withdraw(page)">这次不拍</button>
          </div>
          <div class="answers" v-else>
            <span>等对方拍完</span>
            <button class="quiet" :disabled="a.busy" @click="withdraw(page)">
              <Undo2 :size="14" />撤回照片
            </button>
          </div>
        </div>
        <div class="sealed" aria-hidden="true">
          <div class="paper-back"><Heart :size="21" fill="currentColor" /></div>
          <div class="paper-front">
            <img v-if="page.frames[0]" :src="mediaUrl(page.frames[0].photo, true)" alt="" />
            <div v-else><LockKeyhole :size="23" /></div>
          </div>
        </div>
      </article>
    </section>
    <div v-else-if="!finished.length" class="blank-card">
      <div class="sealed" aria-hidden="true">
        <div class="paper-back"><Heart fill="currentColor" /></div>
        <div class="paper-front">
          <div><Camera /></div>
        </div>
      </div>
      <h3>拍下你那边的天空</h3>
      <p>试试用同一个题目，看看 {{ a.member.partner.display_name }} 那边的日常。</p>
      <button class="btn" @click="open(undefined, '拍下你那边的天空')">从这道题开始</button>
    </div>
    <div v-if="finished.length" class="collection">
      <h3>
        一起拍过 <span>{{ finished.length }}</span>
      </h3>
      <article v-for="page in finished" :key="page.id" class="spread-page">
        <div class="topic">
          <h3>{{ page.prompt }}</h3>
          <time>{{ day(page.completed_at!) }}</time>
        </div>
        <button class="art" :aria-label="'查看拼图 · ' + page.prompt" @click="preview = page.id">
          <span class="frame" v-for="frame in page.frames" :key="frame.photo">
            <img
              :src="mediaUrl(frame.photo, true)"
              :alt="author(frame.author_id).display_name + ' 的照片'"
              loading="lazy"
            />
            <strong>{{ author(frame.author_id).display_name }}</strong>
            <span v-if="frame.caption">{{ frame.caption }}</span>
          </span>
          <span class="sticker"><Heart :size="17" fill="currentColor" /></span>
        </button>
        <div class="page-actions">
          <button class="quiet" :disabled="a.busy" @click="withdraw(page)">
            <Undo2 :size="15" />撤回照片
          </button>
          <button class="view" @click="preview = page.id"><Images :size="16" />查看拼图</button>
        </div>
      </article>
    </div>
    <DuetComposer
      v-if="composing && (!answering || reply)"
      :reply="reply"
      :initial="initial"
      @close="composing = false"
      @submitted="submitted"
    />
    <DuetPrint
      v-if="print"
      :page="print"
      :series="series"
      :pending="inProgress"
      @select="preview = $event"
      @repeat="repeat"
      @close="preview = ''"
    />
  </div>
</template>
<style scoped>
.duets {
  display: grid;
  gap: 19px;
  max-width: 1040px;
  width: 100%;
  margin-inline: auto;
}
.duet-heading,
.topic,
.page-actions,
.answers,
.from,
.quiet,
.view {
  display: flex;
  align-items: center;
  gap: 8px;
}
.duet-heading,
.topic,
.page-actions {
  justify-content: space-between;
}
.duet-heading h2 {
  font-size: clamp(18px, 3vw, 23px);
  letter-spacing: -0.02em;
  margin: 0;
}
.duet-heading p,
.blank-card p {
  font-size: 13px;
  color: var(--muted);
  margin: 5px 0 0;
}
.duet-heading .btn {
  flex: none;
}
.requests,
.collection {
  display: grid;
  gap: 14px;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 350px), 1fr));
}
.collection > h3 {
  grid-column: 1/-1;
  font-size: 17px;
  margin: 2px 0 -3px;
}
.collection > h3 span {
  font-size: 13px;
  color: var(--brand);
  background: var(--soft);
  padding: 3px 9px;
  border-radius: 16px;
  margin-left: 3px;
}
.envelope,
.blank-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: clamp(16px, 3vw, 25px);
  border-radius: 24px;
  overflow: hidden;
  position: relative;
  background:
    radial-gradient(circle at 88% 34%, #fff9e1 0 15%, transparent 15.4%),
    linear-gradient(114deg, #fff9e6, #ffe6a5);
  border: 1px solid #f4deb0;
}
.envelope.outgoing {
  background: linear-gradient(118deg, #f3faf0, #d4efd8);
  border-color: #c7e9ce;
}
.question {
  display: grid;
  gap: 10px;
  min-width: 0;
  position: relative;
  z-index: 1;
}
.from {
  font-weight: 650;
  font-size: 13px;
  color: #735528;
}
.from span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.question h3 {
  margin: 0;
  font-size: clamp(18px, 3.8vw, 23px);
  line-height: 1.4;
  letter-spacing: -0.02em;
}
.sealed {
  position: relative;
  flex: none;
  width: clamp(90px, 24vw, 146px);
  aspect-ratio: 1;
  margin-right: 8px;
  isolation: isolate;
}
.sealed > div {
  position: absolute;
  display: grid;
  place-items: center;
  border-radius: 9px;
  width: 70%;
  aspect-ratio: 0.88;
  border: 5px solid white;
  box-shadow: 0 5px 13px #65411b1e;
}
.paper-back {
  left: 1%;
  top: 4%;
  background: #fbcb57;
  transform: rotate(-14deg);
  color: white;
}
.paper-back svg {
  margin-right: 38%;
}
.paper-front {
  right: 0;
  bottom: 4%;
  background: white;
  padding-bottom: 8%;
  transform: rotate(11deg);
  animation: unfold 0.44s ease-out;
}
.paper-front div,
.paper-front img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  border-radius: 5px;
}
.paper-front div {
  display: grid;
  place-items: center;
  color: white;
  background: repeating-linear-gradient(135deg, #5b9d6f 0 6px, #4c9063 6px 10px);
}
.answers {
  flex-wrap: wrap;
  gap: 2px 10px;
  font-size: 13px;
  color: var(--brand-strong);
}
.answers .btn {
  min-height: 40px;
  white-space: nowrap;
  padding-inline: 13px;
}
.quiet,
.view {
  min-height: 40px;
  font-weight: 600;
  font-size: 13px;
  color: var(--muted);
  gap: 5px;
}
.envelope .quiet {
  color: #705320;
}
.view {
  color: var(--brand);
  font-weight: 700;
}
.blank-card {
  flex-direction: column;
  text-align: center;
  justify-content: center;
  padding: 28px 20px;
  gap: 13px;
}
.blank-card p,
.blank-card h3 {
  margin: 0;
}
.spread-page {
  background: #fffefa;
  border-radius: 22px;
  border: 1px solid #e6e5d7;
  box-shadow: 0 4px 15px #2d3b2210;
  min-width: 0;
  padding: 16px 16px 6px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.topic {
  align-items: baseline;
}
.topic h3 {
  font-size: 17px;
  line-height: 1.45;
  margin: 0;
}
.topic time {
  font-size: 12px;
  color: var(--muted);
  white-space: nowrap;
}
.art {
  position: relative;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
  text-align: left;
  gap: 8px;
  width: 100%;
  padding: 0;
  border-radius: 13px;
  line-height: 1.55;
}
.frame {
  min-width: 0;
  display: grid;
  gap: 4px;
  align-content: start;
}
.frame img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  border-radius: 12px;
  background: var(--bg);
  margin-bottom: 5px;
}
.frame strong {
  color: var(--brand-strong);
  font-size: 14px;
}
.frame span {
  font-size: 13px;
  color: #415047;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
.sticker {
  position: absolute;
  left: 50%;
  top: 0;
  margin-top: calc(25% - 2px);
  transform: translate(-50%, -50%) rotate(-9deg);
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--sun);
  color: var(--brand-strong);
  display: grid;
  place-items: center;
  box-shadow: 0 2px 7px #18382620;
  transition: transform 0.25s ease-out;
}
.art:hover .sticker {
  transform: translate(-50%, -50%) rotate(6deg) scale(1.1);
}
.page-actions {
  margin-top: auto;
  border-top: 1px dashed #dce3d4;
  padding-top: 3px;
}
@keyframes unfold {
  from {
    opacity: 0.6;
    transform: translate(-8px, -2px) rotate(-3deg);
  }
}
@media (max-width: 480px) {
  .duet-heading .btn {
    min-height: 41px;
    font-size: 13px;
    padding: 7px 12px;
  }
  .duet-heading p {
    max-width: 230px;
  }
  .sealed {
    margin-right: 4px;
  }
  .envelope {
    gap: 6px;
  }
  .answers .btn {
    font-size: 13px;
    padding: 6px 11px;
  }
  .spread-page {
    padding-inline: 13px;
  }
}
@media (max-width: 360px) {
  .sealed {
    width: 68px;
    margin-right: 0;
  }
  .envelope {
    padding: 13px;
  }
  .answers {
    gap: 4px;
  }
  .duet-heading p {
    font-size: 12px;
  }
  .topic {
    flex-wrap: wrap;
  }
  .question {
    gap: 8px;
  }
  .from {
    font-size: 12px;
  }
  .duet-heading .btn {
    padding-inline: 9px;
  }
}
</style>
