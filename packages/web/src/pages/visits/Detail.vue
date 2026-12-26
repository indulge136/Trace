<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ClipboardCheck, Coins, HeartHandshake, LockKeyhole, MapPinned } from 'lucide-vue-next'
import VisitPlace from './VisitPlace.vue'
import VisitSchedule from './VisitSchedule.vue'
import VisitThanks from './VisitThanks.vue'
import { zoneLabel } from './timing'
import GeoMap from '@/components/GeoMap.vue'
import { api, mediaUrl } from '@/api/client'
import { type Visit, type Answer, format, sources, useWrite, statusLabel, visitPin } from '@/api/visits'
import { useApp } from '@/store'
const route = useRoute(),
  router = useRouter(),
  app = useApp(),
  { write, error, busy } = useWrite()
const admin = route.path.startsWith('/admin/')
const back = admin ? '/admin/visits' : '/visits'
const url = (admin ? '/admin/visit-disputes/' : '/visits/') + route.params.id
const t = ref<Visit>(),
  independent = ref(false),
  mode = ref(''),
  reason = ref(''),
  selected = ref<string[]>([])
const mapCenter = ref<[number, number]>()
const serverTime = ref(0)
const checkInReady = computed(
  () =>
    t.value &&
    serverTime.value >= Date.parse(t.value.starts_at) &&
    serverTime.value < Date.parse(t.value.ends_at),
)
const choice = ref(''),
  outcome = ref('unknown'),
  checks = ref<Record<string, string>>({})
