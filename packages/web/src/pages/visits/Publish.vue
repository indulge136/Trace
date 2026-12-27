<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Accessibility,
  Armchair,
  ListChecks,
  LockKeyhole,
  MapPin,
  Music2,
  Plus,
  Store,
  Trash2,
  UsersRound,
  Utensils,
} from 'lucide-vue-next'
import PlacePicker from '@/components/PlacePicker.vue'
import { useApp } from '@/store'
import { api } from '@/api/client'
import { types, useWrite, type Question } from '@/api/visits'
import type { Place, Page } from '@/types'
import { quickTiming, visitTimes } from './timing'
import VisitTimePicker from './VisitTimePicker.vue'
import VisitSchedule from './VisitSchedule.vue'
const app = useApp()
const route = useRoute(),
  router = useRouter(),
  { write, error, busy } = useWrite()
const place = ref<Place | null>(null),
  step = ref(1),
  title = ref(''),
  privateRule = ref(''),
  paid = ref(false),
  amount = ref(8),
  balance = ref(0)
const timing = ref({ ...quickTiming(), planned: '' })
const waitBudget = ref<number | ''>('')
const related = ref<{ id: string; body: string }[]>([])
const newQuestion = (): Question => ({
  id: Math.random().toString(36).slice(2),
  prompt: '',
  type: 'text',
  priority: false,
  evidence: 'detail',
  alternative: '',
})
const qs = ref([newQuestion()])
const starters = [
  {
    label: '排队',
    icon: UsersRound,
    type: 'queue',
    title: '现在排队要等多久？',
    prompt: '现在前面有多少人或几桌？如果你也排了队，实际等了多久？',
  },
  {
    label: '无障碍',
    icon: Accessibility,
    type: 'facility',
    title: '坐轮椅从哪个入口进更方便？',
    prompt: '入口有台阶吗？附近的坡道或电梯在哪里，现在能用吗？',
  },
  {
    label: '有无座位',
    icon: Armchair,
    type: 'facility',
    title: '附近有能坐下歇脚的地方吗？',
    prompt: '哪边有长椅或休息区？现在还有空位吗？',
  },
  {
    label: '营业情况',
    icon: Store,
    type: 'text',
    title: '今天还开着吗？',
    prompt: '现在能进去吗？门口有没有写今天的开放时间或临时安排？',
  },
  {
    label: '现场活动',
    icon: Music2,
    type: 'text',
    title: '现场活动还在继续吗？',
    prompt: '现在进行到哪里了？能看到结束时间和具体参加方式吗？',
  },
  {
    label: '菜单价格',
    icon: Utensils,
    type: 'menu',
    title: '今天有什么吃的，大概多少钱？',
    prompt: '请看看今天的菜单，主食有哪些、分别多少钱？',
  },
] as const
const extras = [
  { label: '通行条件', type: 'facility', prompt: '正门和侧门有无台阶或可通行的坡道？' },
  { label: '景区开放', type: 'text', prompt: '入口处的告示写了哪些开放时间和预约条件？' },
  { label: '库存', type: 'stock', prompt: '现场还有哪些款式可以选？售罄的什么时候补货？' },
  { label: '客流', type: 'traffic', prompt: '现在人多吗？最拥挤的地方在哪里？' },
] as const
const examples = [...starters, ...extras]
let previousStarter: (typeof starters)[number] | undefined
let starterId = ''
const chosen = (prompt: string) => qs.value.some((q) => q.prompt.trim() === prompt)
function addExample({ type, prompt }: Pick<Question, 'type' | 'prompt'>) {
  const existing = qs.value.find((q) => q.prompt.trim() === prompt)
  if (existing) return existing
  const blank = qs.value.find((q) => !q.prompt.trim())
  if (blank) return Object.assign(blank, { type, prompt })
  if (qs.value.length >= 5) {
    error.value = '每次最多 5 个问题，可在下一步编辑已有问题'
    return
  }
  const next = { ...newQuestion(), type, prompt }
  qs.value.push(next)
  return next
}
function chooseStarter(item: (typeof starters)[number]) {
  error.value = ''
  const previous = previousStarter
  const original = qs.value.find((q) => q.id === starterId)
  const alreadyAdded = chosen(item.prompt)
  // Only replace a suggestion while every field is still as we supplied it.
  if (
    previous &&
    original &&
    original.prompt === previous.prompt &&
    original.type === previous.type &&
    !original.priority &&
    original.evidence === 'detail' &&
    !original.alternative &&
    !alreadyAdded
  ) {
    Object.assign(original, { type: item.type, prompt: item.prompt })
  } else if (!alreadyAdded) {
    const added = addExample(item)
    if (!added) return
    starterId = added.id
  } else if (previous !== item) {
    starterId = ''
  }
  if (!title.value || title.value === previous?.title) title.value = item.title
  previousStarter = item
}
onMounted(async () => {
  try {
    if (route.query.place_id) place.value = await api<Place>('/places/' + route.query.place_id)
    balance.value = (await api<{ available: number }>('/visits/wallet')).available
  } catch (e) {
    error.value = (e as Error).message
  }
})
watch(place, async (p) => {
  related.value = []
  if (p?.kind !== 'place') return
  try {
    const data = await api<Page<{ id: string; body: string }>>('/questions?limit=3&node_id=' + p.id)
    if (p.id === place.value?.id) related.value = data.items
  } catch {
    error.value = '已有问答暂时无法加载，请稍后再试'
  }
})
function goToStep(nextStep: number) {
  error.value = ''
  step.value = nextStep
  window.scrollTo(0, 0)
}
async function next() {
  if (busy.value) return
  error.value = ''
  let times
  try {
    if (place.value?.kind !== 'place' || place.value.scope !== 'public')
      throw Error('请选择公开的具体门店或景点')
    if (app.config.amap_services && !place.value.amap_linked)
      throw Error('请从高德搜索结果中选择具体门店或景点')
    if (!title.value.trim()) throw Error('请写一句你想确认的事')
    times = visitTimes(timing.value)
  } catch (e) {
    if (step.value !== 1) goToStep(1)
    error.value = (e as Error).message
    return
  }
  if (step.value === 1) return goToStep(2)
  const prompts = qs.value.map((q) => q.prompt.trim())
  if (prompts.includes('') || new Set(prompts).size < prompts.length) {
    goToStep(2)
    error.value = '请补全现场问题，并合并重复的提问'
    return
  }
  if (qs.value.some((q) => q.evidence === 'photo_or_detail' && !q.alternative.trim())) {
    goToStep(2)
    error.value = '请补上无法拍照时可以提供的现场细节'
    return
  }
  if (step.value === 2) return goToStep(3)
  const t = await write('/visits', {
    title: title.value,
    place_id: place.value.id,
    questions: qs.value.map((q) => ({ ...q, alternative: q.evidence === 'detail' ? '' : q.alternative })),
    private_rule: privateRule.value,
    max_wait_minutes: (qs.value.some((q) => q.type === 'queue') && waitBudget.value) || null,
    ...times,
    reward: { unit: 'demo_point', amount: paid.value ? amount.value : 0 },
  })
  if (t) router.replace('/visits/' + t.id)
}
</script>
<template>
  <form class="page visits stack new-visit" @input="error = ''" @submit.prevent="next">
    <RouterLink class="v-link only-desktop" to="/visits">‹ 帮我看看</RouterLink>
    <header class="mobile-toolbar"><h1>发起求助</h1></header>
    <ol class="v-steps" aria-label="发布进度">
      <li
        v-for="(s, i) in ['地点与时间', '现场问题', '互助方式']"
        :key="s"
        :class="{ on: step >= i + 1 }"
        :aria-current="step === i + 1 ? 'step' : undefined"
      >
        <b>{{ i + 1 }}</b
        >{{ s }}
      </li>
    </ol>
    <div v-if="step === 1" class="card stack ask-place">
      <h3>请人去哪里看看？</h3>
      <PlacePicker
        v-model="place"
        public-only
        :amap-only="app.config.amap_services"
        :placeholder="app.config.amap_services ? '高德搜索门店或景点' : '选择门店或景点'"
      />
      <p v-if="app.config.amap_services && place && !place.amap_linked" class="small muted">
        该地点尚未关联高德。请点击上方地点，搜索并核对实际门店。
      </p>
      <details v-if="related.length" class="v-note">
        <summary>这个地点的相关问答</summary>
        <RouterLink
          v-for="item in related"
          :key="item.id"
          class="v-link"
          target="_blank"
          :to="'/questions/' + item.id"
          >{{ item.body.slice(0, 60) }} ↗</RouterLink
        >
      </details>
      <div class="request-title">
        <h3>你想确认什么？</h3>
        <input
          v-model.trim="title"
          aria-label="求助标题"
          required
          maxlength="60"
          placeholder="一句话描述你想确认的事"
        />
        <div class="starters" role="group" aria-label="常见问题">
          <button
            type="button"
            v-for="item in starters"
            :key="item.label"
            :aria-pressed="chosen(item.prompt)"
            @click="chooseStarter(item)"
          >
            <component :is="item.icon" :size="17" />{{ item.label }}
          </button>
        </div>
        <p v-if="qs.some((q) => q.prompt)" class="selected-prompts small" aria-live="polite">
          <ListChecks :size="15" /> 已带入 {{ qs.filter((q) => q.prompt).length }} 个现场问题，下一步可编辑
        </p>
      </div>
    </div>
    <VisitTimePicker v-if="step === 1" v-model="timing" />
    <template v-if="step === 2">
      <div class="card stack visit-context">
        <div class="between">
          <h3>{{ title }}</h3>
          <span class="small muted">{{ qs.length }} / 5 题</span>
        </div>
        <p class="small muted">
          <MapPin :size="14" /> {{ place?.name }} · {{ timing.start.replace('T', ' ').slice(5) }}
        </p>
        <details>
          <summary class="v-link"><Plus :size="15" />从常见问题中添加</summary>
          <div class="row wrap templates">
            <button
              type="button"
              v-for="item in examples"
              :key="item.label"
              class="btn sm"
              :disabled="chosen(item.prompt) || (qs.length === 5 && qs.every((q) => q.prompt))"
              @click="addExample(item)"
            >
              {{ chosen(item.prompt) ? '已加' : '＋' }} {{ item.label }}
            </button>
          </div>
        </details>
      </div>
      <div v-for="(q, i) in qs" :key="q.id" class="card stack">
        <div class="between">
          <h3>问题 {{ i + 1 }}</h3>
          <button
            type="button"
            v-if="qs.length > 1"
            class="icon-btn"
            aria-label="删除问题"
            @click="qs.splice(i, 1)"
          >
            <Trash2 :size="17" />
          </button>
        </div>
        <textarea v-model.trim="q.prompt" placeholder="希望对方在现场确认什么？" required maxlength="120" />
        <div class="v-grid">
          <label
            >内容类型<select v-model="q.type">
              <option v-for="(label, k) in types" :key="k" :value="k">{{ label }}</option>
            </select></label
          >
          <label
            >完成凭据<select v-model="q.evidence">
              <option value="detail">文字描述现场细节</option>
              <option value="photo_or_detail">现场照片，禁拍可替代</option>
            </select></label
          >
        </div>
        <input
          v-if="q.evidence === 'photo_or_detail'"
          v-model.trim="q.alternative"
          maxlength="120"
          required
          placeholder="若禁拍或关门，怎样描述也算完成？"
        />
        <label class="row"
          ><input
            type="checkbox"
            :checked="q.priority"
            @change="qs.forEach((x) => (x.priority = x === q && !x.priority))"
          />最影响决定的问题</label
        >
      </div>
      <button type="button" v-if="qs.length < 5" class="btn" @click="qs.push(newQuestion())">
        <Plus :size="16" />再加一题
      </button>
      <div class="stack private-fields">
        <h3><LockKeyhole :size="14" /> 仅自己可见 · 选填</h3>
        <label v-if="qs.some((q) => q.type === 'queue')"
          >最长愿意等多久？（分钟）
          <input
            type="number"
            v-model.number="waitBudget"
            min="1"
            max="240"
            placeholder="收到实测等候时间后帮你比较"
          />
        </label>
        <label
          >什么情况会让你改变计划？<input
            v-model.trim="privateRule"
            maxlength="160"
            placeholder="例如超过 20 分钟就换店"
        /></label>
      </div>
    </template>
    <template v-if="step === 3">
      <div class="card stack v-summary">
        <span class="v-tag">公开预览</span>
        <h2>{{ title }}</h2>
        <p class="v-place"><MapPin :size="15" /> {{ place?.name }}</p>
        <VisitSchedule :start="timing.start" :end="timing.end" :due="timing.due" :zone="timing.zone" />
        <div v-for="(q, i) in qs" :key="q.id">
          <span v-if="q.priority" class="v-tag">关键</span> {{ i + 1 }}. {{ q.prompt }}
          <p class="muted small">
            {{ q.evidence === 'detail' ? '文字细节' : '需图，替代要求：' + q.alternative }}
          </p>
        </div>
        <p class="v-note">
          不发布私人行程、联系方式，不要求消费、偷拍、跟踪个人或指定好评。接单后不能单方取消或追加问题。
        </p>
      </div>
      <div class="card stack">
        <h3>想请大家怎么帮忙？</h3>
        <div class="row" role="group" aria-label="互助方式">
          <button
            type="button"
            class="btn grow"
            :class="{ on: !paid }"
            :aria-pressed="!paid"
            @click="paid = false"
          >
            免费互助
          </button>
          <button
            type="button"
            class="btn grow"
            :class="{ on: paid }"
            :aria-pressed="paid"
            @click="paid = true"
          >
            积分悬赏
          </button>
        </div>
        <p v-if="!paid" class="muted">
          请路过的人顺手帮个忙，不花积分。收到回复后，请记得确认。交付后 24 小时无异议自动验收。
        </p>
        <label v-if="paid"
          >模拟赏金（1–20 积分，可用 {{ balance }}）<input
            v-model.number="amount"
            type="number"
            required
            min="1"
            max="20"
        /></label>
        <p v-if="paid">
          发布预留 {{ amount }} 分，验收后对方获得
          {{ amount }} 分。积分不可提现。无人接单或接单前撤销将全额退回，交付后 24
          小时无异议自动验收。关门和负面结论按约完成同样有效。
        </p>
      </div>
    </template>
    <div class="v-actions">
      <p v-if="error" class="v-error" role="alert">{{ error }}</p>
      <div class="row">
        <button v-if="step > 1" class="btn" type="button" @click="goToStep(step - 1)" :disabled="busy">
          上一步</button
        ><button class="btn primary grow" type="submit" :disabled="busy">
          {{ step === 3 ? '确认发布' : '下一步' }}
        </button>
      </div>
    </div>
  </form>
