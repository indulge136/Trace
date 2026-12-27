<script setup lang="ts">
import { watch, nextTick, onBeforeUnmount, ref } from 'vue'
import { X } from 'lucide-vue-next'
const props = defineProps<{ modelValue: boolean; title: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()
const box = ref<HTMLDialogElement>()
function close() {
  emit('update:modelValue', false)
}
watch(
  () => props.modelValue,
  async (open) => {
    await nextTick()
    if (open && !box.value?.open) box.value?.showModal()
    else if (!open) box.value?.close()
  },
  { immediate: true },
)
onBeforeUnmount(() => box.value?.close())
</script>
<template>
  <Teleport to="body"
    ><dialog ref="box" :aria-label="title" @click.self="close" @cancel.prevent="close">
      <div v-if="modelValue" class="modal-panel">
        <header class="between">
          <h2>{{ title }}</h2>
          <button type="button" class="icon-btn" aria-label="关闭" @click="close"><X :size="20" /></button>
        </header>
        <div class="modal-main"><slot /></div>
        <footer v-if="$slots.footer"><slot name="footer" /></footer>
      </div></dialog
  ></Teleport>
</template>
<style scoped>
dialog {
  width: min(500px, 94vw);
  max-height: 89dvh;
  overflow: auto;
  margin: auto;
  border: none;
  padding: 0;
  color: var(--ink);
  border-radius: 24px;
  box-shadow: 0 22px 80px #0b281d26;
}
dialog::backdrop {
  background: #162e2166;
  backdrop-filter: blur(3px);
}
dialog[open] {
  animation: surface-in 0.19s ease-out;
}
@keyframes surface-in {
  from {
    transform: translateY(8px);
    opacity: 0.4;
  }
}
header {
  position: sticky;
  top: 0;
  padding: 14px 20px;
  background: linear-gradient(115deg, var(--soft), white 75%);
  border-bottom: 1px solid var(--line);
  z-index: 5;
}
.modal-main {
  padding: 20px;
}
footer {
  position: sticky;
  bottom: 0;
  padding: 10px 18px 14px;
  background: var(--surface);
  border-top: 1px solid var(--line);
  z-index: 3;
}
h2 {
  margin: 0;
  font-size: 18px;
}
@media (max-width: 480px) {
  dialog {
    width: 100%;
    max-width: 100%;
    margin: auto 0 0;
    border-radius: 24px 24px 0 0;
    padding-bottom: env(safe-area-inset-bottom);
  }
  header {
    padding: 10px 14px 10px 18px;
  }
  .modal-main {
    padding: 16px 18px 22px;
  }
}
@media (max-height: 640px) {
  dialog {
    max-height: 97dvh;
  }
  header {
    padding-block: 5px;
  }
  .modal-main {
    padding-block: 12px;
  }
  footer {
    padding-block: 8px;
  }
}
</style>
