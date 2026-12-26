<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { MessagesSquare } from 'lucide-vue-next'
import { api, post } from '@/api/client'
import { useApp } from '@/store'
import type { User } from '@/types'
import Modal from '@/components/Modal.vue'

const props = defineProps<{ user: User; postId?: string; meal?: boolean }>()
const app = useApp()
const router = useRouter()
const showing = ref(false)
const note = ref('')
const failure = ref('')
const busy = ref(false)
watch(
  () => props.user.id,
  () => {
    note.value = ''
    showing.value = false
  },
)

async function contact() {
  if (!app.requireLogin() || busy.value) return
  busy.value = true
  try {
    const profile = await api('/users/' + props.user.id)
    if (profile.conversation_id) {
      await router.push({
        path: '/conversations/' + profile.conversation_id,
        state:
          props.meal && props.postId
            ? { mealPost: props.postId, mealMatch: history.state?.mealMatch ?? null }
            : undefined,
      })
    } else if (profile.contact_request) await router.push('/inbox?tab=requests')
    else {
      failure.value = ''
      showing.value = true
    }
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    busy.value = false
  }
}
async function send() {
  if (busy.value) return
  busy.value = true
  try {
    const result = await post('/contact-requests', {
      target_user_id: props.user.id,
      post_id: props.postId,
      note: note.value,
    })
    showing.value = false
    note.value = ''
    if (result.incoming) await router.push('/inbox?tab=requests')
    else app.toast('联系申请已发出，可在消息中查看')
  } catch (e) {
    failure.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button
    v-if="user.id !== app.me?.id"
    class="btn sm"
    type="button"
    :disabled="busy"
    @click.stop.prevent="contact"
  >
    <MessagesSquare :size="17" />{{ meal ? '私下约饭' : '联系' }}
  </button>
  <Modal v-model="showing" :title="meal ? '私下约饭' : '申请联系'">
    <form class="stack" @submit.stop.prevent="send" @click.stop>
      <p>
        {{ user.display_name }} 同意后，你们就能私下聊天。<template v-if="meal"
          >只聊这顿饭也可以，加好友由你们决定。</template
        >
      </p>
      <textarea
        v-model="note"
        :placeholder="meal ? '比如周三有空，可以一起吗？（选填）' : '想聊些什么？（选填）'"
        rows="3"
        maxlength="120"
      />
      <p v-if="failure" class="error" role="alert">{{ failure }}</p>
      <button class="btn primary" :disabled="busy">发送申请</button>
    </form>
  </Modal>
</template>
