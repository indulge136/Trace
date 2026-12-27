<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Check, ChevronRight, CircleHelp, MapPin, PencilLine, ThumbsUp } from 'lucide-vue-next'
import { api, requestKey } from '@/api/client'
import { useApp } from '@/store'
import type { Topic } from '@/types'
import Avatar from '@/components/Avatar.vue'
import FavoriteButton from '@/components/FavoriteButton.vue'
import Modal from '@/components/Modal.vue'
import ReportButton from '@/components/ReportButton.vue'
import PhotoInput from '@/components/PhotoInput.vue'
import TopicInput from '@/components/TopicInput.vue'
import { type Answer, type Question, timeText, localInput, questionState, update, topicRefs } from './shared'
import Photos from './Photos.vue'

const route = useRoute()
const router = useRouter()
const app = useApp()
const item = ref<Question>()
const url = computed(() => '/questions/' + route.params.id)
const mine = computed(() => !!item.value && item.value.author.id === app.me?.id)
const loadError = ref('')
const busy = ref(false)
const uploading = ref(false)
const showing = ref(false)
const error = ref('')
const type = ref<'question' | 'answer' | 'note' | 'time'>('answer')
const editingAnswer = ref<Answer>()
const body = ref('')
const due = ref('')
const source = ref('')
const observation = ref('')
const photos = ref<string[]>([])
const topics = ref<Topic[]>([])
const title = computed(() => {
  if (type.value === 'answer') return editingAnswer.value ? '修改回答' : '写回答'
  if (type.value === 'time') return item.value?.status !== 'open' ? '重新开放问题' : '修改截止时间'
  return type.value === 'note' ? '追加说明' : '修改问题'
})
let seq = 0
let key = ''
let lastPayload = ''

async function load() {
  const n = ++seq
  loadError.value = ''
  try {
    const data = await api<Question>(url.value)
    if (n === seq) item.value = data
  } catch (e) {
    if (n === seq) {
      item.value = undefined
      loadError.value = (e as Error).message
    }
  }
}
function refresh() {
  if (!showing.value && !busy.value) load()
}
watch(
  [url, () => app.me?.id],
  () => {
    item.value = undefined
    showing.value = false
    load()
  },
  { immediate: true },
)
watch(
  [() => item.value?.id, () => route.hash],
  ([id, hash]) => {
    if (!id || !hash?.startsWith('#answer-')) return
    const answerId = hash.slice('#answer-'.length)
    if (item.value?.answers.some((answer) => answer.id === answerId)) {
      requestAnimationFrame(() =>
        document.getElementById('answer-' + answerId)?.scrollIntoView({ block: 'center' }),
      )
    }
  },
  { flush: 'post' },
)
onMounted(() => window.addEventListener('focus', refresh))
onBeforeUnmount(() => {
  seq++
  window.removeEventListener('focus', refresh)
})

function openEditor(section: typeof type.value, answer?: Answer) {
  if (!app.requireLogin() || !item.value || busy.value) return
  type.value = section
  editingAnswer.value = answer
  const initial = section === 'question' ? item.value : answer
  body.value = initial?.body || ''
  photos.value = initial?.media_ids.slice() || []
  topics.value = item.value.topics.slice()
  due.value = item.value.status === 'expired' ? '' : localInput(item.value.due_at)
  observation.value = answer?.observed_date || ''
  source.value = answer?.source || ''
  error.value = ''
  lastPayload = ''
  uploading.value = false
  showing.value = true
}

