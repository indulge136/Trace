<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, MessageCircle, Pause, PencilLine, Play, RefreshCw, Square, Trash2 } from 'lucide-vue-next'
import { api, requestKey, serverNow } from '@/api/client'
import { useApp } from '@/store'
import Avatar from '@/components/Avatar.vue'
import ContactButton from '@/components/ContactButton.vue'
import ReportButton from '@/components/ReportButton.vue'
import Modal from '@/components/Modal.vue'
import MateCard from './MateCard.vue'
import { shortDate, spanLabel } from './mates'
import type { ListPage, MatePost, Reply } from './mates'

const route = useRoute()
const router = useRouter()
const app = useApp()
const path = '/mates/' + String(route.params.id)
const entry = ref<MatePost>()
const threads = ref<Reply[]>([])
const cursor = ref<string | null>(null)
const loading = ref(false)
const busy = ref(false)
const issue = ref('')
const showEditor = ref(false)
const editorError = ref('')
const comment = ref('')
const topic = ref('')
const editing = ref<Reply>()
const parent = ref<Reply>()
const continuing = computed(() => entry.value?.status === 'open' || entry.value?.status === 'paused')
const starters = computed(() => {
  const post = entry.value
  if (!post?.meal_type) return []
  const options = ['这顿饭可以算我一个吗？']
  if (post.next_overlap)
    options.push(spanLabel(post.next_overlap, app.me?.timezone) + ' 这个时段我有空，方便吗？')
  const styles = post.preferences.map((t) => t.name)
  if (styles.includes('随和不强求聊天') || styles.includes('慢热')) options.push('我也慢热，安静吃饭就挺好。')
  if (styles.includes('长期饭搭子')) options.push('先约一顿试试，合得来再常约？')
  if (styles.includes('刚来到这座城市')) options.push('欢迎来这儿！有想尝试的菜吗？')
  if (styles.includes('各付各的')) options.push('各付各的挺好，店定了吗？')
  if (post.meal_type === '下午茶') options.push('你想喝咖啡还是吃点甜的？')
  options.push(post.node ? '具体在哪里碰面合适？' : '你更方便在哪一片吃？', '有什么想吃的菜吗？')
  return options.slice(0, 3)
})
function useStarter(line: string) {
  const text = comment.value.trim()
  if (!text || starters.value.includes(text)) comment.value = line
  else if (!text.includes(line) && text.length + line.length < 1000) comment.value = text + '\n' + line
}
const editorTitle = computed(() =>
  editing.value
    ? '编辑回应'
    : parent.value
      ? '回复 ' +
        (entry.value?.can_manage ? parent.value.author.display_name : entry.value?.author.display_name)
      : entry.value?.meal_type
        ? '公开回应饭约'
        : '回应搭子帖',
)
let key = requestKey()
let lastPayload = ''
let request = 0

