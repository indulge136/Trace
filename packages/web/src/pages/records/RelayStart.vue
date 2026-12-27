<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Film, MapPin } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, ApiError, mediaUrl, requestKey } from '@/api/client'
import type { FeedRecord } from '@/types'
import Modal from '@/components/Modal.vue'
import { useApp } from '@/store'

const props = defineProps<{ record: FeedRecord }>()
const emit = defineEmits<{ refresh: [] }>()
const router = useRouter()
const app = useApp()
const show = ref(false)
const busy = ref(false)
const prompt = ref('')
const error = ref('')
const topics = [
  ['小动物', '路过的朋友，今天碰到哪只小动物了？'],
  ['天色', '同一个地方，你拍到了什么颜色的天？'],
  ['季节', '这棵树换季了，接着拍一张吧。'],
]
let version = 0
let lastBody = ''
let key = ''
function open() {
  version = props.record.version
  error.value = ''
  show.value = true
}
async function start() {
  if (busy.value || !prompt.value.trim()) return
  busy.value = true
  error.value = ''
  const body = JSON.stringify({ prompt: prompt.value.trim(), version })
  if (lastBody !== body) {
    key = requestKey()
    lastBody = body
  }
  try {
    const result = await api<components['schemas']['RelayResult']>('/records/' + props.record.id + '/relay', {
      method: 'POST',
      headers: { 'Idempotency-Key': key },
      body,
    })
    show.value = false
    app.toast('接力已发起')
    await router.push('/relays/' + result.id)
  } catch (e) {
    error.value = (e as Error).message
    if (e instanceof ApiError && [404, 409, 412].includes(e.status)) emit('refresh')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button class="btn sm" @click="open"><Film :size="16" />发起街角接力</button>
  <Modal :model-value="show" title="发起街角接力" @update:model-value="!busy && (show = false)">
    <form class="stack" :inert="busy" @submit.prevent="start">
      <div class="row first">
        <img :src="mediaUrl(record.media_ids[0], true)" alt="接力首图" />
        <div class="grow">
          <b><MapPin :size="15" /> {{ record.place?.name }}</b>
          <p>以这张照片开头，邀请路过的人接着拍。</p>
        </div>
      </div>
      <label class="field"
        ><span>想请大家拍什么？</span>
        <textarea
          v-model="prompt"
          rows="2"
          maxlength="48"
          placeholder="比如，下回路过时，看看墙角那朵花开了没？"
        />
      </label>
      <div class="row wrap">
        <button
          v-for="[title, text] in topics"
          :key="title"
          type="button"
          class="chip"
          @click="prompt = text"
        >
          {{ title }}
        </button>
      </div>
      <p class="muted small">
        接力公开展示。结束接力、收回原帖、更换首图或地点后，大家各自发布的足迹仍会保留。
      </p>
      <p v-if="error" role="alert">{{ error }}</p>
      <button class="btn primary" :disabled="!prompt.trim() || busy">
        {{ busy ? '发起中…' : '公开发起接力' }}
      </button>
    </form>
  </Modal>
</template>

<style scoped>
.first {
  background: #fff5da;
  padding: 12px;
  border-radius: 16px;
  color: #54391c;
  overflow-wrap: anywhere;
}
.first img {
  width: 72px;
  height: 72px;
  border: 3px solid white;
  border-radius: 13px;
  object-fit: cover;
  transform: rotate(-4deg);
}
.first p {
  font-size: 13px;
  margin-top: 3px;
}
.first svg {
  vertical-align: -2px;
}
[role='alert'] {
  color: var(--danger);
}
</style>
