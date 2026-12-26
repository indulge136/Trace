<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { Send, Trash2, ImagePlus } from 'lucide-vue-next'
import { api, requestKey, ApiError, mediaUrl } from '@/api/client'
import PhotoInput from '@/components/PhotoInput.vue'
import Modal from '@/components/Modal.vue'
import VoiceReply from './VoiceReply.vue'
import { useApp } from '@/store'
import type { FeedRecord, Page, User } from '@/types'
import Avatar from '@/components/Avatar.vue'
import ReportButton from '@/components/ReportButton.vue'
import { dateTime } from '@/pages/social/common'
interface Comment {
  id: string
  body: string
  author: User
  created_at: string
  can_delete: boolean
  media_ids: string[]
  voice_ms: number | null
}
const props = defineProps<{ record: FeedRecord }>()
const emit = defineEmits<{ count: [value: number]; unavailable: [] }>()
const app = useApp(),
  route = useRoute()
const media = ref<string[]>([])
const voice = ref('')
const photo = ref('')
const attachment = ref(false)
const uploading = ref(false)
const recording = ref(false)
const url = '/records/' + props.record.id + '/comments'
const items = ref<Comment[]>([]),
  cursor = ref<string | null>(null),
  failure = ref(''),
  draft = ref('')
const loading = ref(false),
  pending = ref(false),
  input = ref<HTMLTextAreaElement>(),
  root = ref<HTMLElement>()
let generation = 0,
  key = requestKey()
watch([draft, media, voice], () => (key = requestKey()))
function onError(e: unknown) {
  if (e instanceof ApiError && e.status === 404) {
    items.value = []
    emit('unavailable')
  } else failure.value = (e as Error).message
}
async function load(more = false) {
  const token = ++generation
  loading.value = true
  failure.value = ''
  try {
    const result = await api<Page<Comment> & { total: number }>(
      url + (more && cursor.value ? '?cursor=' + encodeURIComponent(cursor.value) : ''),
    )
    if (generation !== token) return
    const list = more ? [...items.value, ...result.items] : result.items
    items.value = Array.from(new Map(list.map((c) => [c.id, c])).values())
    if (!items.value.some((item) => item.media_ids?.includes(photo.value))) photo.value = ''
    cursor.value = result.next_cursor
    emit('count', result.total)
  } catch (e) {
    if (generation === token) onError(e)
  } finally {
    if (generation === token) loading.value = false
  }
}
async function send() {
  const text = draft.value.trim()
  if (
    (!text && !media.value.length && !voice.value) ||
    uploading.value ||
    recording.value ||
    pending.value ||
    !app.requireLogin()
  )
    return
  pending.value = true
  failure.value = ''
  try {
    await api(url, {
      method: 'POST',
      headers: { 'Idempotency-Key': key },
      body: JSON.stringify({
        body: text,
        media_ids: media.value,
        voice_pcm: voice.value || undefined,
      }),
    })
    draft.value = ''
    media.value = []
    attachment.value = false
    voice.value = ''
    await load()
  } catch (e) {
    onError(e)
  } finally {
    pending.value = false
  }
}
async function remove(item: Comment) {
  if (pending.value || !(await app.confirm('确定删除这条评论吗？'))) return
  pending.value = true
  try {
    await api(url + '/' + item.id, { method: 'DELETE' })
    items.value = items.value.filter((c) => c.id !== item.id)
    emit('count', Math.max(0, props.record.comment_count - 1))
  } catch (e) {
    onError(e)
  } finally {
    pending.value = false
  }
}
function focus(jump = false) {
  input.value?.focus({ preventScroll: true })
  root.value?.scrollIntoView({
    behavior: jump || window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
    block: 'start',
  })
}
defineExpose({ focus })
watch(
  () => [props.record.visibility, props.record.comment_count],
  ([visibility, count], [prev]) => {
    if (visibility !== prev) {
      items.value = []
      load()
    } else if (!pending.value && !loading.value && count !== items.value.length && !cursor.value) load()
  },
)
watch(
  () => route.hash,
  (hash) => {
    if (hash === '#comments') focus()
  },
)
function refresh() {
  if (!pending.value && !loading.value && !cursor.value) load()
}
onMounted(async () => {
  window.addEventListener('focus', refresh)
  await load()
  if (route.hash === '#comments') {
    await nextTick()
    // A full-size single photo may still be growing above a deep-linked thread.
    const photo = root.value?.parentElement?.querySelector<HTMLImageElement>('.gallery.single img')
    if (photo && !photo.complete) await photo.decode().catch(() => {})
    if (route.hash === '#comments') requestAnimationFrame(() => focus(true))
  }
})
onBeforeUnmount(() => {
  generation++
  window.removeEventListener('focus', refresh)
})
</script>
<template>
  <section class="comments card" id="comments" ref="root">
    <h2>
      评论 <span>{{ record.comment_count }}</span>
    </h2>
    <p v-if="record.visibility === 'selected'" class="muted small">每条评论仅足迹作者和评论者可见</p>
    <form v-if="app.me" @submit.prevent="send">
      <div v-if="record.visibility === 'selected' && app.me.id !== record.author.id" class="reply-media">
        <button
          v-if="!media.length"
          type="button"
          class="btn sm"
          :disabled="pending || uploading"
          :aria-expanded="attachment"
          @click="attachment = !attachment"
        >
          <ImagePlus :size="16" />{{ attachment ? '收起照片' : '回照片' }}
        </button>
        <VoiceReply v-model="voice" :disabled="pending" @busy="recording = $event" />
        <fieldset v-if="attachment" :disabled="pending">
          <PhotoInput v-model="media" :max="1" @busy="uploading = $event" />
        </fieldset>
      </div>
      <textarea
        ref="input"
        v-model="draft"
        aria-label="评论内容"
        maxlength="2000"
        placeholder="写下你的评论…"
        :disabled="pending"
        @keydown.ctrl.enter.prevent="send"
      />
      <button
        type="submit"
        class="btn primary"
        :disabled="pending || uploading || recording || (!draft.trim() && !media.length && !voice)"
      >
        <Send :size="16" />发送
      </button>
    </form>
    <button v-else type="button" class="btn sign" @click="app.requireLogin">登录后参与评论</button>
    <div v-if="failure" class="error" role="alert">
      {{ failure }} <button type="button" @click="load()">刷新评论</button>
    </div>
    <p v-if="!loading && !items.length && !failure" class="muted small">还没有评论</p>
    <article class="comment" v-for="item in items" :key="item.id">
      <RouterLink :to="'/users/' + item.author.id" class="author"
        ><Avatar :user="item.author" :size="31" /><b>{{ item.author.display_name }}</b></RouterLink
      >
      <time>{{ dateTime(item.created_at) }}</time>
      <div class="options">
        <ReportButton
          v-if="record.visibility === 'public' && item.author.id !== app.me?.id"
          kind="record_comment"
          :id="item.id"
        />
        <button
          v-if="item.can_delete"
          class="icon-btn"
          type="button"
          aria-label="删除评论"
          :disabled="pending"
          @click="remove(item)"
        >
          <Trash2 :size="15" />
        </button>
      </div>
      <p v-if="item.body">{{ item.body }}</p>
      <div class="media-items" v-if="item.media_ids?.length || item.voice_ms">
        <button type="button" v-for="id in item.media_ids" :key="id" @click="photo = id">
          <img :src="mediaUrl(id, true)" alt="查看照片回应" loading="lazy" />
        </button>
        <audio
          v-if="item.voice_ms"
          :src="'/api/v1' + url + '/' + item.id + '/voice'"
          controls
          preload="none"
          :aria-label="item.author.display_name + '的语音，' + Math.ceil(item.voice_ms / 1000) + '秒'"
        />
      </div>
    </article>
    <Modal :model-value="!!photo" title="回应照片" @update:model-value="photo = ''">
      <img v-if="photo" :src="mediaUrl(photo)" alt="回应照片原图" />
    </Modal>
    <button v-if="cursor" type="button" class="btn more" :disabled="loading || pending" @click="load(true)">
      查看更多评论
    </button>
  </section>