function back() {
  if (history.state?.back) router.back()
  else router.push('/mates')
}
async function load(more = false, focusId = '') {
  const id = ++request
  loading.value = true
  issue.value = ''
  try {
    const [info, replies] = await Promise.all([
      api<MatePost>(path),
      api<ListPage<Reply>>(
        path + '/replies' + (more && cursor.value ? '?cursor=' + encodeURIComponent(cursor.value) : ''),
      ),
    ])
    if (id !== request) return
    const rows = more ? [...threads.value, ...replies.items] : replies.items
    const anchor = focusId || (!more && route.hash.startsWith('#reply-') ? route.hash.slice(7) : '')
    if (anchor && !rows.some((item) => item.id === anchor)) {
      const specific = await api<ListPage<Reply>>(path + '/replies?root_id=' + encodeURIComponent(anchor))
      rows.unshift(...specific.items)
    }
    if (id !== request) return
    const match = history.state?.mealMatch
    if (
      match?.id === info.id &&
      match.version === info.version &&
      info.status === 'open' &&
      Date.parse(match.end_at) > serverNow() &&
      Date.parse(match.start_at) < Date.parse(match.end_at)
    ) {
      info.next_overlap = { start_at: match.start_at, end_at: match.end_at }
    }
    entry.value = info
    threads.value = [...new Map(rows.map((row) => [row.id, row])).values()]
    cursor.value = replies.next_cursor
    if (anchor) {
      await nextTick()
      document.getElementById('reply-' + anchor)?.scrollIntoView({ block: 'center' })
    }
  } catch (e) {
    if (id === request) {
      issue.value = (e as Error).message
      entry.value = undefined
      threads.value = []
    }
  } finally {
    if (id === request) loading.value = false
  }
}
function refresh() {
  if (!showEditor.value && !busy.value && !loading.value) load()
}
function compose(root?: Reply, old?: Reply) {
  if (!app.requireLogin()) return
  parent.value = root
  editing.value = old
  comment.value = old?.body || ''
  topic.value = old?.topic_id || ''
  editorError.value = ''
  lastPayload = ''
  showEditor.value = true
}
async function respond() {
  if (busy.value || !comment.value.trim()) return
  busy.value = true
  editorError.value = ''
  try {
    const old = editing.value
    const payload = JSON.stringify({
      body: comment.value.trim(),
      topic_id: topic.value || null,
      root_id: !old ? parent.value?.id : undefined,
    })
    if (payload !== lastPayload) {
      key = requestKey()
      lastPayload = payload
    }
    const headers: Record<string, string> = { 'Idempotency-Key': key }
    if (old) headers['If-Match'] = String(old.version)
    const saved = await api<Reply>(old ? '/mate-replies/' + old.id : path + '/replies', {
      method: old ? 'PATCH' : 'POST',
      headers,
      body: payload,
    })
    showEditor.value = false
    await load(false, saved.root_id || saved.id)
    app.toast(old ? '回应已更新' : '回应已发布', 'success')
  } catch (e) {
    editorError.value = (e as Error).message
  } finally {
    busy.value = false
  }
}

async function manage(action: 'paused' | 'closed' | 'open' | 'delete', reply?: Reply) {
  if (!entry.value || busy.value) return
  const removing = action === 'delete'
  const prompt = reply
    ? reply.root_id
      ? '删除这条回复？'
      : '删除这条回应及下面的整段讨论？'
    : '删除这条邀请和全部公开讨论？'
  if (removing && !(await app.confirm(prompt))) return
  if (action === 'closed' && !(await app.confirm('结束后将关闭公开回应，之后可以重新开启。'))) return
  busy.value = true
  try {
    await api(reply ? '/mate-replies/' + reply.id : removing ? path : path + '/status', {
      method: removing ? 'DELETE' : 'PUT',
      headers: { 'If-Match': String(reply?.version ?? entry.value.version) },
      body: removing ? undefined : JSON.stringify({ status: action }),
    })
    if (removing && !reply)
      await router.replace(entry.value.meal_type ? '/me/mates' : '/me/mates?collection=legacy')
    else await load()
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    busy.value = false
  }
}
watch(
  () => route.hash,
  () => {
    if (route.path === path) load()
  },
)
onMounted(() => {
  load()
  window.addEventListener('focus', refresh)
})
onBeforeUnmount(() => {
  request++
  window.removeEventListener('focus', refresh)
})
</script>

