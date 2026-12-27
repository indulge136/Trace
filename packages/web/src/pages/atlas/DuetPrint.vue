<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Camera, ChevronLeft, ChevronRight, Download, RotateCcw } from 'lucide-vue-next'
import Modal from '@/components/Modal.vue'
import { localInput } from '@/time'
import { drawDuet } from './duetPoster'
import { useAtlas, type Duet } from './state'
const a = useAtlas()
const props = defineProps<{ page: Duet; series: Duet[]; pending?: Duet }>()
const emit = defineEmits<{ close: []; select: [id: string]; repeat: [] }>()
const current = computed(() => props.series.findIndex((item) => item.id === props.page.id))
const waiting = computed(() => props.pending?.sender_id === a.uid)
const retry = ref(0)
const url = ref('')
const error = ref('')
const date = computed(() =>
  localInput(props.page.completed_at || props.page.created_at, a.app.me?.timezone).slice(0, 10),
)
watch(
  [() => props.page.id, retry],
  async (_, __, onCleanup) => {
    let live = true
    onCleanup(() => {
      live = false
      if (url.value) URL.revokeObjectURL(url.value)
      url.value = ''
    })
    error.value = ''
    try {
      const authors = props.page.frames.map((frame) =>
        frame.author_id === a.uid ? a.app.me!.display_name : a.member!.partner.display_name,
      )
      const blob = await drawDuet(props.page, authors, date.value.replaceAll('-', '.'))
      if (live) url.value = URL.createObjectURL(blob)
    } catch {
      if (!live) return
      error.value = '照片暂时无法读取，请稍后再试。'
      await a.refresh(true)
    }
  },
  { immediate: true },
)
</script>
<template>
  <Modal :model-value="true" title="同题一拍" @update:model-value="emit('close')">
    <nav v-if="series.length > 1" aria-label="历次同题拼图" class="history">
      <button
        class="icon-btn"
        aria-label="上一组"
        :disabled="current <= 0"
        @click="emit('select', series[current - 1].id)"
      >
        <ChevronLeft :size="21" />
      </button>
      <span aria-live="polite"
        >{{ date.replaceAll('-', '.') }} <b>第 {{ current + 1 }} / {{ series.length }} 组</b></span
      >
      <button
        class="icon-btn"
        aria-label="下一组"
        :disabled="current >= series.length - 1"
        @click="emit('select', series[current + 1].id)"
      >
        <ChevronRight :size="21" />
      </button>
    </nav>
    <div class="printed">
      <img v-if="url" :key="url" :src="url" :alt="page.prompt + ' · 双人拼图'" />
      <div v-else-if="error" role="alert" class="stack">
        <p>{{ error }}</p>
        <button type="button" class="btn" @click="retry++"><RotateCcw :size="16" />重新生成</button>
      </div>
      <p v-else role="status">正在拼好两张照片…</p>
    </div>
    <template #footer>
      <div class="print-actions">
        <button class="btn" :disabled="waiting || a.busy" @click="emit('repeat')">
          <Camera :size="17" />{{ waiting ? '等对方拍完' : pending ? '回应这道题' : '再拍一组' }}
        </button>
        <a v-if="url" :href="url" class="btn primary" :download="'Trace-同题一拍-' + date + '.png'">
          <Download :size="17" />保存拼图
        </a>
        <button v-else disabled class="btn primary">保存拼图</button>
      </div>
    </template>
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
.history {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 680;
  margin: -8px 0 10px;
  color: var(--brand-strong);
  font-variant-numeric: tabular-nums;
}
.history b {
  display: inline-block;
  margin-left: 6px;
  font-size: 12px;
  border-radius: 15px;
  padding: 4px 9px;
  background: var(--soft);
}
.print-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 9px;
}
.print-actions .btn {
  padding-inline: 6px;
}
@media (max-width: 360px) {
  .print-actions .btn {
    font-size: 13px;
  }
  .history {
    font-size: 13px;
  }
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
