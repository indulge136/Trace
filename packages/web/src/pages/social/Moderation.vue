<script setup lang="ts">
import { ref, watch } from 'vue'
import { ListChecks, MapPin, Tags } from 'lucide-vue-next'
import { api, mediaUrl } from '@/api/client'
import { useApp } from '@/store'
import { useExpiry, hasExpired } from '../records/expiry'
import Modal from '@/components/Modal.vue'
import Panel from './Panel.vue'
import { change, dateTime, targetLabels, useAction } from './common'

type Report = {
  id: string
  kind: string
  target_id: string
  status: string
  target_status: string
  reason: string
  content: string | null
  created_at: string
  expires_at?: string | null
  version: number
  media_ids: string[]
  history: { reason: string; action: string; actor_id: string; created_at: string }[]
}
const actions: Record<string, string> = {
  dismiss: '不予处理',
  hide: '隐藏内容',
  suspend: '限制账号',
  restore: '恢复展示',
}
const app = useApp()
const { busy, error, run } = useAction()
const tab = ref('pending')
const rows = ref<Report[]>([])
const cursor = ref<string | null>(null)
const selected = ref<Report>()
const action = ref('')
const reason = ref('')
const modal = ref(false)
useExpiry(
  () => rows.value,
  () => {
    for (const item of rows.value) {
      if (!hasExpired(item)) continue
      item.content = null
      item.media_ids = []
      item.target_status = 'unavailable'
      item.expires_at = null
      if (selected.value?.id === item.id) modal.value = false
    }
  },
)
let seq = 0
async function load(more = false) {
  if (app.me?.role !== 'admin') return
  const key = ++seq
  const query = new URLSearchParams({ status: tab.value })
  if (more && cursor.value) query.set('cursor', cursor.value)
  const data = await api('/admin/reports?' + query)
  if (key !== seq) return
  rows.value = more ? [...rows.value, ...data.items] : data.items
  cursor.value = data.next_cursor
}
watch(
  [tab, () => app.me?.role],
  () => {
    rows.value = []
    load().catch((e) => {
      error.value = e.message
    })
  },
  { immediate: true },
)
function choose(item: Report, key: string) {
  selected.value = item
  action.value = key
  reason.value = ''
  modal.value = true
}
function decide() {
  if (!selected.value) return
  const report = selected.value
  run(async () => {
    await change(
      '/admin/reports/' + report.id + '/decisions',
      { action: action.value, reason: reason.value },
      report.version,
      'POST',
    )
    modal.value = false
    app.toast('已处理并记录操作')
    await load()
  })
}
</script>
<template>
  <Panel title="管理中心" back="/me" :error="error">
    <div v-if="app.me?.role === 'admin'" class="soc-stack">
      <div class="soc-flex">
        <RouterLink class="soc-btn" to="/admin/places"><MapPin />地点管理</RouterLink>
        <RouterLink class="soc-btn" to="/admin/visits"><ListChecks />互助争议</RouterLink>
        <RouterLink class="soc-btn" to="/admin/topics"><Tags />主题管理</RouterLink>
      </div>
      <nav class="soc-tabs">
        <button :aria-current="tab === 'pending' ? 'page' : undefined" @click="tab = 'pending'">
          待处理举报</button
        ><button :aria-current="tab === 'resolved' ? 'page' : undefined" @click="tab = 'resolved'">
          处理记录
        </button>
      </nav>
      <div v-if="!rows.length" class="soc-card soc-blank">
        <ListChecks />
        <p>暂无{{ tab === 'pending' ? '待处理举报' : '处理记录' }}</p>
      </div>
      <article class="soc-card soc-stack" v-for="item in rows" :key="item.id">
        <div class="soc-flex">
          <h2 class="soc-grow">{{ targetLabels[item.kind] }}</h2>
          <span class="soc-muted">{{ dateTime(item.created_at) }}</span>
        </div>
        <p class="soc-long">{{ item.reason }}</p>
        <div v-if="item.content || !item.media_ids.length" class="soc-note soc-long">
          {{ item.content ?? '原内容已不可用' }}
        </div>
        <div v-if="item.media_ids.length" class="soc-flex">
          <a v-for="id in item.media_ids" :key="id" :href="mediaUrl(id)" target="_blank" rel="noopener">
            <img
              :src="mediaUrl(id, true)"
              alt="举报附件"
              width="92"
              height="92"
              style="object-fit: cover; border-radius: 10px"
            />
          </a>
        </div>
        <div v-for="step in item.history" :key="step.created_at" class="soc-muted soc-long">
          {{ dateTime(step.created_at) }} · {{ actions[step.action] }} · {{ step.reason }}<br />操作人
          {{ step.actor_id }}
        </div>
        <div class="soc-flex">
          <button
            v-if="item.target_status === 'active'"
            class="soc-btn danger"
            @click="choose(item, item.kind === 'user' ? 'suspend' : 'hide')"
          >
            {{ item.kind === 'user' ? '限制账号' : '隐藏内容' }}
          </button>
          <button
            v-if="['suspended', 'hidden'].includes(item.target_status)"
            class="soc-btn"
            @click="choose(item, 'restore')"
          >
            恢复
          </button>
          <button v-if="item.status === 'pending'" class="soc-btn ghost" @click="choose(item, 'dismiss')">
            不予处理
          </button>
        </div>
      </article>
      <button v-if="cursor" class="soc-btn" @click="run(() => load(true))">加载更多</button>
      <Modal v-model="modal" :title="actions[action] || '处理举报'">
        <form class="stack" @submit.prevent="decide">
          <p v-if="error" class="error" role="alert">{{ error }}</p>
          <label class="field">处理理由<textarea required maxlength="500" v-model="reason" rows="4" /></label>
          <button class="btn primary" :disabled="busy || !reason.trim()">确认并记录</button>
        </form>
      </Modal>
    </div>
    <div v-else class="soc-blank">仅管理员可以访问</div>
  </Panel>
</template>