<template>
  <section class="page stack detail-page">
    <header class="page-title between">
      <button type="button" class="btn sm" @click="back"><ArrowLeft :size="17" />返回</button>
    </header>
    <div v-if="issue" class="card stack">
      <p role="alert" class="error">{{ issue }}</p>
      <button class="btn" @click="load()">重新加载</button>
    </div>
    <p v-else-if="loading && !entry" class="muted" role="status">正在加载…</p>
    <template v-if="entry">
      <MateCard :entry="entry" detail>
        <div v-if="entry.can_manage" class="row wrap tools">
          <RouterLink class="btn sm" :to="path + '/edit'"><PencilLine :size="16" />编辑</RouterLink>
          <button class="btn sm" v-if="entry.status === 'open'" :disabled="busy" @click="manage('paused')">
            <Pause :size="16" />{{ entry.meal_type ? '暂停饭约' : '暂停招募' }}
          </button>
          <button
            class="btn sm"
            v-else-if="entry.status !== 'expired'"
            :disabled="busy"
            @click="manage('open')"
          >
            <Play :size="16" />{{ entry.status === 'paused' ? '恢复' : '重新开启'
            }}{{ entry.meal_type ? '饭约' : '招募' }}
          </button>
          <button class="btn sm" v-if="continuing" :disabled="busy" @click="manage('closed')">
            <Square :size="15" />{{ entry.meal_type ? '结束饭约' : '结束招募' }}
          </button>
          <button class="icon-btn remove" :disabled="busy" aria-label="删除帖子" @click="manage('delete')">
            <Trash2 :size="17" />
          </button>
        </div>
        <div v-else class="between tools wrap">
          <div class="row">
            <ContactButton :meal="!!entry.meal_type" :user="entry.author" :post-id="entry.id" /><ReportButton
              kind="mate"
              :id="entry.id"
            />
          </div>
          <button class="btn primary" v-if="entry.status === 'open' && !entry.my_root_id" @click="compose()">
            <MessageCircle :size="17" />{{ entry.meal_type ? '想一起吃' : '我也想参加' }}
          </button>
        </div>
      </MateCard>
      <div class="between">
        <h2>
          公开回应 <span>{{ entry.responder_count }}</span>
        </h2>
        <button type="button" class="icon-btn" :disabled="loading" aria-label="刷新讨论" @click="load()">
          <RefreshCw :size="17" />
        </button>
      </div>
      <p v-if="!threads.length" class="card empty">
        {{
          entry.status !== 'open'
            ? '暂无回应'
            : entry.can_manage
              ? '还没有回应，有人参与时会收到消息。'
              : '还没有人回应，来聊聊你的想法。'
        }}
      </p>
      <article v-for="root in threads" :key="root.id" :id="'reply-' + root.id" class="card thread">
        <div v-for="line in [root, ...root.replies]" :key="line.id" :class="{ subreply: line.root_id }">
          <div class="between">
            <RouterLink :to="'/users/' + line.author.id" class="row person">
              <Avatar :user="line.author" :size="line.root_id ? 28 : 34" />
              <div>
                <strong>{{ line.author.display_name }}</strong
                ><span v-if="line.author.id === entry.author.id" class="author-tag">楼主</span>
                <div class="muted small">{{ shortDate(line.created_at) }}</div>
              </div>
            </RouterLink>
            <div v-if="line.author.id === app.me?.id" class="row">
              <button class="icon-btn" aria-label="编辑回应" @click="compose(undefined, line)">
                <PencilLine :size="16" />
              </button>
              <button class="icon-btn" aria-label="删除回应" @click="manage('delete', line)">
                <Trash2 :size="16" />
              </button>
            </div>
            <div v-else class="row">
              <ContactButton
                :meal="!!entry.meal_type"
                v-if="!line.root_id && entry.can_manage"
                :user="line.author"
                :post-id="entry.id"
              />
              <ReportButton kind="mate_reply" :id="line.id" />
            </div>
          </div>
          <p class="message">
            <span v-if="line.topic_label" class="topic"># {{ line.topic_label }}</span
            >{{ line.body }}
          </p>
        </div>
        <button
          v-if="continuing && (entry.can_manage || root.author.id === app.me?.id)"
          class="btn sm continue"
          @click="compose(root)"
        >
          <MessageCircle :size="15" />{{ entry.can_manage ? '回复 ' + root.author.display_name : '继续讨论' }}
        </button>
      </article>
      <button v-if="cursor" class="btn" :disabled="loading" @click="load(true)">更多回应</button>
      <Modal v-model="showEditor" :title="editorTitle">
        <form @submit.prevent="respond" class="stack">
          <p v-if="parent" class="excerpt">{{ parent.body }}</p>
          <div v-if="entry.topics.length" class="row wrap">
            <button
              type="button"
              v-for="t in entry.topics"
              :key="t.id"
              class="chip"
              :class="{ active: topic === t.id }"
              @click="topic = topic === t.id ? '' : t.id || ''"
            >
              # {{ t.name }}
            </button>
          </div>
          <div
            v-if="entry.meal_type && !editing && !parent"
            class="starters"
            role="group"
            aria-label="选一句开场白"
          >
            <button
              type="button"
              v-for="line in starters"
              :key="line"
              :class="{ chosen: comment.includes(line) }"
              @click="useStarter(line)"
            >
              <MessageCircle :size="15" />{{ line }}
            </button>
          </div>
          <textarea
            v-model="comment"
            rows="4"
            placeholder="说说你的想法、方便的时间…"
            aria-label="公开回应内容"
            required
            maxlength="1000"
          />
          <p v-if="editorError" role="alert" class="error">{{ editorError }}</p>
          <button class="btn primary" :disabled="busy || !comment.trim()">
            {{ editing ? '保存修改' : '发布公开回应' }}
          </button>
        </form>
      </Modal>
    </template>
  </section>