</template>
<style scoped>
.comments {
  scroll-margin-top: 72px;
  margin-top: 16px;
  display: grid;
  gap: 12px;
  grid-template-columns: minmax(0, 1fr);
}
h2 {
  font-size: 18px;
  display: flex;
  align-items: center;
  gap: 8px;
}
h2 span {
  color: var(--brand);
  background: var(--soft);
  padding: 1px 8px;
  border-radius: 20px;
  font-size: 13px;
  font-family: var(--display);
  font-weight: 700;
}
form {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
  align-items: flex-end;
}
.reply-media {
  width: 100%;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.reply-media fieldset {
  margin: 0;
  padding: 0;
  border: 0;
  min-width: 0;
  flex: 1 1 100%;
}
.reply-media .btn {
  min-height: 44px;
}
.media-items {
  width: 100%;
  display: grid;
  gap: 7px;
  grid-template-columns: minmax(0, 1fr);
  padding: 4px 0 0 40px;
}
.media-items button {
  justify-self: start;
  cursor: zoom-in;
}
.media-items img {
  width: 130px;
  max-height: 160px;
  object-fit: cover;
  border-radius: 13px;
}
.media-items audio {
  width: min(280px, 100%);
  height: 40px;
}
form textarea {
  min-height: 44px;
  height: 47px;
  max-height: 230px;
  resize: vertical;
  field-sizing: content;
  flex: 1;
  font-size: 16px;
  background: var(--bg);
}
form textarea:focus {
  background: var(--surface);
}
form:has(.reply-media) textarea {
  height: 82px;
}
form > button {
  min-height: 46px;
  flex-shrink: 0;
}
.comment {
  padding-top: 5px;
  display: flex;
  gap: 1px 10px;
  align-items: center;
  flex-wrap: wrap;
  animation: commentIn 0.19s ease-out;
}
.comment + .comment {
  border-top: 1px solid var(--line);
  padding-top: 11px;
}
.author {
  display: flex;
  align-items: center;
  gap: 9px;
  font-size: 14px;
}
.author:hover {
  color: var(--brand);
}
.options {
  display: flex;
  margin-left: auto;
  color: var(--muted);
}
.comment time {
  font-size: 12px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.comment p {
  width: 100%;
  padding-left: 40px;
  white-space: pre-wrap;
  line-height: 1.7;
  overflow-wrap: anywhere;
}
@keyframes commentIn {
  from {
    opacity: 0;
    transform: translateY(3px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
</style>
