<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { Camera, Check, Images, MapPin, RefreshCw, Send, X } from 'lucide-vue-next'
import { api, mediaUrl, requestKey, upload } from '@/api/client'
import Modal from '@/components/Modal.vue'
import type { FeedRecord, Page } from '@/types'
import { useAtlas, type Duet } from './state'

const props = defineProps<{ reply?: Duet; initial: string }>()
const emit = defineEmits<{ close: []; submitted: [id: string] }>()
const a = useAtlas()
const prompts = [
  '拍下你那边的天空',
  '想分给你一半的好吃的',
  '路上遇到的小动物',
  '此刻窗外是什么样子',
  '今天最喜欢的颜色',
  '桌上用了最久的东西',
  '在地上找一颗心',
  '拍一个会让对方笑的东西',
  '今晚最后亮着的灯',
]
const group = ref(0)
const topic = ref(props.reply?.prompt || props.initial)
const caption = ref('')
const camera = ref<HTMLInputElement>()
const picker = ref<HTMLInputElement>()
const source = ref<File>()
const preview = ref('')
const existing = ref('')
const recent = ref<string[]>([])
const cursor = ref<string | null>()
const viewing = ref(false)
const loading = ref(false)
const sending = ref(false)
const issue = ref('')
const submitting = computed(() => sending.value || a.busy)
const ready = computed(() => topic.value.trim() && preview.value && !submitting.value)
let key = requestKey()
let photoId = ''
let live = true

function choose(photo?: File | string) {
  if (source.value) URL.revokeObjectURL(preview.value)
  key = requestKey()
  photoId = ''
  source.value = photo instanceof File ? photo : undefined
  existing.value = typeof photo === 'string' ? photo : ''
  preview.value = source.value
    ? URL.createObjectURL(source.value)
    : existing.value
      ? mediaUrl(existing.value, true)
      : ''
  issue.value = ''
  if (photo) viewing.value = false
}
function picked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (file.size > 12 * 1024 * 1024) {
    issue.value = '请选择 12 MB 以内的照片'
    return
  }
  choose(file)
}
async function readMore() {
  if (loading.value || cursor.value === null) return
  loading.value = true
  issue.value = ''
  try {
    const query = new URLSearchParams({ scope: 'mine', limit: '40' })
    if (cursor.value) query.set('cursor', cursor.value)
    const page = await api<Page<FeedRecord>>('/records?' + query)
    recent.value = [...new Set([...recent.value, ...page.items.flatMap((r) => r.media_ids)])]
    cursor.value = page.next_cursor || null
  } catch (error) {
    issue.value = (error as Error).message
  } finally {
    loading.value = false
  }
}
function toggleGallery() {
  viewing.value = !viewing.value
  if (viewing.value && !recent.value.length) readMore()
}
async function fileToUpload() {
  if (source.value) return source.value
  // A new attachment keeps the footprint's original audience independent of this page.
  const response = await fetch(mediaUrl(existing.value), { cache: 'no-store' })
  if (!response.ok) throw new Error('这张照片已不可用，请重新选择')
  return new File([await response.blob()], 'photo.webp', { type: 'image/webp' })
}
async function submit() {
  if (!ready.value) return
  sending.value = true
  issue.value = ''
  a.error = ''
  const root = a.root
  try {
    if (!photoId) {
      const file = await fileToUpload()
      if (!live || root !== a.root || a.uid !== a.app.me?.id) return
      photoId = await upload(file, key)
    }
    if (!live || root !== a.root) return
    const fields = { photo: photoId, caption: caption.value.trim() }
    const reply = props.reply
    const target = root + '/duets'
    const done = (id: string) => {
      if (live) emit('submitted', id)
    }
    if (reply) await a.send(target + '/' + reply.id, fields, 'PUT', reply.version, done)
    else await a.send(target, { prompt: topic.value.trim(), ...fields }, 'POST', undefined, done)
    issue.value = a.error
  } catch (error) {
    issue.value = (error as Error).message
  } finally {
    sending.value = false
  }
}
onBeforeUnmount(() => {
  live = false
  if (source.value) URL.revokeObjectURL(preview.value)
})
</script>