async function send() {
  const q = item.value
  if (busy.value || uploading.value || !q || !app.requireLogin()) return
  busy.value = true
  error.value = ''
  try {
    const photoText = { body: body.value.trim(), media_ids: photos.value }
    const answer = { ...photoText, source: source.value || null, observed_date: observation.value || null }
    if (type.value === 'time') {
      await update(url.value + '/status', 'PUT', q.version, {
        status: 'open',
        due_at: due.value ? new Date(due.value).toISOString() : null,
      })
    } else if (type.value === 'question') {
      await update(url.value, 'PATCH', q.version, { ...photoText, topics: topicRefs(topics.value) })
    } else if (editingAnswer.value) {
      await update('/answers/' + editingAnswer.value.id, 'PATCH', editingAnswer.value.version, answer)
    } else {
      const note = type.value === 'note'
      const payload = JSON.stringify(note ? { body: body.value.trim() } : answer)
      if (payload !== lastPayload) {
        lastPayload = payload
        key = requestKey()
      }
      const headers = new Headers({ 'Idempotency-Key': key })
      if (note) headers.set('If-Match', String(q.version))
      await api(url.value + (note ? '/notes' : '/answers'), { method: 'POST', body: payload, headers })
    }
    showing.value = false
    app.toast('已保存', 'success')
    await load()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
async function action(kind: 'helpful' | 'close' | 'delete', answer?: Answer) {
  const q = item.value
  if (!q || !app.requireLogin() || busy.value) return
  const notice =
    kind === 'close'
      ? '结束后将停止接收新回答。现在结束吗？'
      : answer
        ? '删除这条回答？'
        : '删除问题和这组回答？'
  if (kind !== 'helpful' && !(await app.confirm(notice))) return
  busy.value = true
  try {
    if (kind === 'helpful' && answer) {
      await update('/answers/' + answer.id + '/helpful', answer.helpful ? 'DELETE' : 'PUT', answer.version)
    } else if (kind === 'close') {
      await update(url.value + '/status', 'PUT', q.version, { status: 'closed' })
    } else if (kind === 'delete') {
      await update(answer ? '/answers/' + answer.id : url.value, 'DELETE', answer?.version ?? q.version)
      if (!answer) {
        router.replace({ path: '/places/' + q.place.id, query: { tab: 'questions' } })
        return
      }
    }
    await load()
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="page stack question-page">
    <div v-if="loadError" class="empty">
      <p>{{ loadError }}</p>
      <button class="btn" @click="load">重新加载</button>
    </div>
    <div v-else-if="!item" class="empty" role="status">加载问答中…</div>
    <template v-else>
      <header class="page-title">
        <RouterLink
          :to="{ path: '/places/' + item.place.id, query: { tab: 'questions' } }"
          class="row destination"
          ><MapPin :size="18" />{{ item.place.name }}<ChevronRight :size="15"
        /></RouterLink>
        <RouterLink class="btn sm" to="/me/questions">我的问答</RouterLink>
      </header>
      <article class="stack card question-body">
        <div class="row between">
          <RouterLink :to="'/users/' + item.author.id" class="row"
            ><Avatar :user="item.author" :size="36" />
            <div>
              <b>{{ item.author.display_name }}</b>
              <div class="small muted">{{ timeText(item.created_at) }}</div>
            </div></RouterLink
          >
          <div class="row">
            <FavoriteButton kind="question" :id="item.id" /><ReportButton
              v-if="!mine"
              kind="question"
              :id="item.id"
            />
          </div>
        </div>
        <h1>{{ item.body }}</h1>
        <Photos :ids="item.media_ids" />
        <div v-if="item.topics.length" class="row wrap">
          <span class="pill" v-for="topic in item.topics" :key="topic.name">{{ topic.name }}</span>
        </div>
        <div v-for="note in item.notes" :key="note.id" class="note">
          <div class="muted small">补充 · {{ timeText(note.created_at) }}</div>
          <p>{{ note.body }}</p>
        </div>
        <div class="row wrap small muted">
          <span class="pill">{{
            item.status === 'open' && !item.answer_count ? '待回答' : questionState[item.status]
          }}</span>
          <span v-if="item.due_at">截止 {{ timeText(item.due_at) }}</span>
        </div>
        <div v-if="mine" class="row wrap">
          <button v-if="item.can_edit_body" class="btn sm" @click="openEditor('question')">修改问题</button>
          <button class="btn sm" @click="openEditor('note')">追加说明</button>
          <button class="btn sm" @click="openEditor('time')">
            {{ item.status === 'open' ? '修改截止时间' : '重新开放' }}
          </button>
          <button v-if="item.status === 'open'" class="btn sm" :disabled="busy" @click="action('close')">
            结束问题
          </button>
          <button class="btn danger sm" :disabled="busy" @click="action('delete')">删除</button>
        </div>
      </article>
      <header class="between">
        <h2>{{ item.answer_count }} 条回答</h2>
        <button v-if="!mine && item.status === 'open'" class="btn primary" @click="openEditor('answer')">
          <PencilLine :size="17" />写回答
        </button>
      </header>
      <div v-if="!item.answers.length" class="empty card">
        <CircleHelp />
        <p>还没有人回答这个问题</p>
      </div>
      <article
        v-for="answer in item.answers"
        :key="answer.id"
        :id="'answer-' + answer.id"
        class="stack card answer"
        :class="{ targeted: route.hash === '#answer-' + answer.id }"
      >
        <div class="row between">
          <RouterLink :to="'/users/' + answer.author.id" class="row"
            ><Avatar :user="answer.author" :size="34" /><b>{{ answer.author.display_name }}</b></RouterLink
          >
          <span class="small muted">{{ timeText(answer.updated_at) }}</span>
        </div>
        <p>{{ answer.body }}</p>
        <Photos :ids="answer.media_ids" />
        <div class="row wrap small muted">
          <span>{{ answer.source || '用户自述' }}</span
          ><span v-if="answer.observed_date">观察于 {{ answer.observed_date }}</span>
        </div>
        <footer class="row wrap">
          <button
            v-if="mine"
            class="chip"
            :class="{ active: answer.helpful }"
            :aria-pressed="answer.helpful"
            :disabled="busy"
            @click="action('helpful', answer)"
          >
            <ThumbsUp :size="16" />{{ answer.helpful ? '已标为有帮助' : '有帮助' }}
          </button>
          <span v-else-if="answer.helpful" class="pill row"><Check :size="14" />提问者觉得有帮助</span>
          <span class="grow" />
          <template v-if="answer.author.id === app.me?.id">
            <button class="btn sm" @click="openEditor('answer', answer)">编辑</button>
            <button class="btn sm danger" :disabled="busy" @click="action('delete', answer)">删除</button>
          </template>
          <ReportButton v-else kind="answer" :id="answer.id" />
        </footer>
      </article>
    </template>
    <Modal v-model="showing" :title="title">
      <div class="stack">
        <template v-if="type === 'time'">
          <label class="field"
            >截止时间（留空表示不限）<input
              type="datetime-local"
              v-model="due"
              :min="localInput(new Date().toISOString())"
          /></label>
        </template>
        <template v-else>
          <textarea
            v-model="body"
            rows="5"
            maxlength="2000"
            :placeholder="type === 'answer' ? '说说你亲身了解的情况…' : '写下具体内容…'"
            :aria-label="title"
            autofocus
          />
          <PhotoInput v-if="type !== 'note'" v-model="photos" @busy="uploading = $event" />
          <TopicInput v-if="type === 'question'" v-model="topics" />
          <template v-if="type === 'answer'">
            <label class="field"
              >信息来源（选填）<input
                v-model="source"
                maxlength="100"
                list="source-values"
                placeholder="亲自体验、问过店员或其他说明"
            /></label>
            <datalist id="source-values">
              <option>亲自体验</option>
              <option>询问现场人员</option>
            </datalist>
            <label class="field"
              >观察日期（选填）<input
                type="date"
                v-model="observation"
                :max="localInput(new Date().toISOString()).slice(0, 10)"
            /></label>
            <span v-if="editingAnswer?.helpful" class="muted small"
              >修改内容后，原来的「有帮助」标记将由题主重新确认。</span
            >
          </template>
        </template>
        <span v-if="error" class="error" role="alert">{{ error }}</span>
        <button
          class="btn primary"
          :disabled="busy || uploading || (type !== 'time' && !body.trim())"
          @click="send"
        >
          {{ type === 'answer' && !editingAnswer ? '发布回答' : '保存' }}
        </button>
      </div>
    </Modal>
  </section>
</template>

<style scoped>
.question-page {
  overflow-wrap: anywhere;
}
.question-body {
  background: linear-gradient(145deg, #edfaee, white 50%);
}
.question-body h1 {
  font-size: clamp(19px, 4.5vw, 23px);
}
.destination {
  font-weight: 650;
  color: var(--brand);
}
.page-title .btn {
  flex: none;
}
h1,
h2,
p {
  margin: 0;
}
h1,
p {
  white-space: pre-wrap;
  line-height: 1.65;
}
h2 {
  font-size: 18px;
}
.note {
  border-left: 3px solid var(--leaf);
  padding-left: 12px;
}
.note p {
  margin-top: 5px;
  font-size: 15px;
}
.answer p {
  font-size: 16px;
}
.answer.targeted {
  border-color: var(--brand);
  box-shadow: 0 0 0 3px var(--soft);
}
</style>
