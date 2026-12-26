<script setup lang="ts">
import { ref } from 'vue'
import { Flag } from 'lucide-vue-next'
import { post } from '@/api/client'
import { useApp } from '@/store'
import Modal from '@/components/Modal.vue'

const props = defineProps<{ kind: string; id: string }>()
const app = useApp()
const showing = ref(false)
const busy = ref(false)
const reason = ref('')
const failure = ref('')

async function submit() {
  if (!reason.value.trim() || busy.value) return
  failure.value = ''
  busy.value = true
  try {
    await post('/reports', { kind: props.kind, target_id: props.id, reason: reason.value.trim() })
    reason.value = ''
    showing.value = false
    app.toast('已提交，管理员会核实你反馈的内容')
  } catch (e) {
    failure.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button
    type="button"
    class="icon-btn"
    title="举报"
    aria-label="举报"
    @click.prevent.stop="showing = app.requireLogin()"
  >
    <Flag :size="17" /><slot />
  </button>
  <Modal v-model="showing" title="举报内容">
    <form class="stack" @submit.prevent.stop="submit" @click.stop>
      <label class="field"
        >举报原因
        <textarea
          v-model="reason"
          maxlength="500"
          required
          rows="4"
          placeholder="请说明你遇到的问题，方便我们核实"
        />
      </label>
      <p v-if="failure" class="error" role="alert">{{ failure }}</p>
      <button class="btn primary" :disabled="!reason.trim() || busy">提交举报</button>
    </form>
  </Modal>
</template>
