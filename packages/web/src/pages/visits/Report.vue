<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/api/client'
import { type Visit, type Answer, useWrite, sources, format } from '@/api/visits'
import { localInput, instant } from '@/time'
import { useApp } from '@/store'
import PhotoInput from '@/components/PhotoInput.vue'
import { zoneLabel } from './timing'
const app = useApp(),
  route = useRoute(),
  router = useRouter(),
  { write, busy, error } = useWrite()
const url = '/visits/' + route.params.id
const task = ref<Visit>(),
  answers = ref<Answer[]>([]),
  working = ref(0)
const count = computed(() => answers.value.reduce((n, a) => n + a.media_ids.length, 0))
onMounted(async () => {
  try {
    const t = await api<Visit>(url)
    if (!t.allowed_actions.includes('reports')) return router.replace(url)
    task.value = t
    const previous = t.reports?.at(-1)?.answers
    answers.value = t.questions.map((q) => {
      const draft = t.draft?.find((a) => a.question_id === q.id)
      const original = previous?.find((a) => a.question_id === q.id)
      return {
        question_id: q.id,
        source: 'observed',
        body: '',
        ...original,
        ...draft,
        media_ids: draft?.media_ids || [],
        observed_at: localInput(
          draft?.observed_at || original?.observed_at || t.checked_in_at || t.server_now,
          t.timezone,
        ),
      }
    })
  } catch (e) {
    error.value = (e as Error).message
  }
})
async function save(draft: boolean) {
  const t = task.value
  if (!t || working.value) return
  try {
    const data = {
      claim_id: t.claim_id,
      answers: answers.value.map((a) => ({
        ...a,
        minutes: a.minutes == null || String(a.minutes) === '' || a.source !== 'observed' ? null : a.minutes,
        observed_at: a.observed_at ? instant(a.observed_at, t.timezone) : null,
      })),
    }
    const result = await write(url + (draft ? '/draft' : '/reports'), data, t, draft ? 'PUT' : 'POST')
    if (!result) return
    if (draft) {
      task.value = result
      app.toast('草稿已保存')
    } else router.replace(url)
  } catch (e) {
    error.value = (e as Error).message
  }
}
</script>
<template>
  <section class="page stack visits">
    <RouterLink class="v-link only-desktop" :to="url">‹ 委托详情</RouterLink>
    <template v-if="task"
      ><header class="mobile-toolbar">
        <h1>{{ task.status === 'revision' ? '补充报告' : '现场报告' }}</h1>
      </header>
      <p>
        {{ task.place.name }} · {{ answers.filter((a) => a.body.trim()).length }} / {{ answers.length }} 题 ·
        {{ count }} / 9 张图
      </p>
      <div class="v-note">
        请如实记录你看到的情况。不可偷拍，请裁掉人脸和个人信息。<br />{{ zoneLabel(task.timezone) }} ·
        交付截止
        {{ format(task.next_action_at, task.timezone) }}
        <p v-if="task.revision?.reason">
          补充原因：{{ task.revision.reason }}。首版及照片已保留，补充时无需再次到场。
        </p>
      </div>
      <div v-for="(a, i) in answers" :key="a.question_id" class="card stack">
        <h3>
          {{ i + 1 }}. {{ task.questions[i].prompt }}
          <small class="v-tag" v-if="task.revision?.question_ids?.includes(a.question_id)">需补充</small>
        </h3>
        <div class="v-grid">
          <label
            >依据<select v-model="a.source">
              <option v-for="(label, key) in sources" :key="key" :value="key">{{ label }}</option>
            </select></label
          >
          <label>观察时间<input type="datetime-local" v-model="a.observed_at" /></label>
        </div>
        <textarea v-model="a.body" maxlength="500" placeholder="写下现场细节或无法确认的原因" />
        <label v-if="task.questions[i].type === 'queue' && a.source === 'observed'"
          >实测等待分钟数（未实测请留空）<input type="number" v-model.number="a.minutes" min="0" max="240"
        /></label>
        <p v-if="task.questions[i].evidence === 'photo_or_detail'" class="muted">
          请附现场照片。禁止拍摄或闭店时可改为：{{ task.questions[i].alternative }}
        </p>
        <PhotoInput
          v-model="a.media_ids"
          :max="9 - count + a.media_ids.length"
          @busy="(v) => (working += v ? 1 : -1)"
        />
      </div>
      <div class="row v-actions">
        <button class="btn" :disabled="busy || !!working" @click="save(true)">保存草稿</button
        ><button class="btn primary grow" :disabled="busy || !!working" @click="save(false)">提交报告</button>
      </div>
    </template>
    <p v-if="error" role="alert" class="v-error">{{ error }}</p>
  </section>
</template>
