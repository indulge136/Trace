<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Heart, LockKeyhole, MapPin, RefreshCw } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api } from '@/api/client'
import GeoMap from '@/components/GeoMap.vue'
import { useAtlas } from './state'

type Data = components['schemas']['Overlap']
type Match = Data['matches'][number]
const a = useAtlas()
const path = a.root + '/overlap'
const data = ref<Data>(),
  draft = ref<string[]>([]),
  query = ref(''),
  active = ref('')
const busy = ref(false),
  editing = ref(false),
  error = ref('')
let generation = 0,
  timer = 0
const options = computed(
  () => data.value?.candidates.filter((c) => (c.name + c.day).includes(query.value.trim())) ?? [],
)
const matches = computed(() => data.value?.matches ?? [])
const pins = computed(() =>
  matches.value.filter((p) => p.lat != null && p.lon != null).map((p) => ({ ...p, symbol: '♥' })),
)
const gap = (p: Match) => Math.round(Math.abs(Date.parse(p.mine) - Date.parse(p.theirs)) / 86400000)
const wish = (p: Match) => a.state.places.find((x) => x.public_id === p.id)?.wishes.includes(a.uid)
function pick(id: string) {
  active.value = id
  document.getElementById('shared-' + id)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
}
function sync(result: Data) {
  data.value = result
  draft.value = result.candidates.filter((c) => c.selected).map((c) => c.id)
  editing.value = !result.enabled || !draft.value.length
  query.value = ''
  if (!result.matches.some((p) => p.id === active.value)) active.value = ''
}
async function load(manual = false) {
  if (busy.value) return
  const seq = ++generation
  try {
    const result = await api<Data>(path)
    if (seq !== generation) return
    if (!data.value || data.value.version !== result.version || !editing.value) sync(result)
    else {
      const prev = data.value.candidates
      draft.value = draft.value.filter((id) =>
        result.candidates.some(
          (c) => c.id === id && prev.some((p) => p.id === id && p.version === c.version),
        ),
      )
      data.value = result
    }
    if (manual) error.value = ''
  } catch (e) {
    if (seq !== generation) return
    data.value = undefined
    error.value = (e as Error).message
  }
}
async function save(revoke = false) {
  if (revoke && !(await a.app.confirm('撤回后，双方将不再看到重叠结果。已单独加入想去的地点会保留。'))) return
  if (!data.value || busy.value) return
  const choices = Object.fromEntries(
    data.value.candidates.filter((c) => draft.value.includes(c.id)).map((c) => [c.id, c.version]),
  )
  busy.value = true
  generation++
  error.value = ''
  try {
    const next = await api<Data>(path, {
      method: revoke ? 'DELETE' : 'PUT',
      headers: { 'If-Match': String(data.value.version) },
      body: revoke ? undefined : JSON.stringify({ choices }),
    })
    sync(next)
    a.app.toast(revoke ? '已撤回授权' : '已保存选择')
  } catch (e) {
    error.value = (e as Error).message
    data.value = undefined
  } finally {
    busy.value = false
  }
}
function poll() {
  if (!document.hidden) load()
}
onMounted(() => {
  load()
  timer = window.setInterval(poll, 15000)
  window.addEventListener('focus', poll)
})
onBeforeUnmount(() => {
  generation++
  clearInterval(timer)
  window.removeEventListener('focus', poll)
})
</script>
<template>
  <div class="overlap stack">
    <div class="banner stack">
      <div class="between">
        <h2>时空重叠</h2>
        <button class="icon-btn" aria-label="刷新重叠" @click="load(true)"><RefreshCw :size="16" /></button>
      </div>
      <p>你也曾经来过这里吗？</p>
      <small
        ><LockKeyhole :size="14" /> 你和{{
          a.member?.partner.display_name
        }}各自选择足迹后，只交换重叠地点和各自所选的最早到访日期。不会展示未重叠的地点、具体时刻、照片或正文。</small
      >
      <small v-if="a.member?.demo">武汉示例 · 虚构伙伴已选好足迹，试试搜索「面包房」或「照相馆」。</small>
    </div>
    <p v-if="error" class="atlas-error" role="alert">{{ error }}</p>
    <template v-if="data">
      <div class="between wrap" v-if="data.enabled">
        <b>已授权 {{ data.candidates.filter((c) => c.selected).length }} 条足迹</b>
        <div class="row">
          <button v-if="!editing" class="btn sm" @click="editing = true">调整选择</button>
          <button class="btn sm danger" :disabled="busy" @click="save(true)">撤回授权</button>
        </div>
      </div>
      <section v-if="editing" class="card stack">
        <h3>选择愿意参与的足迹</h3>
        <small
          >仅列出公共地点。标为「非公开」的地点和日期也可单独授权。新记录需手动选择，修改、删除足迹或限时分享结束后，该条授权失效。</small
        >
        <template v-if="data.candidates.length">
          <input v-model="query" type="search" placeholder="搜索地点或日期" />
          <div class="choices">
            <label v-for="c in options" :key="c.id" class="row">
              <input
                type="checkbox"
                v-model="draft"
                :value="c.id"
                :disabled="busy || (draft.length >= 100 && !draft.includes(c.id))"
              />
              <span class="grow">{{ c.name }} <small v-if="c.private" class="muted">非公开</small></span>
              <small>{{ c.day }}</small>
            </label>
            <p v-if="!options.length" class="muted">没有匹配的足迹</p>
          </div>
          <div class="between wrap">
            <small>已选 {{ draft.length }} / 100</small>
            <div class="row">
              <button v-if="data.enabled" class="btn sm" @click="sync(data)">取消</button>
              <button class="btn primary" :disabled="busy || !draft.length" @click="save()">
                {{ data.enabled ? '保存选择' : '确认参与' }}
              </button>
            </div>
          </div>
        </template>
        <RouterLink v-else class="btn" to="/record">去公共地点记一条足迹</RouterLink>
      </section>
      <template v-else-if="matches.length">
        <h2>我们都去过的 {{ matches.length }} 个地方</h2>
        <div class="story">
          <div v-if="pins.length" class="match-map">
            <GeoMap :points="pins" :active="active" follow-active @select="pick" />
          </div>
          <div class="stack">
            <article
              v-for="p in matches"
              :id="'shared-' + p.id"
              :key="p.id"
              class="card stack"
              :class="{ picked: active === p.id }"
            >
              <div class="between wrap">
                <button class="row spot" @click="active = p.id"><MapPin :size="17" />{{ p.name }}</button>
                <small class="delta">{{ gap(p) ? '相隔 ' + gap(p) + ' 天' : '同一天' }}</small>
              </div>
              <div class="dates">
                <div>
                  <small>我</small><b>{{ p.mine }}</b>
                </div>
                <Heart :size="18" />
                <div>
                  <small>{{ a.member?.partner.display_name }}</small
                  ><b>{{ p.theirs }}</b>
                </div>
              </div>
              <button
                v-if="!wish(p)"
                class="btn sm"
                :disabled="a.busy"
                @click="a.send(a.root + '/places', { public_id: p.id })"
              >
                加入想去
              </button>
              <span v-else class="small muted">已加入想去</span>
            </article>
            <small class="muted">日期按各自记录的当地时间计算。同日到访不代表当时见过面。</small>
          </div>
        </div>
      </template>
      <div v-else class="card stack">
        <h3>{{ data.partner_enabled ? '暂时没有共同地点' : '等待对方选择足迹' }}</h3>
        <p class="muted">双方选中同一公共地点后，重叠的足迹会出现在这里。</p>
      </div>
    </template>
  </div>
