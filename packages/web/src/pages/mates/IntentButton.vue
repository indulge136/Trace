<script setup lang="ts">
import { computed, ref } from 'vue'
import { WandSparkles } from 'lucide-vue-next'
import { post } from '@/api/client'
import Modal from '@/components/Modal.vue'
import { useApp } from '@/store'
import { localZone, modeLabel, windowLabel } from './mates'
import type { ParsedIntent } from './mates'

const props = defineProps<{ text: string; editor?: boolean; legacy?: boolean }>()
const emit = defineEmits<{ apply: [suggestion: ParsedIntent, text: string] }>()
const app = useApp()
const open = ref(false)
const input = ref('')
const busy = ref(false)
const result = ref<ParsedIntent>()
const error = ref('')
const found = computed(() => {
  const r = result.value
  return Boolean(
    r &&
    ((props.legacy && r.mode) ||
      r.node ||
      r.meal_type ||
      r.preferences?.length ||
      r.windows.length ||
      r.topics.length),
  )
})

async function parse() {
  if (!input.value.trim() || busy.value) return
  error.value = ''
  busy.value = true
  const original = input.value
  try {
    const data = await post<ParsedIntent>('/mates/interpret', {
      text: original,
      dining: !props.legacy,
      timezone: app.me?.timezone || localZone,
    })
    if (original === input.value) result.value = data
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
function start() {
  input.value = props.text.trim()
  result.value = undefined
  error.value = ''
  open.value = true
  if (input.value) parse()
}
function confirm() {
  if (result.value) emit('apply', result.value, input.value.trim())
  open.value = false
}
</script>

<template>
  <button type="button" class="intent-trigger" @click="start">
    <WandSparkles :size="15" />{{ editor ? '从正文提取条件' : '一句话筛选' }}
  </button>
  <Modal v-model="open" title="识别意向条件">
    <div class="stack">
      <textarea
        v-model="input"
        @input="
          () => {
            result = undefined
            error = ''
          }
        "
        maxlength="3000"
        rows="3"
        aria-label="描述你的想法"
        :placeholder="legacy ? '写下地点、时间和想做的事' : '比如周三中午想吃火锅，刚来武汉，不强求聊天'"
      />
      <p class="error" v-if="error" role="alert">{{ error }}</p>
      <template v-if="result">
        <div class="row wrap" v-if="found">
          <span v-if="legacy && result.mode" class="pill">{{ modeLabel[result.mode] }}</span>
          <span v-if="result.meal_type" class="pill">{{ result.meal_type }}</span>
          <span v-for="style in result.preferences" :key="style.name" class="pill">{{ style.name }}</span>
          <span v-if="result.node" class="pill">{{ result.node.name }}</span>
          <span class="pill" v-for="t in result.topics" :key="t.name"># {{ t.name }}</span>
          <span class="pill" v-for="w in result.windows" :key="windowLabel(w)">{{ windowLabel(w) }}</span>
        </div>
        <p v-else class="muted">没有识别出可用条件，请写得更具体些或手动选择。</p>
        <p class="muted small" v-for="notice in result.notices" :key="notice">{{ notice }}</p>
      </template>
      <div class="row actions">
        <button v-if="found" type="button" class="btn primary" @click="confirm">确认并编辑</button>
        <button v-else type="button" class="btn primary" @click="parse" :disabled="busy || !input.trim()">
          {{ busy ? '识别中…' : '识别条件' }}
        </button>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.intent-trigger {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  white-space: nowrap;
  color: #724805;
  background: #fff4ce;
  border-radius: 99px;
  padding: 6px 10px;
  min-height: 36px;
  font-weight: 600;
}
.intent-trigger:hover {
  background: #ffea9e;
}
.actions {
  justify-content: flex-end;
}
.pill {
  overflow-wrap: anywhere;
}
</style>