<template>
  <Modal
    :model-value="true"
    :title="reply ? '交出我的照片' : '发起同题一拍'"
    @update:model-value="!submitting && emit('close')"
  >
    <form id="duet-contribution" class="prompt-form" @submit.prevent="submit">
      <fieldset :disabled="submitting">
        <div v-if="reply" class="fixed-topic">
          <small>{{ a.member?.partner.display_name }} 出的题</small>
          <h3>{{ reply.prompt }}</h3>
        </div>
        <div v-else class="prompt">
          <div class="between">
            <label for="photo-prompt">想和 {{ a.member?.partner.display_name }} 一起拍什么？</label>
            <button type="button" class="new-set" @click="group = (group + 1) % (prompts.length / 3)">
              <RefreshCw :size="14" />换一组
            </button>
          </div>
          <input
            id="photo-prompt"
            v-model="topic"
            maxlength="36"
            placeholder="自己出题，或选下面的灵感"
            required
          />
          <div class="row wrap ideas">
            <button
              type="button"
              v-for="idea in prompts.slice(group * 3, group * 3 + 3)"
              :key="idea"
              class="chip"
              :aria-pressed="topic === idea"
              @click="topic = idea"
            >
              {{ idea }}
            </button>
          </div>
        </div>
        <input
          type="file"
          hidden
          ref="camera"
          accept="image/jpeg,image/webp,image/png"
          capture="environment"
          aria-label="相机拍摄"
          @change="picked"
        />
        <input
          type="file"
          hidden
          ref="picker"
          accept="image/jpeg,image/webp,image/png"
          aria-label="选择一张照片"
          @change="picked"
        />
        <div v-if="preview" class="selected-photo">
          <img :src="preview" alt="本次提交的照片" />
          <button class="icon-btn" type="button" aria-label="重新选照片" @click="choose()">
            <X :size="18" />
          </button>
        </div>
        <div v-else class="photo-choices">
          <button type="button" @click="camera?.click()"><Camera />拍一张</button>
          <button type="button" @click="picker?.click()"><Images />从相册选</button>
          <button type="button" :aria-expanded="viewing" @click="toggleGallery"><MapPin />从足迹选</button>
        </div>
        <section v-if="viewing" class="shelf">
          <div class="images" v-if="recent.length">
            <button
              v-for="(id, i) in recent"
              :key="id"
              type="button"
              @click="choose(id)"
              :aria-label="'选第 ' + (i + 1) + ' 张足迹照片'"
            >
              <img :src="mediaUrl(id, true)" alt="" loading="lazy" />
            </button>
          </div>
          <small v-if="loading" role="status">正在找照片…</small>
          <button v-else-if="cursor" type="button" class="btn sm" @click="readMore">更早的照片</button>
          <small v-else-if="!recent.length && !issue">还没有带照片的足迹，可以从相册选一张。</small>
        </section>
        <label class="field"
          >照片背后的小事 <input v-model="caption" maxlength="48" placeholder="写给对方一句话，选填"
        /></label>
      </fieldset>
      <div class="hint">
        <Check :size="16" /><span
          >只共享这张照片的副本和新配文。{{
            reply ? '提交后，你们都能查看和保存拼图。' : '对方先看到题目，交出照片后两人才能看拼图。'
          }}</span
        >
      </div>
      <p v-if="issue" class="error" role="alert">{{ issue }}</p>
    </form>
    <template #footer>
      <button type="submit" form="duet-contribution" class="btn primary send" :disabled="!ready">
        <Send :size="17" />{{ submitting ? '正在提交…' : reply ? '提交并揭晓' : '封好照片，发给对方' }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.prompt-form,
fieldset,
.prompt {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
  min-width: 0;
}
fieldset {
  margin: 0;
  padding: 0;
  border: 0;
}
.prompt {
  gap: 9px;
}
label {
  font-weight: 680;
  overflow-wrap: anywhere;
}
.new-set {
  color: var(--brand);
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 5px;
  min-height: 36px;
  white-space: nowrap;
  flex: none;
}
.ideas {
  gap: 5px;
}
.ideas .chip {
  font-size: 12px;
  min-height: 36px;
  border-color: var(--line);
  padding: 4px 10px;
}
.ideas .chip[aria-pressed='true'] {
  background: var(--soft);
  border-color: var(--leaf);
  color: var(--brand-strong);
}
.fixed-topic {
  background: linear-gradient(110deg, #fff0c1, #fffaf0);
  padding: 15px 16px;
  color: #654116;
  border-radius: 18px;
  overflow-wrap: anywhere;
}
.fixed-topic h3 {
  font-size: 19px;
  margin-top: 5px;
}
.photo-choices {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 7px;
}
.photo-choices button {
  min-height: 92px;
  display: grid;
  gap: 8px;
  justify-items: center;
  align-content: center;
  font-size: 13px;
  font-weight: 700;
  border: 1px dashed #add9b8;
  border-radius: 17px;
  color: var(--brand-strong);
  background: #f1faf3;
}
.photo-choices button:nth-child(2) {
  background: #fff9ec;
  border-color: #f0d79d;
  color: #865318;
}
.photo-choices button[aria-expanded='true'] {
  color: white;
  background: var(--brand);
}
.photo-choices svg {
  width: 25px;
  height: 25px;
}
.selected-photo {
  display: grid;
  place-items: center;
  background: var(--bg);
  border-radius: 18px;
  position: relative;
  overflow: hidden;
}
.selected-photo img {
  width: 100%;
  height: clamp(140px, 25vh, 250px);
  object-fit: contain;
}
.selected-photo button {
  position: absolute;
  right: 9px;
  top: 9px;
  background: #ffffffee;
}
.shelf {
  display: grid;
  gap: 10px;
  max-height: clamp(136px, 30vh, 260px);
  overflow-y: auto;
  overscroll-behavior: contain;
}
.images {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 5px;
}
.images button {
  padding: 0;
  border-radius: 10px;
  aspect-ratio: 1;
  overflow: hidden;
}
.images img {
  object-fit: cover;
  width: 100%;
  height: 100%;
}
.hint {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.55;
}
.hint svg {
  flex: none;
  color: var(--brand);
  margin-top: 2px;
}
.send {
  width: 100%;
  min-height: 46px;
}
</style>
