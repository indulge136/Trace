<script setup lang="ts">
import { ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { Globe2, MapPin, ScanLine } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, ApiError, mediaUrl, requestKey } from '@/api/client'
import Modal from '@/components/Modal.vue'
import PhotoInput from '@/components/PhotoInput.vue'
import { useApp } from '@/store'
import { localZone } from '@/time'
import type { ShareDuration } from '@/types'
import { durations } from './quickRecord'
import MatchCamera from './MatchCamera.vue'

type Schemas = components['schemas']
const props = defineProps<{ relay: Schemas['RelayAlbum']; frame: Schemas['RelayPicture'] }>()
const emit = defineEmits<{ close: []; published: [recordId: string]; refresh: [] }>()
const app = useApp()
const photos = ref<InstanceType<typeof PhotoInput>>()
const camera = ref(false)
const media = ref<string[]>([])
const words = ref('')
const duration = ref<ShareDuration>(null)
const uploading = ref(false)
const busy = ref(false)
const error = ref('')
let previous = ''
let key = ''
function capture(file: File) {
  camera.value = false
  photos.value?.addPhoto(file)
}
function canLeave() {
  if (!app.me) return true
  if (busy.value || uploading.value) return false
  return !(media.value.length || words.value.trim()) || app.confirm('放弃这次还没发布的接拍？')
}
onBeforeRouteLeave(canLeave)
async function close() {
  if (await canLeave()) emit('close')
}
async function publish() {
  if (!media.value.length || busy.value || uploading.value || !app.me) return
  busy.value = true
  error.value = ''
  const data: Schemas['RelayShot'] = {
    place_id: props.relay.place_id,
    image_id: media.value[0],
    body: words.value.trim(),
    timezone: localZone,
    share_duration: duration.value,
  }
  const body = JSON.stringify(data)
  if (body !== previous) {
    key = requestKey()
    previous = body
  }
  try {
    const result = await api<Schemas['RelayResult']>('/relays/' + props.relay.id + '/frames', {
      method: 'POST',
      body,
      headers: { 'Idempotency-Key': key },
    })
    emit('published', result.record_id)
  } catch (e) {
    error.value = (e as Error).message
    if (e instanceof ApiError && [404, 409].includes(e.status)) emit('refresh')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal :model-value="true" title="接着拍一张" @update:model-value="close">
    <form id="join-relay" class="stack" :inert="busy" @submit.prevent="publish">
      <div class="row scene">
        <img :src="mediaUrl(frame.image_id, true)" alt="上一张照片" />
        <div class="grow">
          <strong>{{ relay.prompt }}</strong>
          <p><MapPin :size="14" /> {{ relay.place_name }}</p>
        </div>
      </div>
      <PhotoInput ref="photos" v-model="media" :max="1" @busy="uploading = $event" />
      <button
        v-if="!media.length"
        type="button"
        class="row match"
        :disabled="uploading"
        @click="camera = true"
      >
        <ScanLine :size="20" />照着这张拍
      </button>
      <label class="field"
        ><span>补一句现场见闻 <small class="muted">选填</small></span>
        <textarea v-model="words" maxlength="300" rows="2" placeholder="你路过时，有什么新变化？" />
      </label>
      <label class="between"
        ><span class="row"><Globe2 :size="16" />公开展示</span>
        <select v-model="duration" aria-label="接拍展示时长">
          <option v-for="option in durations" :key="option.label" :value="option.value">
            {{ option.label }}
          </option>
        </select>
      </label>
      <p class="muted small">
        这张照片将和地点一起发布为一条公开足迹。退出接力后，你仍能在「我的」中管理它。
      </p>
      <p v-if="error" role="alert">{{ error }}</p>
    </form>
    <template #footer>
      <button form="join-relay" class="btn primary publish" :disabled="!media.length || uploading || busy">
        {{ busy ? '发布中…' : uploading ? '照片上传中…' : '公开发布并接力' }}
      </button>
    </template>
  </Modal>
  <MatchCamera
    v-if="camera"
    :reference="frame.image_id"
    :day="frame.author.display_name"
    @close="camera = false"
    @accept="capture"
  />
</template>

<style scoped>
.publish {
  width: 100%;
}
@media (max-height: 760px) {
  .stack {
    gap: 9px;
  }
  .scene {
    padding-block: 8px;
  }
  .scene img {
    width: 52px;
    height: 52px;
  }
  textarea {
    min-height: 62px;
    padding-block: 6px;
  }
}
.scene {
  border-radius: 16px;
  padding: 12px;
  background: #fff4d5;
  color: #593515;
  overflow-wrap: anywhere;
}
.scene img {
  width: 64px;
  height: 64px;
  object-fit: cover;
  border: 3px solid white;
  border-radius: 12px;
  transform: rotate(-4deg);
}
.scene p {
  font-size: 13px;
  margin-top: 4px;
}
.scene svg {
  vertical-align: -2px;
}
.match {
  color: var(--brand-strong);
  background: var(--soft);
  padding: 9px 15px;
  border-radius: 14px;
  font-weight: 700;
  font-size: 14px;
  justify-content: center;
}
select {
  width: 46%;
  max-width: 188px;
}
[role='alert'] {
  color: var(--danger);
}
</style>
