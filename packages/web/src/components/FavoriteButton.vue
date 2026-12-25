<script setup lang="ts">
import { ref, watch } from 'vue'
import { Bookmark } from 'lucide-vue-next'
import { api } from '@/api/client'
import { useApp } from '@/store'

const props = defineProps<{ kind: string; id: string }>()
const emit = defineEmits<{ change: [saved: boolean] }>()
const app = useApp()
const saved = ref(false)
const busy = ref(false)
watch(
  [() => app.me?.id, () => props.id, () => props.kind],
  async (_, __, stop) => {
    let valid = true
    stop(() => {
      valid = false
    })
    saved.value = false
    busy.value = false
    if (!app.me || !props.id) return
    busy.value = true
    try {
      const data = await api('/favorites?' + new URLSearchParams({ kind: props.kind, target_id: props.id }))
      if (valid) saved.value = data.items.length > 0
    } catch {
      saved.value = false
    } finally {
      if (valid) busy.value = false
    }
  },
  { immediate: true },
)

async function toggle() {
  if (!app.requireLogin() || busy.value) return
  busy.value = true
  try {
    const next = !saved.value
    await api('/favorites/' + props.kind + '/' + props.id, { method: next ? 'PUT' : 'DELETE' })
    saved.value = next
    app.toast(next ? '已加入我的收藏' : '已取消收藏')
    emit('change', next)
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button
    type="button"
    class="icon-btn"
    :aria-label="saved ? '取消收藏' : '收藏'"
    :title="saved ? '取消收藏' : '收藏'"
    :aria-pressed="saved"
    :disabled="busy"
    @click.prevent.stop="toggle"
  >
    <Bookmark
      :size="20"
      :fill="saved ? 'currentColor' : 'none'"
      :style="saved ? { color: 'var(--brand)' } : {}"
    />
  </button>
</template>
