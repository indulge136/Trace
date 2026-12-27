<script setup lang="ts">
import { computed, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'
import { Check, ChevronRight, LockKeyhole, SlidersHorizontal, SquarePen } from 'lucide-vue-next'
import { api, ApiError } from '@/api/client'
import { useApp } from '@/store'
import type { Topic, User } from '@/types'
import TopicInput from '@/components/TopicInput.vue'
import { change } from '../social/common'
import { permissions } from './shared'
import {
  choices,
  contentFields,
  durations,
  fieldKeys,
  fields,
  presets,
  quickRecord,
  type RecordField,
} from './quickRecord'

const app = useApp()
const router = useRouter()
const version = ref(app.me?.version)
const draft = ref(quickRecord(app.me?.settings?.quick_record))
const snapshot = computed(() => JSON.stringify(draft.value))
const initial = ref(snapshot.value)
const dirty = computed(() => snapshot.value !== initial.value)
const current = computed(() => presets.find((p) => JSON.stringify(p.settings) === snapshot.value))
const busy = ref(false)
const stale = ref(false)
const error = ref('')
const topics = computed<Topic[]>({
  get: () => draft.value.topics.map((name) => ({ name })),
  set: (items) => {
    draft.value.topics = items.map((item) => item.name)
  },
})
function toggle(key: RecordField) {
  const options = draft.value
  const shown = new Set(options.shown)
  if (shown.has(key)) shown.delete(key)
  else shown.add(key)
  const hasContent = contentFields.some((field) => shown.has(field))
  if (key === 'review' && shown.has('review')) {
    shown.add('location')
    if (!hasContent) shown.add('text')
  } else {
    if (!hasContent && !shown.has('location')) {
      app.toast('至少保留文字、照片、语音或地点中的一项')
      return
    }
    if (!hasContent || !shown.has('location')) shown.delete('review')
  }
  options.shown = fieldKeys.filter((field) => shown.has(field))
  if (!shown.has('photo')) options.photo_limit = 9
  if (!shown.has('topics')) options.topics = []
  if (!shown.has('review')) options.review = false
  if (!shown.has('location') || !shown.has('audience')) options.show_location = false
  if (!shown.has('audience')) {
    options.visibility = 'private'
    options.share_duration = null
  }
}
function canLeave() {
  if (busy.value) return false
  return !dirty.value || app.confirm('随手记设置尚未保存，放弃修改吗？')
}
onBeforeRouteLeave(canLeave)
onBeforeRouteUpdate(canLeave)

async function sync(reload = false) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const profile: User = reload
      ? await api<User>('/me')
      : await change('/me', { settings: { quick_record: draft.value } }, version.value, 'PATCH')
    if (profile.id !== app.me?.id) return
    app.me = profile
    version.value = profile.version
    draft.value = quickRecord(profile.settings?.quick_record)
    initial.value = snapshot.value
    stale.value = false
    app.toast(reload ? '已载入最新设置' : '随手记设置已保存')
  } catch (e) {
    if (e instanceof ApiError && e.status === 412) stale.value = true
    error.value = stale.value ? '账号设置已更新，请载入最新设置后再修改。' : (e as Error).message
  } finally {
    busy.value = false
  }
}
async function write() {
  if (dirty.value) await sync()
  if (!dirty.value && !busy.value) await router.push('/record')
}
</script>
<template>
  <div class="stack quick-settings" :inert="busy">
    <section class="card stack">
      <div class="between">
        <h2 class="row"><SlidersHorizontal :size="20" />随手记设置</h2>
        <span class="small muted">{{ current ? '默认预设' : '自定义' }}</span>
      </div>
      <div class="presets" role="group" aria-label="默认预设">
        <button
          v-for="preset in presets"
          :key="preset.name"
          :aria-label="preset.name"
          :aria-pressed="current === preset"
          @click="draft = quickRecord(preset.settings)"
        >
          <span class="row"><component :is="preset.icon" :size="18" />{{ preset.name }}</span>
          <small>{{ preset.detail }}</small>
          <Check v-if="current === preset" class="tick" :size="16" />
        </button>
      </div>
      <h3>记足迹时显示</h3>
      <div class="fields">
        <button
          v-for="field in fieldKeys"
          :key="field"
          :aria-pressed="draft.shown.includes(field)"
          @click="toggle(field)"
        >
          <span><Check v-if="draft.shown.includes(field)" :size="13" /></span>{{ fields[field] }}
        </button>
      </div>
      <p class="small muted">记录时可以临时展开全部选项。</p>
    </section>
    <section class="card stack defaults">
      <h3>默认值</h3>
      <label v-if="draft.shown.includes('photo')" class="between"
        >照片数量
        <select v-model="draft.photo_limit" aria-label="照片数量">
          <option v-for="n in [1, 3, 9]" :key="n" :value="n">最多 {{ n }} 张</option>
        </select>
      </label>
      <label v-if="draft.shown.includes('review')" class="between"
        >记录类型
        <select v-model="draft.review" aria-label="记录类型">
          <option :value="false">日常足迹</option>
          <option :value="true">探店体验</option>
        </select>
      </label>
      <template v-if="draft.shown.includes('audience')">
        <label class="between"
          >谁可以看
          <select v-model="draft.visibility" aria-label="默认可见范围" @change="draft.share_duration = null">
            <option v-for="choice in choices" :key="choice.key" :value="choice.key">
              {{ permissions[choice.key] }}
            </option>
          </select>
        </label>
        <template v-if="draft.visibility !== 'private'">
          <p class="small safety">
            {{ draft.visibility === 'public' ? '每次公开前需预览确认。' : '每次分享时选择接收好友。' }}
          </p>
          <label class="between"
            >分享时长
            <select v-model="draft.share_duration" aria-label="默认分享时长">
              <option v-for="d in durations" :key="d.label" :value="d.value">{{ d.label }}</option>
            </select>
          </label>
        </template>
      </template>
      <p v-else class="row safety"><LockKeyhole :size="17" />仅自己可见</p>
      <label v-if="draft.shown.includes('location') && draft.shown.includes('audience')" class="between"
        >分享时的位置
        <select v-model="draft.show_location" aria-label="分享时的位置">
          <option :value="false">隐藏位置</option>
          <option :value="true">显示公共地点</option>
        </select>
      </label>
      <div v-if="draft.shown.includes('topics')" class="field">
        <span>默认主题</span>
        <TopicInput v-model="topics" />
      </div>
    </section>
    <div class="apply">
      <div class="card">
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <button v-if="stale" class="btn primary" @click="sync(true)">载入最新设置</button>
        <div v-else class="row">
          <button class="btn grow" :disabled="!dirty" @click="sync()">
            {{ busy ? '保存中…' : '保存设置' }}
          </button>
          <button class="btn primary grow" @click="write">
            <SquarePen :size="17" />{{ dirty ? '保存并去记足迹' : '去记足迹' }}<ChevronRight :size="16" />
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
<style scoped>
.quick-settings,
.quick-settings .card {
  gap: 14px;
}
.quick-settings h2 svg {
  color: var(--brand);
}
.presets,
.fields {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}
.presets button,
.fields button {
  position: relative;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 15px;
  text-align: left;
  transition:
    background 0.18s,
    border-color 0.18s,
    transform 0.18s;
}
.presets button {
  display: grid;
  align-content: center;
  padding: 13px 10px;
  gap: 5px;
}
.presets span {
  font-weight: 700;
  gap: 6px;
}
.presets small {
  color: var(--muted);
  font-size: 12px;
}
.presets button:nth-child(1) span svg {
  color: var(--brand);
}
.presets button:nth-child(2) span svg {
  color: #b44d25;
}
.presets button:nth-child(3) span svg {
  color: #275ca5;
}
.presets button:nth-child(4) span svg {
  color: #966410;
}
.tick {
  position: absolute;
  right: 8px;
  top: 7px;
  color: var(--brand);
  animation: pick 0.18s ease-out;
}
.presets [aria-pressed='true'],
.fields [aria-pressed='true'] {
  background: var(--soft);
  color: var(--brand-strong);
  border-color: #bce4c9;
}
.presets [aria-pressed='true'] {
  border-color: var(--leaf);
  box-shadow: inset 0 0 0 1px var(--leaf);
}
.presets [aria-pressed='true'] small {
  color: var(--brand-strong);
}
.fields {
  grid-template-columns: repeat(5, minmax(0, 1fr));
}
.fields button {
  min-height: 44px;
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  color: var(--muted);
}
.fields span {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1px solid var(--muted);
  display: grid;
  place-items: center;
}
.fields [aria-pressed='true'] span {
  background: var(--brand);
  border-color: var(--brand);
  color: white;
}
.fields span svg {
  animation: pick 0.18s ease-out;
}
.fields button:active,
.presets button:active {
  transform: scale(0.96);
}
.defaults select {
  width: 148px;
}
.defaults :deep(.chip) {
  max-width: 100%;
  overflow-wrap: anywhere;
  text-align: left;
}
.defaults > label,
.safety {
  animation: rise 0.2s ease-out;
}
.safety {
  color: var(--brand-strong);
}
.apply {
  position: sticky;
  bottom: calc(var(--mobile-bottom, 0px) + env(safe-area-inset-bottom));
  padding: 14px 0 20px;
  margin-block: -14px -20px;
  background: linear-gradient(transparent, var(--bg) 16px);
}
.apply .card {
  border-radius: 24px;
  padding: 9px;
  box-shadow: 0 5px 20px #183c2515;
}
.quick-settings :is(select, button, input) {
  scroll-margin-block: 76px calc(var(--mobile-bottom, 0px) + 110px);
}
.apply .btn {
  padding-inline: 6px;
  gap: 4px;
  flex-basis: auto;
}
.apply .error {
  padding: 5px 10px;
}
@keyframes pick {
  from {
    opacity: 0.3;
    transform: scale(0.5);
  }
}
@keyframes rise {
  from {
    opacity: 0.4;
    transform: translateY(-3px);
  }
}
@media (max-width: 660px) {
  .presets {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .fields {
    grid-template-columns: repeat(12, minmax(0, 1fr));
  }
  .fields button {
    grid-column: span 4;
  }
  .fields button:nth-child(-n + 4) {
    grid-column: span 3;
  }
}
@media (max-width: 395px) {
  .fields {
    gap: 5px;
  }
  .fields button {
    font-size: 13px;
    gap: 4px;
  }
  .presets button {
    padding: 12px 9px;
  }
  .presets span {
    font-size: 14px;
  }
  .tick {
    right: 5px;
    top: 5px;
  }
}
@media (max-width: 345px) {
  .quick-settings .card {
    gap: 10px;
  }
  .apply .btn {
    font-size: 13px;
  }
  .fields button {
    font-size: 12px;
  }
  .defaults select {
    width: 136px;
  }
}
@media (max-height: 510px) {
  .apply {
    position: static;
  }
}
</style>
