<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { Mic, CircleStop, X } from 'lucide-vue-next'

const props = defineProps<{ modelValue: string; disabled: boolean; source?: string }>()
const emit = defineEmits<{
  'update:modelValue': [value: string]
  busy: [value: boolean]
}>()
const stage = ref<'idle' | 'opening' | 'recording' | 'encoding'>('idle')
const seconds = ref(0)
const preview = ref('')
const error = ref('')
let recorder: MediaRecorder | undefined
let tick = 0
let revision = 0
function release() {
  clearInterval(tick)
  for (const track of recorder?.stream.getTracks() ?? []) track.stop()
  recorder = undefined
  document.removeEventListener('visibilitychange', hide)
}
function clear() {
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
}
function cancel() {
  revision++
  if (recorder?.state === 'recording') recorder.stop()
  release()
  clear()
  stage.value = 'idle'
  emit('busy', false)
}
function hide() {
  if (document.hidden) cancel()
}
async function encode(blob: Blob, key: number) {
  // Resample at the browser edge. Only a bounded, headerless PCM stream is accepted.
  const rate = 16000
  const context = new OfflineAudioContext(1, 1, rate)
  const decoded = await context.decodeAudioData(await blob.arrayBuffer())
  const samples = decoded.getChannelData(0).subarray(0, rate * 15)
  if (samples.length < rate / 4) throw new Error('录音太短，请再试一次')
  const pcm = new DataView(new ArrayBuffer(samples.length * 2))
  samples.forEach((sample, i) =>
    pcm.setInt16(2 * i, Math.round(Math.max(-1, Math.min(1, sample)) * 32767), true),
  )
  const base64 = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(new Blob([pcm.buffer]))
  })
  if (key !== revision) return
  preview.value = URL.createObjectURL(blob)
  emit('update:modelValue', base64)
}
async function start() {
  error.value = ''
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder || !window.OfflineAudioContext) {
    error.value = '请用支持录音的浏览器，通过 HTTPS 或本机地址打开'
    return
  }
  const key = ++revision
  stage.value = 'opening'
  emit('busy', true)
  document.addEventListener('visibilitychange', hide)
  let stream: MediaStream | undefined
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1 },
    })
    if (key !== revision) {
      stream.getTracks().forEach((t) => t.stop())
      return
    }
    recorder = new MediaRecorder(stream)
    const chunks: Blob[] = []
    recorder.ondataavailable = (e) => chunks.push(e.data)
    recorder.onerror = () => {
      if (key !== revision) return
      cancel()
      error.value = '录音中断，请重新录制'
    }
    recorder.onstop = async () => {
      if (key !== revision) return
      release()
      stage.value = 'encoding'
      try {
        await encode(new Blob(chunks, { type: chunks[0]?.type }), key)
      } catch {
        if (key === revision) error.value = '无法处理这段语音，请重新录制至少一秒'
      } finally {
        if (key === revision) {
          stage.value = 'idle'
          emit('busy', false)
        }
      }
    }
    recorder.start()
    stage.value = 'recording'
    seconds.value = 0
    const began = performance.now()
    tick = window.setInterval(() => {
      seconds.value = Math.floor((performance.now() - began) / 1000)
      if (seconds.value >= 15) stop()
    }, 150)
  } catch {
    stream?.getTracks().forEach((t) => t.stop())
    if (key !== revision) return
    cancel()
    error.value = '麦克风不可用，请检查设备和录音权限'
  }
}
function stop() {
  if (recorder?.state === 'recording') recorder.stop()
}
watch(
  () => props.modelValue,
  (value) => {
    if (!value) clear()
  },
)
onBeforeUnmount(cancel)
</script>
<template>
  <div class="voice">
    <template v-if="preview || source">
      <audio controls :src="preview || source" preload="none" aria-label="试听语音" />
      <button
        type="button"
        class="icon-btn"
        :disabled="disabled"
        aria-label="删除语音"
        @click="emit('update:modelValue', '')"
      >
        <X :size="16" />
      </button>
    </template>
    <button v-else-if="stage === 'idle'" type="button" class="btn sm" :disabled="disabled" @click="start">
      <Mic :size="16" />录语音
    </button>
    <template v-else>
      <button v-if="stage === 'recording'" type="button" class="btn sm danger" @click="stop">
        <CircleStop :size="17" />完成 {{ seconds }} / 15 秒
      </button>
      <small v-else role="status">{{ stage === 'opening' ? '等待麦克风权限…' : '正在处理…' }}</small>
      <button type="button" class="btn sm" @click="cancel">取消</button>
    </template>
    <span v-if="error" class="error" role="alert">{{ error }}</span>
  </div>
</template>
<style scoped>
.voice {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
  flex-wrap: wrap;
}
.voice .btn {
  min-height: 44px;
}
.voice:has(audio) {
  flex: 1 1 240px;
  flex-wrap: nowrap;
}
audio {
  height: 42px;
  flex: 1;
  min-width: 0;
}
</style>
