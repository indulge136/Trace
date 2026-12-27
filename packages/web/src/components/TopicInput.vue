<script setup lang="ts">
import { ref, watch, onBeforeUnmount, computed } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import { api } from '@/api/client'
import type { Page, Topic } from '@/types'
const props = withDefaults(
  defineProps<{ modelValue: Topic[]; placeholder?: string; max?: number; typedOnly?: boolean }>(),
  {
    max: 20,
  },
)
const emit = defineEmits<{ 'update:modelValue': [value: Topic[]] }>()
const input = ref(''),
  options = ref<Topic[]>([]),
  focus = ref(false)
const key = (s: string) => s.normalize('NFKC').trim().toLowerCase()
const filtered = computed(() =>
  options.value.filter((t) => !props.modelValue.some((v) => key(v.name) === key(t.name))),
)
let timer = 0
function search() {
  clearTimeout(timer)
  if (props.typedOnly && !input.value.trim()) {
    options.value = []
    return
  }
  timer = window.setTimeout(async () => {
    const value = input.value
    const list = await api<Page<Topic>>('/topics?limit=10&q=' + encodeURIComponent(value)).catch(() => null)
    if (value === input.value) options.value = list?.items || []
  }, 150)
}
watch(input, search)
onBeforeUnmount(() => clearTimeout(timer))
function add(t?: Topic) {
  const name = (t?.name || input.value).trim()
  if (!name) return
  const topic = t || options.value.find((i) => key(i.name) === key(name)) || { name }
  if (!props.modelValue.some((i) => key(i.name) === key(name)))
    emit('update:modelValue', [...props.modelValue, topic])
  input.value = ''
  focus.value = false
}
</script>
<template>
  <div class="topic-editor" @focusin="focus = true" @focusout="focus = false">
    <div v-if="modelValue.length" class="row wrap current">
      <button
        v-for="(item, i) in modelValue"
        :key="item.name"
        class="chip active"
        type="button"
        @click="
          emit(
            'update:modelValue',
            modelValue.filter((_, j) => i !== j),
          )
        "
      >
        {{ item.name }} <X :size="14" />
      </button>
    </div>
    <div v-if="modelValue.length < max" class="row">
      <input
        v-model="input"
        maxlength="60"
        type="text"
        :placeholder="placeholder || '输入或搜索主题，回车添加'"
        @focus="search"
        @keydown.enter.prevent="!$event.isComposing && add()"
      /><button class="icon-btn" type="button" title="添加主题" :disabled="!input.trim()" @click="add()">
        <Plus :size="20" />
      </button>
    </div>
    <div v-if="focus && filtered.length" class="row wrap suggestions">
      <button
        v-for="topic in filtered"
        :key="topic.id"
        class="chip"
        type="button"
        @mousedown.prevent
        @click="add(topic)"
      >
        {{ topic.name }}
      </button>
    </div>
  </div>
</template>
<style scoped>
.icon-btn {
  color: var(--brand);
  background: var(--soft);
}
.suggestions {
  margin-top: 10px;
}
.current {
  margin-bottom: 8px;
}
.topic-editor {
  min-width: 0;
  width: 100%;
}
</style>
