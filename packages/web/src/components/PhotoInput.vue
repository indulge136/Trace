<script setup lang="ts">
import { ref } from 'vue'
import { Camera, ImagePlus, X, ChevronLeft, LoaderCircle } from 'lucide-vue-next'
import { upload, mediaUrl, requestKey } from '@/api/client'
const props = withDefaults(defineProps<{ modelValue: string[]; max?: number }>(), { max: 9 })
const emit = defineEmits<{ 'update:modelValue': [value: string[]]; busy: [state: boolean] }>()
const working = ref(false),
  error = ref('')
interface Pending {
  file: File
  key: string
  index: number
}
const failed = ref<Pending[]>([])
async function select(files: Pending[]) {
  if (!files.length || working.value) return
  const entries = [...props.modelValue]
  working.value = true
  error.value = ''
  failed.value = []
  emit('busy', true)
  if (files.length > props.max - entries.length) error.value = '最多可选 ' + props.max + ' 张照片'
  try {
    for (const pending of files.slice(0, props.max - entries.length)) {
      try {
        const id = await upload(pending.file, pending.key)
        entries.splice(Math.max(0, pending.index - failed.value.length), 0, id)
        emit('update:modelValue', [...entries])
      } catch (e) {
        error.value = (e as Error).message
        failed.value.push(pending)
      }
    }
  } finally {
    working.value = false
    emit('busy', false)
  }
}
function addPhoto(file: File) {
  return select([{ file, key: requestKey(), index: props.modelValue.length }])
}
defineExpose({ addPhoto })
function read(e: Event) {
  const target = e.target as HTMLInputElement
  const files = Array.from(target.files || []).map((file, i) => ({
    file,
    key: requestKey(),
    index: props.modelValue.length + i,
  }))
  select(files)
  target.value = ''
}
function move(i: number) {
  const ids = [...props.modelValue]
  const [current] = ids.splice(i, 1)
  ids.splice(i - 1, 0, current)
  emit('update:modelValue', ids)
}
</script>
<template>
  <div>
    <div class="row wrap photos">
      <div v-for="(id, i) in modelValue" :key="id" class="photo">
        <img :src="mediaUrl(id, true)" alt="已选照片" /><button
          type="button"
          aria-label="移除照片"
          :disabled="working"
          @click="
            emit(
              'update:modelValue',
              modelValue.filter((k) => k !== id),
            )
          "
        >
          <X :size="16" /></button
        ><button
          v-if="i"
          type="button"
          class="move"
          aria-label="向前移动"
          :disabled="working"
          @click="move(i)"
        >
          <ChevronLeft :size="16" />
        </button>
      </div>
      <LoaderCircle v-if="working" class="spin" />
      <template v-else-if="modelValue.length < max">
        <label class="add-img"
          ><ImagePlus :size="24" />选照片<input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            :multiple="max > 1"
            @change="read"
        /></label>
        <label class="add-img camera"
          ><Camera :size="24" />拍照<input type="file" accept="image/*" capture="environment" @change="read"
        /></label>
      </template>
    </div>
    <div v-if="error" class="error">
      {{ error }}
      <button v-if="failed.length" class="btn sm" type="button" @click="select(failed)">
        重新上传 {{ failed.length }} 张
      </button>
    </div>
  </div>
</template>
<style scoped>
.photo,
.add-img {
  height: 94px;
  width: 94px;
  max-width: 100%;
  border-radius: 18px;
  position: relative;
  overflow: hidden;
}
.add-img {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  flex-direction: column;
  background: var(--soft);
  border: 1px dashed #79c18b;
  color: var(--brand);
  font-size: 13px;
  cursor: pointer;
}
.add-img:hover {
  border-color: var(--brand);
  background: #d8f5df;
}
.add-img input {
  opacity: 0;
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
}
.add-img:focus-within {
  outline: 2px solid var(--brand);
}
.photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.photo button {
  position: absolute;
  right: 4px;
  top: 4px;
  background: #102821af;
  color: white;
  border-radius: 50%;
  padding: 4px;
  display: grid;
}
.photo button.move {
  left: 4px;
  right: auto;
  top: auto;
  bottom: 4px;
}
@media (pointer: fine) {
  .camera {
    display: none;
  }
}
</style>
