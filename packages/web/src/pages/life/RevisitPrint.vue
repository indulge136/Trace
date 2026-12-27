<script setup lang="ts">
import { computed, ref } from 'vue'
import { Download } from 'lucide-vue-next'
import Modal from '@/components/Modal.vue'
import { useImagePreview } from './useImagePreview'
import type { VisitFrame } from './revisit'
import { printRevisit } from './revisitPoster'

const props = defineProps<{ name: string; frames: VisitFrame[] }>()
const emit = defineEmits<{ close: [] }>()
const showName = ref(false)
const caption = ref('')
const data = computed(() => ({
  frames: props.frames,
  location: showName.value ? props.name : '',
  caption: caption.value.trim(),
}))
const { url, download, error, retry } = useImagePreview(() => data.value, printRevisit)
</script>
<template>
  <Modal :model-value="true" title="老地方对照卡" @update:model-value="emit('close')">
    <div class="stack">
      <div class="print">
        <img v-if="url" :src="url" alt="对照卡预览" />
        <div v-else-if="error" role="alert">
          <p>{{ error }}</p>
          <button type="button" class="btn" @click="retry++">重新生成</button>
        </div>
        <span v-else role="status">正在生成对照卡…</span>
      </div>
      <input
        type="text"
        v-model="caption"
        placeholder="写一句话（选填）"
        maxlength="22"
        aria-label="对照卡题字"
      />
      <label class="row"><input type="checkbox" v-model="showName" />显示地点名称</label>
    </div>
    <template #footer>
      <a
        v-if="download"
        :href="download"
        class="btn primary"
        :download="'Trace-老地方-' + frames[1].day + '.png'"
        ><Download :size="18" />保存对照卡</a
      >
      <button v-else type="button" class="btn" disabled>保存对照卡</button>
    </template>
  </Modal>
</template>
<style scoped>
.print {
  display: grid;
  place-items: center;
  min-height: min(28dvh, 210px);
  border-radius: 16px;
  background: #edf1eb;
  padding: 12px;
  grid-template-columns: minmax(0, 1fr);
}
.print img {
  display: block;
  max-height: min(44dvh, 510px);
  max-width: 100%;
  box-shadow: 0 6px 14px #17392720;
}
label {
  font-size: 14px;
}
.btn {
  width: 100%;
}
</style>