</template>

<style scoped>
@media (max-width: 899px) {
  .page-title {
    display: none;
  }
}
.detail-page {
  max-width: 750px;
  align-content: start;
}
.tools {
  border-top: 1px dashed var(--line);
  padding-top: 16px;
  margin-top: 18px;
  gap: 9px;
}
.starters {
  display: grid;
  gap: 7px;
}
.starters button {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 43px;
  text-align: left;
  border-radius: 14px 14px 14px 4px;
  padding: 8px 12px;
  font-size: 14px;
  line-height: 1.5;
  background: #fff8e5;
  color: #674111;
  transition:
    background 0.16s,
    transform 0.16s;
}
.starters button svg {
  flex: none;
  opacity: 0.78;
}
.starters button:hover,
.starters .chosen {
  background: var(--soft);
  color: var(--brand-strong);
}
.starters button:active {
  transform: translateX(3px);
}
@media (max-width: 359px) {
  .tools.between > .row {
    gap: 2px;
  }
  .tools.between > .btn {
    padding-inline: 10px;
    gap: 4px;
  }
}
.remove {
  color: var(--danger);
  margin-left: auto;
}
h2 {
  margin: 8px 0 0;
  font-size: 19px;
}
h2 span {
  display: inline-block;
  font-size: 14px;
  line-height: 24px;
  min-width: 24px;
  text-align: center;
  margin-left: 4px;
  padding-inline: 6px;
  color: var(--brand-strong);
  background: var(--soft);
  border-radius: 99px;
  vertical-align: 2px;
}
.person {
  color: inherit;
  text-decoration: none;
  font-size: 14px;
  overflow-wrap: anywhere;
}
.person:hover,
.topic,
.author-tag {
  color: var(--brand);
}
.person .small {
  font-size: 12px;
}
.thread {
  overflow-wrap: anywhere;
}
.author-tag {
  margin-left: 8px;
  font-size: 12px;
  padding: 2px 7px;
  background: var(--soft);
  border-radius: 99px;
}
.topic {
  margin-right: 8px;
}
.message {
  line-height: 1.7;
  margin: 11px 0 3px;
  white-space: pre-wrap;
}
.subreply,
.excerpt {
  border-radius: 4px 16px 16px;
  margin-left: clamp(10px, 5vw, 44px);
  background: var(--bg);
  padding: 12px 15px;
  margin-top: 12px;
  font-size: 14px;
}
.excerpt {
  margin-left: 0;
  border-left: 3px solid var(--leaf);
}
.continue {
  margin-top: 14px;
}
.thread:target {
  border-color: var(--brand);
  box-shadow: 0 0 0 3px var(--soft);
}
</style>