const outcomes: Record<string, string> = {
  unknown: '无法核对',
  same: '现场一致',
  changed: '现场已变化',
  conflict: '与同期证据冲突',
}
const labels: Record<string, string> = {
  ...statusLabel,
  decision: '已反馈',
  thanks: '寄出回信',
  'withdraw-thanks': '已收回回信',
  assign: '已分派',
  escalate: '已提醒管理员',
  release: '已重新开放',
}
const nextLabel: Record<string, string> = {
  open: '接单截止',
  claimed: '到场截止',
  observing: '交付截止',
  revision: '补充截止',
  submitted: '自动验收',
  disputed: '预计处理',
}
const points: Record<string, string> = { paid: '已发放', reserved: '预留中', refunded: '已退回' }
const can = (key: string) => t.value?.allowed_actions.includes(key)
const fmt = (at?: string | null) => format(at, t.value?.timezone)
const order = computed(() =>
  [...(t.value?.questions ?? [])].sort((a, b) => Number(b.priority) - Number(a.priority)),
)
function stale(a: Answer) {
  const q = t.value!.questions.find((x) => x.id === a.question_id)!
  const ttl = { queue: 30, traffic: 120, menu: 10080, stock: 60, facility: 43200, text: 1440 }[q.type]
  if (!a.observed_at) return ''
  const target = t.value?.planned_visit_at
  if (target && fmt(target).slice(0, 10) !== fmt(a.observed_at).slice(0, 10))
    return '到访日期不同，请临行前复查'
  if (Math.max(Date.now(), Date.parse(target || '') || 0) - Date.parse(a.observed_at) >= ttl * 60000)
    return '距观察时间较久，建议复查'
  return ''
}
let timer = 0
async function load(silent = false) {
  if (busy.value) return
  try {
    const item = await api<Visit>(url)
    if (busy.value || item.version < (t.value?.version ?? 0)) return
    serverTime.value = Date.parse(item.server_now)
    if (!silent || item.version !== t.value?.version || item.restricted !== t.value?.restricted) {
      t.value = item
      choice.value = item.decision?.choice || ''
      outcome.value = item.decision?.outcome || 'unknown'
      checks.value = item.decision?.checks || {}
      mode.value = ''
    } else if (t.value) {
      t.value.place_photo_id = item.place_photo_id
    }
    if (!silent) error.value = ''
  } catch (e) {
    error.value = (e as Error).message
    t.value = undefined
  }
}
onMounted(() => {
  load()
  if (!admin)
    timer = window.setInterval(() => {
      if (!document.hidden) load(true)
    }, 20000)
})
onBeforeUnmount(() => clearInterval(timer))
async function send(action: string, data: unknown = {}) {
  if (!t.value) return
  if (!app.requireLogin()) return
  if (['cancel', 'release'].includes(action) && !(await app.confirm('确认放弃本次委托？此操作不能撤销。')))
    return
  if (
    action === 'withdraw-thanks' &&
    !(await app.confirm('收回后，双方都无法再查看这封信，也无法再次寄出。确认收回吗？'))
  )
    return
  const result = await write(url + '/' + action, data, t.value, action === 'decision' ? 'PUT' : 'POST')
  if (!result) return
  if (admin) {
    app.toast('裁决已记录')
    router.replace(back)
    return
  }
  serverTime.value = Date.parse(result.server_now)
  t.value = result
  mode.value = ''
  reason.value = ''
  selected.value = []
  if (action === 'decision') app.toast('已保存行程反馈')
  if (action === 'thanks') app.toast('回信已寄出')
  if (action === 'withdraw-thanks') app.toast('回信已收回')
  if (action === 'review' && result.status === 'accepted') {
    await nextTick()
    document.getElementById('visit-thanks')?.scrollIntoView({ block: 'nearest' })
  }
}
function locate() {
  if (!navigator.geolocation) {
    error.value = '设备无法定位，请直接开始观察'
    return
  }
  navigator.geolocation.getCurrentPosition(
    ({ coords }) =>
      send('check-in', { lat: coords.latitude, lon: coords.longitude, accuracy: coords.accuracy }),
    () => (error.value = '无法定位，可直接开始观察并描述现场细节'),
    { timeout: 8000 },
  )
}
</script>
<template>
  <section class="page stack visits">
    <div class="between mobile-toolbar">
      <strong class="only-mobile">{{ admin ? '互助争议' : '互助详情' }}</strong>
      <RouterLink class="v-link only-desktop" :to="back">‹ {{ admin ? '争议队列' : '帮我看看' }}</RouterLink
      ><button class="v-link" @click="load()">刷新</button>
    </div>
    <template v-if="t">
      <div class="card stack v-summary request-info">
        <div class="between wrap">
          <span class="v-tag" :data-status="t.status">{{ statusLabel[t.status] }}</span>
          <strong v-if="!t.reward.amount" class="v-tag">免费互助</strong>
          <strong v-else class="v-amount">
            <Coins :size="16" />{{ t.reward.amount }} 积分 · {{ points[t.reward.status] }}
          </strong>
        </div>
        <h1>{{ t.title }}</h1>
        <p v-if="t.restricted">权限发生变化，现场材料已隐藏。未结案的委托由管理员复核。</p>
        <template v-else>
          <div class="between">
            <VisitPlace :place="t.place" @locate="mapCenter = $event" />
            <button v-if="mapCenter" class="v-link" @click="mapCenter = undefined">收起地图</button>
          </div>
          <div v-if="mapCenter" class="v-detail-map">
            <GeoMap :points="[visitPin(t)]" :active="t.id" :center="mapCenter" :zoom="16" instant-zoom />
          </div>
          <p v-if="t.place.sample_poi" class="small muted">
            高德地图 · {{ t.place.description }}<br />示例委托，配图仅作示意，未核实商家现场情况。
          </p>
          <RouterLink v-else-if="mapCenter" class="v-link" :to="'/places/' + t.place.id"
            >查看地点详情</RouterLink
          >
        </template>
        <VisitSchedule
          :start="fmt(t.starts_at)"
          :end="fmt(t.ends_at)"
          :due="fmt(t.due_at)"
          :zone="t.timezone"
          :action="nextLabel[t.status]"
          :next="t.next_action_at ? fmt(t.next_action_at) : ''"
        />
        <p v-if="['open', 'claimed', 'observing', 'submitted'].includes(t.status)" class="small muted">
          {{ t.reward.amount ? '模拟积分不可提现，结论好坏不影响报酬。' : '免费互助，无需支付积分。' }}交付后
          24 小时无异议自动验收。
        </p>
      </div>
      <VisitThanks
        v-if="t.thanks_body || can('thanks')"
        :task="t"
        :error="error"
        :busy="busy"
        @send="send('thanks', { body: $event })"
        @withdraw="send('withdraw-thanks')"
      />
      <div v-if="t.questions.length" class="card stack v-checklist">
        <h2><ClipboardCheck :size="18" /> 现场清单</h2>
        <div v-for="(q, index) in order" :key="q.id" class="check-item">
          <span :class="{ priority: q.priority }">{{ index + 1 }}</span>
          <div>
            <b v-if="q.priority" class="v-tag">关键</b> {{ q.prompt }}
            <p class="small muted">
              {{
                q.evidence === 'detail'
                  ? '用文字描述现场细节'
                  : '附现场图，禁拍或闭店时可改为：' + q.alternative
              }}
            </p>
          </div>
        </div>
        <div
          v-if="t.role === 'owner' && (t.private_rule || t.planned_visit_at || t.max_wait_minutes)"
          class="v-note"
        >
          <strong><LockKeyhole :size="14" /> 仅你可见</strong>
          <p v-if="t.private_rule">{{ t.private_rule }}</p>
          <p v-if="t.max_wait_minutes">最多等待 {{ t.max_wait_minutes }} 分钟</p>
          <span v-if="t.planned_visit_at">计划到访 {{ fmt(t.planned_visit_at) }}</span>
        </div>
      </div>
      <div v-if="t.revision?.reason" class="v-note">补充要求：{{ t.revision.reason }}</div>
      <div v-for="r in t.reports" :key="r.edition" class="card stack">
        <h2>
          {{ r.edition === 1 ? '现场报告' : '补充报告' }}
          <small class="muted">{{ fmt(r.submitted_at) }} 提交</small>
        </h2>
        <p class="muted small">{{ t.proximity }} · 仅供参考，现场情况可能变化</p>
        <div v-for="ans in r.answers" :key="ans.question_id" class="stack v-answer">
          <b>{{ t.questions.find((q) => q.id === ans.question_id)?.prompt }}</b>
          <div class="small">
            <span class="v-tag">{{ sources[ans.source] }}</span> {{ fmt(ans.observed_at) }} ·
            {{ zoneLabel(t.timezone) }}
          </div>
          <p>{{ ans.body }}</p>
          <p v-if="ans.minutes != null">实测等候 {{ ans.minutes }} 分钟</p>
          <p
            v-if="
              t.max_wait_minutes && t.questions.some((q) => q.id === ans.question_id && q.type === 'queue')
            "
            class="v-note"
          >
            {{
              ans.minutes == null
                ? '未实测等候时间，无法判断是否超时'
                : ans.minutes > t.max_wait_minutes
                  ? '超过你的时间预算 ' + (ans.minutes - t.max_wait_minutes) + ' 分钟'
                  : '此次观察在你的时间预算内'
            }}
          </p>
          <p v-if="stale(ans)" class="v-warn">{{ stale(ans) }}</p>
          <div class="row wrap" v-if="ans.media_ids.length">
            <a v-for="id in ans.media_ids" :key="id" :href="mediaUrl(id)" target="_blank" rel="noopener"
              ><img class="v-photo" :src="mediaUrl(id, true)" alt="现场照片"
            /></a>
          </div>
        </div>
      </div>
      <div v-if="t.dispute" class="card stack">
        <h3>争议记录</h3>
        <p>{{ t.dispute.reason }}</p>
        <p>{{ t.dispute.explanation || '等待人工复核。' }}</p>
      </div>
      <div v-if="can('claim')" class="card stack">
        <h3><HeartHandshake :size="19" /> 接单前确认</h3>
        <p class="small muted">
          {{
            serverTime < Date.parse(t.starts_at)
              ? '请在观察开始后 15 分钟内签到。'
              : '请在接单后 15 分钟内签到。'
          }}
          逾时会重新开放接单。无需消费，遇到禁拍可按约提供替代细节。
        </p>
        <label class="row"><input type="checkbox" v-model="independent" />我与商家没有利益关系</label>
        <button class="btn primary" :disabled="busy || !independent" @click="send('claim', { independent })">
          {{ t.reward.amount ? '顺路接单' : '我来帮忙' }}
        </button>
      </div>
      <div v-if="can('check-in')" class="card stack">
        <h3><MapPinned :size="18" /> 到场签到</h3>
        <p v-if="!checkInReady" class="v-note">
          观察时间为 {{ fmt(t.starts_at) }} 至 {{ fmt(t.ends_at) }}，进入时段后可在现场签到。
        </p>
        <p class="small muted">在现场开始观察即可。自愿定位仅核对距离，不保存坐标。</p>
        <div class="row wrap">
          <button class="btn primary" :disabled="busy || !checkInReady" @click="send('check-in')">
            开始观察</button
          ><button class="btn" :disabled="busy || !checkInReady" @click="locate">定位并开始</button>
        </div>
      </div>
      <div v-if="can('decision')" class="card stack">
        <h3>这份报告帮你决定了吗？</h3>
        <p class="muted small">自愿反馈，仅自己可见，不影响验收。</p>
        <select aria-label="行程决定" v-model="choice">
          <option value="">请选择</option>
          <option value="keep">按原计划出行</option>
          <option value="change">换地点或改时间</option>
          <option value="cancel">取消行程</option>
          <option value="unsure">仍无法决定</option>
        </select>
        <label
          >到访后核对<select v-model="outcome">
            <option v-for="(label, k) in outcomes" :key="k" :value="k">{{ label }}</option>
            <option value="skipped">据此改去别处，未到访</option>
          </select></label
        >
        <template v-if="outcome !== 'skipped' && outcome !== 'unknown'"
          ><label v-for="q in t.questions" :key="q.id"
            >{{ q.prompt
            }}<select v-model="checks[q.id]">
              <option v-for="(label, k) in outcomes" :key="k" :value="k">{{ label }}</option>
            </select></label
          ></template
        >
        <button
          class="btn"
          :disabled="busy || !choice"
          @click="
            send('decision', {
              choice,
              outcome,
              checks: ['unknown', 'skipped'].includes(outcome) ? {} : checks,
            })
          "
        >
          保存反馈
        </button>
      </div>
      <details v-if="t.timeline?.length" class="card">
        <summary>进度记录</summary>
        <div v-for="(e, i) in t.timeline" :key="i" class="between small">
          <span>{{ labels[e.action] || e.action }}</span
          >{{ fmt(e.at) }}
        </div>
      </details>
      <div v-if="mode || can('resolve')" class="card stack">
        <h3>{{ mode === 'revision' ? '选择需补充的原题（限一次）' : admin ? '人工裁决' : '发起争议' }}</h3>
        <template v-if="mode === 'revision'"
          ><label class="row" v-for="q in t.questions" :key="q.id"
            ><input v-model="selected" type="checkbox" :value="q.id" />{{ q.prompt }}</label
          >
          <p class="small muted">
            请在已有事实范围内补充，不得加题或要求再次到场。2 小时未补充转人工。
          </p></template
        >
        <textarea v-model.trim="reason" maxlength="500" placeholder="请说明具体原因" />
        <div class="row wrap" v-if="admin">
          <button
            v-for="verdict in ['accept', 'reject']"
            :key="verdict"
            class="btn"
            :disabled="!reason || busy"
            @click="send('resolve', { reason, verdict })"
          >
            {{
              verdict === 'accept'
                ? t.reward.amount
                  ? '全额发放'
                  : '通过验收'
                : t.reward.amount
                  ? '全额退回'
                  : '不通过验收'
            }}
          </button>
        </div>
        <div class="row" v-else>
          <button class="btn" @click="mode = ''">取消</button
          ><button
            class="btn primary"
            :disabled="busy || !reason"
            @click="
              mode === 'revision'
                ? send('review', { reason, action: 'request_revision', question_ids: selected })
                : send('disputes', { reason })
            "
          >
            提交
          </button>
        </div>
      </div>
      <div class="row wrap v-actions" v-else-if="can('cancel') || can('disputes')">
        <button v-if="can('cancel')" class="btn" :disabled="busy" @click="send('cancel')">撤销委托</button>
        <button v-if="can('release')" class="btn" :disabled="busy" @click="send('release')">放弃接单</button>
        <button v-if="can('disputes')" class="v-link" @click="mode = 'dispute'">申请争议</button>
        <button v-if="can('request_revision')" class="btn" @click="mode = 'revision'">要求补充</button>
        <RouterLink v-if="can('reports')" class="btn primary grow" :to="url + '/report'">填写报告</RouterLink>
        <button
          v-if="can('accept')"
          class="btn primary grow"
          :disabled="busy"
          @click="send('review', { action: 'accept' })"
        >
          确认验收
        </button>
      </div></template
    >
    <p v-if="error" role="alert" class="v-error">{{ error }}</p>
  </section>
</template>
<style scoped>
.request-info {
  gap: 10px;
}
.request-info h1 {
  font-size: clamp(20px, 4.5vw, 24px);
}
.v-checklist {
  gap: 12px;
}
.v-checklist h2 {
  font-size: 17px;
}
h2 svg,
h3 svg {
  color: var(--brand);
}
.check-item {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}
.check-item + .check-item {
  border-top: 1px dashed var(--line);
  padding-top: 12px;
}
.check-item p {
  margin-top: 5px;
}
.check-item > span {
  flex: none;
  background: var(--soft);
  color: var(--brand-strong);
  width: 23px;
  text-align: center;
  font-weight: 750;
  font-size: 14px;
  border-radius: 50%;
}
.check-item .priority {
  background: #fff1bd;
  color: #80500b;
}
</style>
