<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ArrowLeft, ListFilter, Plus, Trash2 } from 'lucide-vue-next'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import type { Topic } from '@/types'
import Modal from '@/components/Modal.vue'
import TopicInput from '@/components/TopicInput.vue'
import type { MateTemplate, ListPage, Mode } from './mates'
import { modeLabel, topicInput } from './mates'

interface Item extends Topic {
  id: string
  aliases: string[]
  rank: number
  status: 'active' | 'disabled'
  version: number
}
const q = ref('')
const items = ref<Item[]>([])
const templates = ref<MateTemplate[]>([])
const more = ref<string | null>(null)
const adding = ref(false)
const editing = ref(false)
const current = ref<Item>()
const merging = ref(false)
const mergeTo = ref<Topic[]>([])
const aliases = ref('')
const label = ref('')
const tab = ref<'directory' | 'templates'>('directory')
const templateBody = ref('')
const templateMode = ref<Mode>('either')
const topics = ref<Topic[]>([])
const preferences = ref<Topic[]>([])
const app = useApp()
const busy = ref(false)
const error = ref('')
const loadError = ref('')

async function refresh(append = false) {
  if (app.me?.role !== 'admin') return
  loadError.value = ''
  try {
    const cursor = append ? more.value : null
    const [data, all] = await Promise.all([
      api<ListPage<Item>>(
        '/admin/topics?q=' +
          encodeURIComponent(q.value) +
          (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''),
      ),
      api<ListPage<MateTemplate>>('/mate-templates'),
    ])
    items.value = append ? [...items.value, ...data.items] : data.items
    more.value = data.next_cursor
    templates.value = all.items
  } catch (e) {
    loadError.value = (e as Error).message
  }
}
function beginAdd() {
  label.value = ''
  templateBody.value = ''
  topics.value = []
  preferences.value = []
  templateMode.value = 'either'
  error.value = ''
  adding.value = true
}
function beginEdit(item: Item) {
  current.value = { ...item }
  aliases.value = item.aliases.join('、')
  mergeTo.value = []
  merging.value = false
  error.value = ''
  editing.value = true
}
async function save() {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    if (adding.value) {
      if (tab.value === 'directory') await post('/admin/topics', { name: label.value.trim() })
      else
        await post('/admin/mate-templates', {
          name: label.value.trim(),
          body: templateBody.value,
          mode: templateMode.value,
          topics: topicInput(topics.value),
          preferences: topicInput(preferences.value),
        })
      q.value = ''
    } else if (current.value) {
      const item = current.value
      if (merging.value) {
        if (!mergeTo.value[0]?.id) throw new Error('请从搜索结果选择已有主题')
        await post('/admin/topics/merge', { source_id: item.id, target_id: mergeTo.value[0].id })
      } else {
        const path = '/admin/topics/' + item.id
        const names = aliases.value
          .split(/[,，、\n]/)
          .map((s) => s.trim())
          .filter(Boolean)
        await api(path, {
          method: 'PATCH',
          headers: { 'If-Match': String(item.version) },
          body: JSON.stringify({ rank: item.rank, status: item.status, aliases: names }),
        })
      }
    }
    editing.value = false
    adding.value = false
    await refresh()
    app.toast('目录已更新', 'success')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
async function removeTemplate(id: string) {
  if (!(await app.confirm('删除这个发帖模板？'))) return
  try {
    await api('/admin/mate-templates/' + id, { method: 'DELETE' })
    await refresh()
  } catch (e) {
    app.toast((e as Error).message, 'error')
  }
}
onMounted(() => refresh())
</script>

<template>
  <section v-if="app.me?.role === 'admin'" class="page stack topic-admin">
    <header class="page-title between">
      <div class="row">
        <RouterLink to="/admin" class="icon-btn" aria-label="回到管理页"><ArrowLeft :size="19" /></RouterLink>
        <h1>主题目录</h1>
      </div>
      <button class="btn primary" @click="beginAdd">
        <Plus :size="17" />新增{{ tab === 'directory' ? '主题' : '模板' }}
      </button>
    </header>
    <div class="tabs">
      <button :class="{ active: tab === 'directory' }" @click="tab = 'directory'">主题和别名</button
      ><button :class="{ active: tab === 'templates' }" @click="tab = 'templates'">发帖模板</button>
    </div>
    <p v-if="loadError" class="error">{{ loadError }}</p>
    <template v-if="tab === 'directory'">
      <form class="row" @submit.prevent="refresh()">
        <input v-model="q" aria-label="搜索主题" placeholder="输入名称或别名" class="grow" /><button
          class="btn"
        >
          <ListFilter :size="16" />搜索
        </button>
      </form>
      <div class="card list">
        <div v-if="!items.length" class="empty">暂无符合条件的主题</div>
        <div class="between line" v-for="item in items" :key="item.id">
          <div>
            <strong>{{ item.name }}</strong>
            <span v-if="item.status === 'disabled'" class="small muted">已停用</span>
            <p v-if="item.aliases.length" class="muted small">{{ item.aliases.join('、') }}</p>
          </div>
          <button class="btn sm" @click="beginEdit(item)">管理</button>
        </div>
      </div>
      <button v-if="more" class="btn" @click="refresh(true)">加载更多</button>
    </template>
    <template v-else>
      <p class="card empty" v-if="!templates.length">还没有发帖模板</p>
      <div v-for="item in templates" class="card between" :key="item.id">
        <div>
          <strong>{{ item.name }}</strong> · {{ modeLabel[item.mode] }}
          <p class="muted">{{ item.body }}</p>
        </div>
        <button class="icon-btn" aria-label="删除模板" @click="removeTemplate(item.id)">
          <Trash2 :size="16" />
        </button>
      </div>
    </template>
    <Modal v-model="adding" :title="tab === 'directory' ? '新增主题' : '新增发帖模板'">
      <form class="stack" @submit.prevent="save">
        <label class="field">名称<input v-model.trim="label" maxlength="60" required /></label>
        <template v-if="tab === 'templates'">
          <label class="field">起始正文<textarea rows="3" maxlength="3000" v-model="templateBody" /></label>
          <label class="field"
            >参与方式<select v-model="templateMode">
              <option value="either">线上线下均可</option>
              <option value="online">线上</option>
              <option value="offline">线下</option>
            </select></label
          >
          <div class="field">主题<TopicInput v-model="topics" /></div>
          <div class="field">偏好<TopicInput v-model="preferences" /></div>
        </template>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <button class="btn primary" :disabled="busy">确认新增</button>
      </form>
    </Modal>
    <Modal v-model="editing" :title="'管理 · ' + current?.name">
      <form v-if="current" class="stack" @submit.prevent="save">
        <div class="tabs">
          <button type="button" :class="{ active: !merging }" @click="merging = false">编辑</button
          ><button type="button" :class="{ active: merging }" @click="merging = true">合并主题</button>
        </div>
        <template v-if="merging">
          <p>原有帖子将关联到目标主题，当前名称将成为别名。</p>
          <TopicInput v-model="mergeTo" :max="1" placeholder="选择要合并到的已有主题" />
        </template>
        <template v-else>
          <label class="field">别名（用顿号分隔）<textarea v-model="aliases" rows="3" /></label>
          <label class="field"
            >优先级（数值越大越靠前）<input
              v-model.number="current.rank"
              type="number"
              min="0"
              max="100000"
              required
          /></label>
          <label class="field"
            >状态<select v-model="current.status">
              <option value="active">启用</option>
              <option value="disabled">停用</option>
            </select></label
          >
        </template>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <button class="btn primary" :disabled="busy || (merging && !mergeTo[0]?.id)">
          {{ merging ? '确认合并' : '保存设置' }}
        </button>
      </form>
    </Modal>
  </section>
  <section v-else class="page"><p class="empty">仅管理员可以访问主题目录</p></section>
</template>

<style scoped>
.topic-admin {
  max-width: 750px;
}
.line {
  padding: 13px 0;
  gap: 18px;
}
.line:not(:last-child) {
  border-bottom: 1px solid var(--line);
}
.line button {
  flex-shrink: 0;
}
.line div {
  overflow-wrap: anywhere;
}
.line p {
  margin: 6px 0 0;
}
.topic-admin h1 {
  margin: 0;
}
</style>
