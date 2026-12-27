<script setup lang="ts">
import { ref } from 'vue'
import { ApiError, api, post } from '@/api/client'
import { useApp } from '@/store'
import { reactionIcon } from '@/components/reactions'
import { reactions } from './shared'
import SharedWishes from './SharedWishes.vue'

const props = defineProps<{
  id: string
  value?: string | null
  compact?: boolean
}>()
const emit = defineEmits<{ change: [value: string | null]; unavailable: [] }>()
const app = useApp()
const pending = ref(false)
const invited = ref('')
async function reply(kind: string) {
  if (pending.value) return
  pending.value = true
  const target = props.id
  const path = '/records/' + target + '/reaction'
  try {
    const result =
      props.value === kind ? await api(path, { method: 'DELETE' }) : await post(path, { kind }, 'PUT')
    if (props.id === target) {
      invited.value = result.kind === 'together' ? target : ''
      emit('change', result.kind)
    }
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) emit('unavailable')
    app.toast((e as Error).message, 'error')
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <div class="replies" :class="{ compact }" role="group" aria-label="回应好友足迹">
    <button
      v-for="(name, kind) in reactions"
      :key="kind"
      type="button"
      :class="kind"
      :disabled="pending"
      :aria-pressed="value === kind"
      :title="name"
      :aria-label="compact ? name : undefined"
      @click="reply(kind)"
    >
      <component :is="reactionIcon[kind]" :size="18" aria-hidden="true" />
      <span v-if="!compact">{{ value === kind && kind !== 'together' ? '已回应 · ' : '' }}{{ name }}</span>
    </button>
  </div>
  <SharedWishes
    v-if="value === 'together' && (!compact || invited === id)"
    :key="id"
    :id="id"
    :reveal="invited === id"
    @unavailable="emit('unavailable')"
  />
</template>

<style scoped>
.replies {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  align-items: center;
}
button {
  min-height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 20px;
  color: var(--ink);
  background: var(--bg);
  font-size: 13px;
  font-weight: 600;
  gap: 5px;
  padding: 4px 12px;
  transition:
    color 0.18s,
    background-color 0.18s;
}
button:is(:hover, [aria-pressed='true']) {
  color: var(--brand-strong);
  background: var(--soft);
}
button[aria-pressed='true'] {
  box-shadow: inset 0 0 0 1px currentColor;
}
.like,
.sticker {
  color: #ad3556;
}
.like[aria-pressed='true'],
.sticker[aria-pressed='true'] {
  background: #ffedf3;
  color: #ad3556;
}
.like[aria-pressed='true'] svg {
  fill: currentColor;
}
.laugh,
.pat {
  color: #87500f;
}
.compact {
  gap: 0;
  justify-content: space-evenly;
}
.compact button {
  min-width: 44px;
  background: none;
}
.compact button:is(:hover, [aria-pressed='true']) {
  background: var(--soft);
}
button[aria-pressed='true'] svg {
  animation: response 0.3s ease-out;
}
@keyframes response {
  45% {
    transform: translateY(-3px) rotate(-13deg) scale(1.26);
  }
  78% {
    transform: rotate(9deg);
  }
}
</style>
