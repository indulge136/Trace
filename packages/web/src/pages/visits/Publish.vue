<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Plus, Trash2 } from 'lucide-vue-next'
import PlacePicker from '@/components/PlacePicker.vue'
import { useApp } from '@/store'
import { api } from '@/api/client'
import { types, useWrite, type Question } from '@/api/visits'
import type { Place, Page } from '@/types'
import { instant, localInput } from '@/time'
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
const zone = ref('Asia/Shanghai')
const waitBudget = ref<number | ''>('')
const time = (minutes: number) => localInput(new Date(Date.now() + minutes * 60000), zone.value)
const start = ref(time(0)),
  end = ref(time(60)),
  due = ref(time(90)),
  planned = ref('')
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
const templates: [string, Question['type'], string][] = [
  ['排队', 'queue', '请数一下当前队伍人数，如亲自排过队请注明实际等候分钟数。'],
  ['菜单', 'menu', '请记录当天的主食和价格，注明现场看到的价目表。'],
  ['通行条件', 'facility', '正门和侧门有无台阶或可通行的坡道？'],
  ['景区开放', 'text', '入口处的告示写了哪些开放时间和预约条件？'],
  ['休息设施', 'facility', '附近有哪些能坐下休息的地方？请说明位置。'],
]
function applyTemplate(type: Question['type'], prompt: string) {
  const q = qs.value.find((q) => !q.prompt)
  if (q) Object.assign(q, { type, prompt })
  else if (qs.value.length < 5) qs.value.push({ ...newQuestion(), type, prompt })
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
function previous() {
  step.value--
  error.value = ''
}
async function next() {
  error.value = ''
  try {
    if (place.value?.kind !== 'place' || place.value.scope !== 'public')
      throw Error('请选择公开的具体门店或景点')
    if (app.config.amap_services && !place.value.amap_linked)
      throw Error('请从高德搜索结果中选择具体门店或景点')
    const begin = instant(start.value, zone.value),
      finish = instant(end.value, zone.value),
      deadline = instant(due.value, zone.value)
    const duration = (Date.parse(finish) - Date.parse(begin)) / 60000,
      buffer = (Date.parse(deadline) - Date.parse(finish)) / 60000
    if (
      duration < 30 ||
      duration > 240 ||
      buffer < 15 ||
      buffer > 60 ||
      Date.parse(finish) - Date.now() <= 900000
    )
      throw Error('观察时段需 30–240 分钟，结束后留 15–60 分钟交付，距离结束需超过 15 分钟')
    if (step.value < 3) {
      step.value++
      window.scrollTo(0, 0)
      return
    }
    const t = await write('/visits', {
      title: title.value,
      place_id: place.value.id,
      questions: qs.value,
      private_rule: privateRule.value,
      max_wait_minutes: (qs.value.some((q) => q.type === 'queue') && waitBudget.value) || null,
      timezone: zone.value,
      starts_at: begin,
      ends_at: finish,
      due_at: deadline,
      planned_visit_at: planned.value ? instant(planned.value, zone.value) : null,
      reward: { unit: 'demo_point', amount: paid.value ? amount.value : 0 },
    })
    if (t) router.replace('/visits/' + t.id)
  } catch (e) {
    error.value = (e as Error).message
  }
}
</script>
<template>
  <form class="page visits stack" @submit.prevent="next">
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
    <div v-if="step === 1" class="card stack">
      <h2>请人去哪里看看？</h2>
      <PlacePicker
        v-model="place"
        public-only
        :amap-only="app.config.amap_services"
        :placeholder="app.config.amap_services ? '高德搜索门店或景点' : '选择门店或景点'"
      />
      <p v-if="app.config.amap_services && place && !place.amap_linked" class="small muted">
        该地点尚未关联高德。请点击上方地点，搜索并核对实际门店。
      </p>
      <div v-if="related.length" class="v-note">
        <b>这里已有相关问答</b
        ><RouterLink
          v-for="item in related"
          :key="item.id"
          class="v-link"
          target="_blank"
          :to="'/questions/' + item.id"
          >{{ item.body.slice(0, 60) }} ↗</RouterLink
        >
      </div>
      <label
        >标题<input v-model.trim="title" required maxlength="60" placeholder="一句话描述你想确认的事"
      /></label>
      <label
        >目的地时区<input v-model="zone" required list="visit-zones" /><datalist id="visit-zones">
          <option>Asia/Shanghai</option>
          <option>Asia/Tokyo</option>
          <option>Asia/Bangkok</option>
        </datalist></label
      >
      <div class="v-grid">
        <label>观察开始<input v-model="start" type="datetime-local" required /></label
        ><label>观察结束<input v-model="end" type="datetime-local" required /></label>
        <label>最迟提交报告<input v-model="due" type="datetime-local" required /></label
        ><label>计划到访 · 仅自己可见<input v-model="planned" type="datetime-local" /></label>
      </div>
      <p class="muted small">观察 30 分钟至 4 小时，另留 15–60 分钟整理报告。观察结束前 15 分钟停止接单。</p>
    </div>
    <template v-if="step === 2"
      ><div class="row wrap">
        <button
          type="button"
          v-for="[label, type, prompt] in templates"
          :key="label"
          class="btn sm"
          @click="applyTemplate(type, prompt)"
        >
          ＋ {{ label }}
        </button>
      </div>
      <div v-for="(q, i) in qs" :key="q.id" class="card stack">
        <div class="between">
          <h3>问题 {{ i + 1 }}</h3>
          <button type="button" v-if="qs.length > 1" aria-label="删除问题" @click="qs.splice(i, 1)">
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
          v-model="q.alternative"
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
      <label v-if="qs.some((q) => q.type === 'queue')" class="card"
        >可接受的最长等待时间（分钟）· 仅自己可见
        <input
          type="number"
          v-model.number="waitBudget"
          min="1"
          max="240"
          placeholder="可选，仅与实测等候时间比较"
        />
      </label>
      <label class="card"
        >什么情况会让你改变计划？仅自己可见<input
          v-model="privateRule"
          maxlength="160"
          placeholder="例如超过 20 分钟就换店" /></label
    ></template>
    <template v-if="step === 3">
      <div class="card stack v-summary">
        <span class="v-tag">公开预览</span>
        <h2>{{ title }}</h2>
        <b>{{ place?.name }}</b>
        <p>
          观察 {{ start.replace('T', ' ') }} 至 {{ end.replace('T', ' ') }}<br />交付
          {{ due.replace('T', ' ') }} · {{ zone }}
        </p>
        <div v-for="(q, i) in qs" :key="q.id">
          {{ i + 1 }}. {{ q.prompt }}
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
    <p v-if="error" class="v-error" role="alert">{{ error }}</p>
    <div class="row v-actions">
      <button v-if="step > 1" class="btn" type="button" @click="previous">上一步</button
      ><button class="btn primary grow" type="submit" :disabled="busy">
        {{ step === 3 ? '确认发布' : '下一步' }}
      </button>
    </div>
  </form>
</template>
