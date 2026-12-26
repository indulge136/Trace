<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { Camera, ImagePlus, RotateCcw, Check } from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import Modal from '@/components/Modal.vue'

const props = defineProps<{ reference: string; day: string }>()
const emit = defineEmits<{ close: []; accept: [file: File] }>()
const video = ref<HTMLVideoElement>()
const opacity = ref(40)
const error = ref('')
const starting = ref(true)
const processing = ref(false)
const shot = shallowRef<File>()
const preview = ref('')
let sequence = 0
let stream: MediaStream | undefined
function stopCamera() {
  sequence++
  stream?.getTracks().forEach((track) => track.stop())
  stream = undefined
  if (video.value) video.value.srcObject = null
  starting.value = false
  processing.value = false
}
function clearShot() {
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
  shot.value = undefined
}
function pause() {
  if (preview.value || error.value) return
  stopCamera()
  error.value = '已暂停取景，可以重新打开相机。'
}
function visibility() {
  if (document.hidden) pause()
}
async function start() {
  stopCamera()
  if (preview.value) opacity.value = 40
  clearShot()
  error.value = ''
  if (!navigator.mediaDevices?.getUserMedia) {
    error.value = '这里无法使用实时取景，可以用系统相机拍照或选一张照片。'
    return
  }
  starting.value = true
  const request = sequence
  try {
    const live = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1440 } },
    })
    if (sequence !== request || !video.value) {
      live.getTracks().forEach((track) => track.stop())
      return
    }
    stream = live
    live.getVideoTracks()[0]?.addEventListener('ended', pause, { once: true })
    video.value.srcObject = live
    await video.value.play()
    if (sequence === request) starting.value = false
  } catch (cause) {
    if (sequence !== request) return
    stopCamera()
    error.value =
      cause instanceof DOMException && cause.name === 'NotAllowedError'
        ? '相机权限未开启。可以在浏览器设置中允许，也可以直接选照片。'
        : '相机暂时不可用，可以用系统相机或从相册选择。'
  }
}
function capture() {
  const source = video.value
  if (!source?.videoWidth || !source.videoHeight || processing.value || starting.value) return
  const frame = document.createElement('canvas')
  // Match the 4:3 viewfinder. Copy only the live camera pixels, never the reference overlay.
  const w = Math.min(source.videoWidth, (source.videoHeight * 4) / 3)
  const h = (w * 3) / 4
  frame.width = Math.min(1920, Math.round(w))
  frame.height = Math.round(frame.width * 0.75)
  const request = sequence
  processing.value = true
  try {
    frame
      .getContext('2d')!
      .drawImage(
        source,
        (source.videoWidth - w) / 2,
        (source.videoHeight - h) / 2,
        w,
        h,
        0,
        0,
        frame.width,
        frame.height,
      )
    frame.toBlob(
      (blob) => {
        if (request !== sequence) return
        stopCamera()
        if (!blob) {
          error.value = '这张没有拍到，请重试。'
          return
        }
        opacity.value = 0
        shot.value = new File([blob], 'trace-revisit.jpg', { type: 'image/jpeg' })
        preview.value = URL.createObjectURL(blob)
      },
      'image/jpeg',
      0.94,
    )
  } catch {
    stopCamera()
    error.value = '这张没有拍到，请重试。'
  }
}
function fallback(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (file) emit('accept', file)
}
onMounted(() => {
  document.addEventListener('visibilitychange', visibility)
  window.addEventListener('pagehide', pause)
  start()
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', visibility)
  window.removeEventListener('pagehide', pause)
  stopCamera()
  clearShot()
})
</script>
<template>
  <Modal :model-value="true" title="照着拍" @update:model-value="emit('close')">
    <div class="stack">
      <div class="finder">
        <video ref="video" autoplay playsinline muted aria-label="相机取景" />
        <img v-if="preview" :src="preview" alt="刚拍的照片" />
        <img
          class="reference"
          :style="{ opacity: starting || error ? 1 : opacity / 100 }"
          :src="mediaUrl(props.reference)"
          :alt="day + ' 的参考照'"
        />
        <span v-if="starting" role="status">正在打开相机…</span>
      </div>
      <p v-if="error" class="muted" role="alert">{{ error }}</p>
      <template v-else>
        <label class="row fade">
          <span>{{ day.replaceAll('-', '.') }} 参考照</span>
          <input v-model.number="opacity" type="range" min="0" max="100" step="1" aria-label="参考照透明度" />
          <b>{{ opacity }}%</b>
        </label>
        <p class="small muted">
          {{ preview ? '拖动滑杆确认构图，仅使用新拍的照片。' : '调整角度，让景物与参考照重合。' }}
        </p>
      </template>
    </div>
    <template #footer>
      <div v-if="shot" class="tools">
        <button type="button" class="btn" @click="start"><RotateCcw :size="17" />重拍</button>
        <button type="button" class="btn primary" @click="emit('accept', shot)">
          <Check :size="17" />使用新照片
        </button>
      </div>
      <div v-else-if="error" class="tools">
        <button type="button" class="btn" @click="start">重试</button>
        <label class="btn"
          ><Camera :size="16" />拍照<input
            class="native"
            type="file"
            capture="environment"
            accept="image/*"
            @change="fallback"
        /></label>
        <label class="btn primary"
          ><ImagePlus :size="16" />选照片<input
            class="native"
            type="file"
            accept="image/jpeg,image/webp,image/png"
            @change="fallback"
        /></label>
      </div>
      <button
        v-else
        type="button"
        class="btn primary shutter"
        :disabled="starting || processing"
        @click="capture"
      >
        <Camera :size="18" />拍下这一张
      </button>
    </template>
  </Modal>
</template>
<style scoped>
.finder {
  position: relative;
  width: 100%;
  aspect-ratio: 4/3;
  overflow: hidden;
  border-radius: 18px;
  background: #16271f;
}
.finder img,
video {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.finder span {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  color: white;
  background: #061810b0;
  font-size: 13px;
  border-radius: 22px;
  padding: 6px 10px;
  white-space: nowrap;
}
.fade {
  font-size: 13px;
}
.fade input {
  flex: 1;
  padding: 0;
  min-width: 50px;
  border: none;
}
.fade b {
  min-width: 37px;
  text-align: right;
  color: var(--brand);
}
.tools {
  display: flex;
  gap: 7px;
}
.tools > * {
  position: relative;
  flex: 1 0 auto;
  font-size: 14px;
  padding-inline: 5px;
  overflow: hidden;
}
.shutter {
  width: 100%;
}
.native {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}
</style>
