<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ArrowUpRight, MapPin, Send, Soup } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, ApiError, requestKey, serverNow } from '@/api/client'
import Modal from '@/components/Modal.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import type { Place } from '@/types'
import { instant, localInput, localZone, shiftDay, zoneLabel } from '@/time'
import { useApp } from '@/store'
import { mealHours, type MealType } from '../mates/mates'
import MealPicker from '../mates/MealPicker.vue'

type Draft = components['schemas']['MealDraft']
const props = defineProps<{ path: string; name: string }>()
const emit = defineEmits<{ close: []; refresh: [] }>()
const app = useApp()
const zone = app.me?.timezone || localZone
const earliest = localInput(new Date(serverNow()), zone)
const today = earliest.slice(0, 10)
const loading = ref(true)
const sending = ref(false)
const issue = ref('')
const fromPost = ref(false)
const picker = ref<InstanceType<typeof PlacePicker>>()
const meal = ref<MealType>('午餐')
const date = ref(today)
const clock = ref('')
const venue = ref('')
const placeId = ref<string | null>(null)
const note = ref('')
const phrases = ['各付各的', '不强求聊天', '门口碰面']
let previous = ''
let key = requestKey()

const ready = computed(
  () => date.value && clock.value && venue.value.trim() && !loading.value && !sending.value,
)
function setMeal(value: MealType) {
  if (value === '不限餐次') return
  meal.value = value
  clock.value = mealHours[value][0]
  if (date.value === today && clock.value <= earliest.slice(11)) date.value = shiftDay(today, 1)
}
function pick(place: Place | null) {
  placeId.value = place?.id || null
  venue.value = place?.name || ''
}
function addPhrase(phrase: string) {
  const message = note.value.trim()
  const updated = message ? message + '，' + phrase : phrase
  if (updated.length <= 100) note.value = updated
}
onMounted(async () => {
  const post = history.state?.mealPost
  const match = history.state?.mealMatch
  const preferred = earliest.slice(11) < '11:45' || earliest.slice(11) >= '17:45' ? '午餐' : '晚餐'
  setMeal(preferred)
  try {
    const url = props.path + '/meal-draft' + (post ? '?post_id=' + encodeURIComponent(post) : '')
    const draft = await api<Draft | null>(url)
    if (!draft) return
    fromPost.value = true
    const sameMatch =
      match?.id === draft.post_id &&
      match.version === draft.version &&
      Date.parse(match.start_at) > serverNow()
    const start = sameMatch ? match.start_at : draft.starts_at
    if (draft.meal_type !== '不限餐次') {
      date.value = today
      setMeal(draft.meal_type)
    }
    if (start) {
      const value = localInput(start, zone)
      date.value = value.slice(0, 10)
      clock.value = value.slice(11)
    }
    placeId.value = draft.place_id
    venue.value = draft.venue
  } catch (error) {
    issue.value = (error as Error).message
  } finally {
    loading.value = false
  }
})
async function send() {
  if (!ready.value) return
  sending.value = true
  issue.value = ''
  try {
    const starts_at = instant(date.value + 'T' + clock.value, zone)
    if (Date.parse(starts_at) <= serverNow()) throw new Error('请选择未来的见面时间')
    const proposal: components['schemas']['MealProposal'] = {
      meal_type: meal.value,
      starts_at,
      venue: venue.value.trim(),
      place_id: placeId.value,
      note: note.value.trim(),
    }
    const body = JSON.stringify(proposal)
    if (previous && previous !== body) key = requestKey()
    previous = body
    await api(props.path + '/meals', { method: 'POST', body, headers: { 'Idempotency-Key': key } })
    emit('refresh')
  } catch (error) {
    issue.value = (error as Error).message
    if (error instanceof ApiError && [404, 409].includes(error.status)) {
      app.toast(error.message, 'error')
      emit('refresh')
    }
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <Modal :model-value="true" title="发张约饭卡" @update:model-value="emit('close')">
    <p v-if="loading" class="muted" role="status">正在查看饭约…</p>
    <form v-else class="proposal" id="meal-proposal" @submit.prevent="send">
      <div class="recipient">
        <Soup :size="18" /><span>只发给 {{ name }}</span
        ><small v-if="fromPost">已带入饭约信息</small>
      </div>
      <MealPicker :model-value="meal" specific @update:model-value="setMeal" />
      <div class="when">
        <label>日期<input type="date" v-model="date" :min="today" required /></label>
        <label>时间<input type="time" v-model="clock" required /></label>
      </div>
      <small v-if="zone !== localZone">按{{ zoneLabel(zone) }}填写</small>
      <div>
        <label for="meal-venue">在哪儿见</label>
        <div class="where">
          <input
            id="meal-venue"
            v-model="venue"
            @input="placeId = null"
            placeholder="店名、路口或碰头地点"
            maxlength="80"
            required
          />
          <button type="button" class="btn sm" @click="picker?.open()"><MapPin :size="16" />选地点</button>
        </div>
      </div>
      <div>
        <label for="meal-note">补一句 <small>选填</small></label>
        <input id="meal-note" v-model="note" maxlength="100" placeholder="比如到门口了告诉我" />
        <div class="suggestions">
          <button
            type="button"
            v-for="phrase in phrases"
            :key="phrase"
            class="chip"
            :disabled="note.includes(phrase) || note.trim().length + phrase.length + 1 > 100"
            @click="addPhrase(phrase)"
          >
            <ArrowUpRight :size="13" />{{ phrase }}
          </button>
        </div>
      </div>
      <p v-if="issue" class="error" role="alert">{{ issue }}</p>
    </form>
    <template #footer
      ><button class="btn primary send-plan" type="submit" form="meal-proposal" :disabled="!ready">
        <Send :size="18" />{{ sending ? '正在发送…' : '发送约饭卡' }}
      </button></template
    >
  </Modal>
  <PlacePicker ref="picker" :model-value="null" public-only modal-only @update:model-value="pick" />
</template>

<style scoped>
.proposal {
  display: grid;
  gap: 16px;
  grid-template-columns: minmax(0, 1fr);
}
.recipient,
.where,
.suggestions {
  display: flex;
  align-items: center;
  gap: 7px;
}
.recipient {
  color: var(--brand-strong);
  font-weight: 700;
  font-size: 14px;
}
.recipient span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.recipient small {
  margin-left: auto;
  white-space: nowrap;
}
.recipient svg {
  flex: none;
}
label {
  display: block;
  font-size: 14px;
  font-weight: 650;
  min-width: 0;
}
small {
  color: var(--muted);
  font-weight: 500;
  font-size: 12px;
}
.when {
  display: grid;
  grid-template-columns: 1.4fr 1fr;
  gap: 9px;
}
input {
  width: 100%;
  margin-top: 6px;
  min-width: 0;
  min-height: 46px;
  font-size: 15px;
  font-weight: 500;
}
.where button {
  flex: none;
  margin-top: 6px;
  min-height: 44px;
  border-color: var(--line);
  color: var(--brand-strong);
  background: var(--soft);
}
.suggestions {
  flex-wrap: wrap;
  margin-top: 6px;
  gap: 5px;
}
.suggestions .chip {
  font-size: 12px;
  min-height: 36px;
  gap: 3px;
  padding: 4px 8px;
}
.send-plan {
  width: 100%;
  min-height: 46px;
}
@media (max-width: 370px) {
  input {
    padding-inline: 7px;
    font-size: 14px;
  }
  .proposal {
    gap: 12px;
  }
  .suggestions .chip {
    padding: 3px 5px;
  }
  .suggestions svg {
    display: none;
  }
}
</style>
