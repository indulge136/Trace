<script setup lang="ts">
import { computed } from 'vue'
import { ChevronRight, MessageCircle, MapPin } from 'lucide-vue-next'
import { type Question, questionState, timeText } from './shared'

const props = defineProps<{ question: Question }>()
const answer = computed(
  () =>
    props.question.answers.find((item) => props.question.matched_answer_ids?.includes(item.id)) ??
    props.question.answers[0],
)
const target = computed(() =>
  props.question.matched_answer_ids?.length && answer.value ? '#answer-' + answer.value.id : '',
)
</script>

<template>
  <RouterLink :to="'/questions/' + question.id + target" class="card question-result">
    <div class="row small muted">
      <MapPin :size="15" />{{ question.place.name }}<span class="grow" />{{ timeText(question.created_at) }}
    </div>
    <h3><span aria-hidden="true">Q</span>{{ question.body }}</h3>
    <p v-if="answer">{{ answer.author.display_name }}　{{ answer.body }}</p>
    <div class="row small">
      <MessageCircle :size="16" />{{ question.answer_count }} 条回答
      <span v-if="question.status !== 'open'" class="muted">{{ questionState[question.status] }}</span>
      <span v-else-if="!question.answer_count" class="pill">待回答</span>
      <span class="grow" /><ChevronRight :size="18" />
    </div>
  </RouterLink>
</template>

<style scoped>
.question-result {
  display: grid;
  gap: 12px;
  transition: border-color 0.15s;
  overflow-wrap: anywhere;
}
.question-result:hover {
  border-color: var(--brand);
}
h3 {
  margin: 0;
  font-size: 17px;
  line-height: 1.6;
}
h3 span {
  color: var(--brand);
  font: 1000 22px/1 var(--display);
  margin-right: 8px;
}
p {
  background: var(--bg);
  padding: 10px 12px;
  border-radius: 12px;
  display: -webkit-box;
  margin: 0;
  font-size: 14px;
  line-height: 1.7;
  color: var(--muted);
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
