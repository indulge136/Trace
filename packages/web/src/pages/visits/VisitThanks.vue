<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, ChevronRight, Flower2, Heart, MailOpen, Send } from 'lucide-vue-next'
import Modal from '@/components/Modal.vue'
import { format, type Visit } from '@/api/visits'

const props = defineProps<{ task: Visit; busy: boolean; error: string }>()
const emit = defineEmits<{ send: [body: string]; withdraw: [] }>()
const composing = ref(false)
const opened = ref(false)
const message = ref('')
const owner = computed(() => props.task.role === 'owner')
const prompts = [
  ['少跑一趟', '多亏你提前告诉我，省得白跑一趟。谢谢！'],
  ['心里有底了', '看完你说的现场情况，出门前心里有底了。谢谢你！'],
  ['帮上忙了', '谢谢你特意停下来帮我看一眼，真的帮上忙了。'],
]
</script>

<template>
  <section id="visit-thanks" class="thanks" aria-label="互助回信">
    <button
      v-if="!task.thanks_body || (!owner && !opened)"
      class="envelope"
      @click="owner ? (composing = true) : (opened = true)"
    >
      <span class="fold" aria-hidden="true"><Heart :size="16" fill="currentColor" /></span>
      <span class="grow"
        ><b>{{ owner ? '给帮忙的人回封信' : '收到一封互助回信' }}</b>
        <small>{{ owner ? '告诉对方，这次回答帮你解决了什么' : '求助人想告诉你后来的事' }}</small>
      </span>
      <span v-if="!owner" class="open-letter">拆开</span>
      <ChevronRight :size="17" />
    </button>
    <article v-else class="letter" aria-live="polite">
      <div class="between">
        <h3><MailOpen :size="17" /> {{ owner ? '我寄出的回信' : '来自求助人的回信' }}</h3>
        <time :datetime="task.thanked_at || undefined">{{
          format(task.thanked_at, task.timezone).slice(0, 10).replaceAll('-', '.')
        }}</time>
      </div>
      <p>{{ task.thanks_body }}</p>
      <div class="between sign">
        <button
          v-if="task.allowed_actions.includes('withdraw-thanks')"
          @click="emit('withdraw')"
          :disabled="busy"
        >
          收回回信
        </button>
        <span v-else><Check :size="14" /> 仅你和求助人可见</span>
        <i aria-hidden="true"><Flower2 :size="23" /></i>
      </div>
    </article>
    <Modal v-if="owner && !task.thanks_body" v-model="composing" title="给帮忙的人回封信">
      <div class="stack thanks-form">
        <div class="letter writing">
          <h3><MailOpen :size="17" /> {{ task.place.name }}</h3>
          <textarea
            v-model="message"
            :disabled="busy"
            maxlength="100"
            aria-label="回信内容"
            placeholder="例如，照你说的从侧门进，推着婴儿车一路都很顺。"
          />
          <small>{{ message.length }} / 100</small>
        </div>
        <div class="row wrap" v-if="!message || prompts.some(([, body]) => body === message)">
          <button
            v-for="[label, text] in prompts"
            type="button"
            :key="label"
            class="chip"
            :class="{ active: message === text }"
            :aria-pressed="message === text"
            :disabled="busy"
            @click="message = text"
          >
            {{ label }}
          </button>
        </div>
        <p class="muted small">
          仅你和帮忙的人可见。每次互助可以寄一封，寄出后可收回。个人行程和私密反馈会保留在你自己的记录里。
        </p>
        <p v-if="error" class="v-warn" role="alert">{{ error }}</p>
      </div>
      <template #footer>
        <button
          class="btn primary send-letter"
          :disabled="busy || !message.trim()"
          @click="emit('send', message.trim())"
        >
          <Send :size="16" />{{ busy ? '寄送中…' : '寄出回信' }}
        </button>
      </template>
    </Modal>
  </section>
</template>

<style scoped>
.thanks {
  scroll-margin-top: 80px;
}
.envelope,
.letter {
  width: 100%;
  display: block;
  color: #634322;
  border-radius: var(--radius);
  border: 1px solid #f2dfb0;
  background: linear-gradient(118deg, #fffdf5 5%, #fff2c9 100%);
  padding: 16px;
  box-shadow: var(--shadow);
}
.envelope {
  display: flex;
  align-items: center;
  text-align: left;
  gap: 10px;
  transition: transform 0.2s;
}
.envelope:active {
  transform: scale(0.985);
}
.envelope small {
  display: block;
  color: #806244;
  margin-top: 2px;
}
.open-letter {
  color: var(--brand-strong);
  font-size: 14px;
  font-weight: 700;
}
.fold {
  flex: none;
  width: 49px;
  height: 34px;
  background: #e3a83d;
  border-radius: 6px;
  display: grid;
  place-items: center;
  position: relative;
  isolation: isolate;
  transform: rotate(-8deg);
  box-shadow: 0 3px 7px #bb842221;
  color: var(--brand);
  transition: transform 0.25s ease-out;
}
.fold::before,
.fold::after {
  content: '';
  position: absolute;
  inset: 0;
  background: #ffcf63;
  border-radius: inherit;
  clip-path: polygon(0 14%, 50% 67%, 100% 14%, 100% 100%, 0 100%);
  z-index: -1;
}
.fold::after {
  clip-path: polygon(0 0, 100% 0, 100% 10%, 50% 60%, 0 10%);
  background: #ffe59c;
}
.envelope:hover .fold,
.envelope:focus-visible .fold {
  transform: rotate(0) translateY(-3px);
}
.letter {
  padding: 18px 20px 14px;
  background: linear-gradient(120deg, #fffdf4, #fff9e3);
  animation: unfold 0.34s ease-out;
}
.letter h3 {
  color: var(--brand-strong);
}
.letter time,
.letter small,
.sign {
  font-size: 13px;
  color: #7d6142;
}
.letter p,
.writing textarea {
  line-height: 32px;
  background: repeating-linear-gradient(transparent 0 31px, #eadbb7 31px 32px);
  color: #42301a;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  margin: 12px 0;
  font-size: 16px;
}
.sign {
  min-height: 32px;
}
.sign button {
  min-height: 38px;
}
.sign i {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: 3px double #d5996e;
  color: #bd7140;
  transform: rotate(15deg);
}
.writing {
  padding: 16px;
}
.writing textarea {
  display: block;
  min-height: 128px;
  border: 0;
  padding: 0;
  border-radius: 0;
}
.writing small {
  display: block;
  text-align: right;
}
.thanks-form .row {
  gap: 6px;
}
.send-letter {
  width: 100%;
}
@keyframes unfold {
  from {
    transform: translateY(6px) scale(0.985);
    opacity: 0.4;
  }
}
@media (max-width: 360px) {
  .envelope {
    padding: 14px 12px;
    gap: 6px;
  }
  .envelope small,
  .letter time {
    font-size: 12px;
  }
  .letter {
    padding: 14px;
  }
}
</style>