</template>
<style scoped>
.overlap {
  max-width: 1040px;
  margin: auto;
  width: 100%;
}
.banner {
  background: linear-gradient(110deg, #e0f1e7, #fff1dd);
  padding: 20px;
  border-radius: 20px;
  gap: 8px;
}
.banner p {
  font-size: 20px;
  font-family: serif;
}
.choices {
  overflow: auto;
  max-height: 43dvh;
}
.choices label {
  padding: 12px 4px;
  border-bottom: 1px solid var(--line);
  cursor: pointer;
}
.choices input {
  width: 18px;
  height: 18px;
  flex: none;
  accent-color: var(--brand);
}
.story {
  display: grid;
  gap: 16px;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
}
.story > .stack:only-child {
  grid-column: 1/-1;
}
.match-map {
  height: clamp(290px, 55vh, 540px);
  overflow: hidden;
  border-radius: 18px;
  position: sticky;
  top: 20px;
}
.spot {
  font-weight: 650;
  color: var(--brand);
  font-size: 17px;
}
.picked {
  outline: 2px solid var(--brand);
}
.dates {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 6px;
  text-align: center;
}
.dates b {
  display: block;
  font-variant-numeric: tabular-nums;
}
.dates svg {
  color: #ce693f;
}
.delta {
  color: var(--brand);
  background: var(--soft);
  padding: 3px 10px;
  border-radius: 15px;
}
@media (max-width: 760px) {
  .story {
    grid-template-columns: minmax(0, 1fr);
  }
  .match-map {
    height: 230px;
    position: relative;
    top: 0;
  }
}
</style>
