<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Download, RotateCcw } from 'lucide-vue-next'
import Modal from '@/components/Modal.vue'
import { localInput } from '@/time'
import { drawDuet } from './duetPoster'
import { useAtlas, type Duet } from './state'
const a = useAtlas()
const props = defineProps<{ page: Duet }>()
const emit = defineEmits<{ close: [] }>()
const url = ref('')
const error = ref('')
const date = computed(() =>
  localInput(props.page.completed_at || props.page.created_at, a.app.me?.timezone).slice(0, 10),
)
let live = true
async function render() {
  error.value = ''
  try {
    const authors = props.page.frames.map((frame) =>
      frame.author_id === a.uid ? a.app.me!.display_name : a.member!.partner.display_name,
    )
    const blob = await drawDuet(props.page, authors, date.value.replaceAll('-', '.'))
    if (live) url.value = URL.createObjectURL(blob)
  } catch {
    error.value = '照片暂时无法读取，请稍后再试。'
    await a.refresh(true)
  }
}
onMounted(render)
onBeforeUnmount(() => {
  live = false
  if (url.value) URL.revokeObjectURL(url.value)
})
</script>
<template>
  <Modal :model-value="true" title="同题一拍" @update:model-value="emit('close')">
    <div class="printed">
      <img v-if="url" :src="url" :alt="page.prompt + ' · 双人拼图'" />
      <div v-else-if="error" role="alert" class="stack">
        <p>{{ error }}</p>
        <button type="button" class="btn" @click="render"><RotateCcw :size="16" />重新生成</button>
      </div>
      <p v-else role="status">正在拼好两张照片…</p>
    </div>
    <template v-if="url" #footer
      ><a :href="url" class="btn primary" :download="'Trace-同题一拍-' + date + '.png'"
        ><Download :size="18" />保存拼图</a
      ></template
    >
  </Modal>
</template>
<style scoped>
.printed {
  display: grid;
  place-items: center;
  min-height: 250px;
  background: #eaf1e7;
  border-radius: 18px;
  padding: 12px;
  perspective: 800px;
}
.printed img {
  width: 100%;
  height: auto;
  box-shadow: 0 5px 13px #25452921;
  border-radius: 8px;
  animation: open-page 0.5s cubic-bezier(0.22, 0.65, 0.23, 1);
}
a {
  width: 100%;
}
@keyframes open-page {
  from {
    opacity: 0.15;
    transform: rotateX(9deg) rotateZ(-3deg) translateY(12px) scale(0.93);
  }
  72% {
    transform: rotateZ(0.6deg) translateY(-1px) scale(1.01);
  }
}
</style>