</template>
<style scoped>
.new-visit {
  gap: 12px;
}
.ask-place,
.request-title,
.visit-context {
  gap: 11px;
}
.ask-place .v-note {
  padding: 8px 12px;
  font-size: 13px;
}
.ask-place .v-note a {
  font-size: 13px;
  padding-block: 4px;
}
.request-title {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
}
.starters {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7px;
}
.starters button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 7px 4px;
  min-height: 40px;
  font-size: 13px;
  background: #f7faf6;
  border: 1px solid var(--line);
  border-radius: 12px;
  transition:
    background-color 0.17s,
    border-color 0.17s,
    transform 0.17s;
}
.starters svg {
  color: var(--brand);
}
.starters button:nth-child(3n) svg {
  color: #b56a10;
}
.starters button:nth-child(3n + 2) svg {
  color: #4377ae;
}
.starters button:active {
  transform: scale(0.95);
}
.starters [aria-pressed='true'] {
  color: var(--brand-strong);
  background: var(--soft);
  border-color: var(--leaf);
  font-weight: 650;
}
.selected-prompts {
  color: var(--brand);
}
.visit-context {
  gap: 6px;
}
.visit-context span {
  flex: none;
}
.templates {
  margin-top: 12px;
}
.private-fields {
  background: var(--bg);
  padding: 12px 16px;
  gap: 12px;
  border-radius: 16px;
  border: 1px solid var(--line);
}
.private-fields h3 {
  color: var(--muted);
  font-size: 14px;
}
.v-actions {
  margin-top: -4px;
}
.v-actions .v-error {
  position: static;
  margin-bottom: 8px;
}
@media (min-width: 900px) {
  .v-actions {
    position: sticky;
    bottom: 0;
    padding-block: 12px 16px;
    background: var(--bg);
  }
}
@media (min-width: 760px) {
  .starters {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
}
@media (max-width: 365px) {
  .starters {
    gap: 4px;
  }
  .starters button {
    font-size: 12px;
    gap: 3px;
  }
}
</style>
