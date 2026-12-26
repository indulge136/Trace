<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import {
  LockKeyhole,
  Users,
  Globe2,
  Check,
  FilePenLine,
  Hash,
  ChevronDown,
  MapPin,
  NotebookPen,
} from 'lucide-vue-next'
import { api, mediaUrl, requestKey } from '@/api/client'
import { useApp } from '@/store'
import type { Audience, FeedRecord, Group, Place, Topic, User } from '@/types'
import { localZone, localInput, instant } from '@/time'
import { allPages, localTime, permissions, type Draft } from './shared'
import PhotoInput from '@/components/PhotoInput.vue'
import Avatar from '@/components/Avatar.vue'
import TopicInput from '@/components/TopicInput.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import Modal from '@/components/Modal.vue'
const app = useApp(),
  route = useRoute(),
  router = useRouter()
const draft = ref<Draft>(),
  source = ref(String(route.query.edit || '')),
  version = ref<number>()
const busy = ref(false),
  loading = ref(true),
  uploading = ref(false),
  error = ref(''),
  fatal = ref('')
const place = ref<Place | null>(null),
  people = ref<User[]>([]),
  groups = ref<Group[]>([])
const preview = ref(false),
  audienceExpanded = ref(false),
  more = ref(false)
const form = reactive({
  body: '',
  media: [] as string[],
  topics: [] as Topic[],
  review: false,
  at: localTime(),
  visibility: 'private' as Audience,
  recipients: [] as string[],
  display: '',
  cost: '',
  wait: '',
  tips: '',
  highlights: '',
})
const activePeople = computed(() => people.value.filter((p) => form.recipients.includes(p.id)))
const visibleNodes = computed(() =>
  (place.value?.path || [place.value]).filter((p): p is Place => !!p && p.scope === 'public'),
)
const label = computed(() => {
  if (form.visibility === 'private') return '仅自己保存'
  if (form.visibility === 'public') return '预览并公开'
  return activePeople.value.length === 1
    ? '分享给' + activePeople.value[0].display_name
    : '分享给 ' + activePeople.value.length + ' 位亲友'
})
const timezone = ref(localZone),
  originalTime = ref('')
const occurred = computed(() => {
  if (!form.at) return null
  if (originalTime.value && localInput(originalTime.value, timezone.value) === form.at)
    return originalTime.value
  try {
    return instant(form.at, timezone.value)
  } catch {
    return null
  }
})
const payload = computed(() => ({
  kind: form.review ? 'review' : 'note',
  body: form.body,
  media_ids: form.media,
  topics: form.topics,
  timezone: timezone.value,
  occurred_at: occurred.value,
  location_id: place.value?.id || null,
  display_location_id: form.visibility === 'private' ? null : form.display || null,
  visibility: form.visibility,
  recipient_ids: form.visibility === 'selected' ? form.recipients : [],
  experience: form.review
    ? {
        cost_minor: form.cost === '' ? null : Math.round(Number(form.cost) * 100),
        wait_min: form.wait === '' ? null : Number(form.wait),
        highlights: form.highlights,
        tips: form.tips,
      }
    : {},
}))
const snapshot = computed(() => JSON.stringify(payload.value))
const initial = ref('')
let key = requestKey(),
  saved = false
watch(snapshot, () => {
  key = requestKey()
})
async function canLeave() {
  if (saved) return true
  if (busy.value || uploading.value) {
    app.toast('请等保存完成')
    return false
  }
  return (
    !initial.value ||
    snapshot.value === initial.value ||
    (await app.confirm('尚未保存，确定要放弃这次修改吗？'))
  )
}
onBeforeRouteLeave(canLeave)
onBeforeRouteUpdate(canLeave)
function setPlace(p: Place | null) {
  const replacing = !!place.value && place.value.id !== p?.id
  place.value = p
  form.display = !replacing && p?.scope === 'public' ? p.id : ''
}
function chooseVisibility(option: Audience) {
  form.visibility = option
  audienceExpanded.value = option === 'selected'
}
function toggle(ids: string[]) {
  const remove = ids.every((id) => form.recipients.includes(id)) && form.visibility === 'selected'
  form.visibility = 'selected'
  audienceExpanded.value = true
  form.recipients = remove
    ? form.recipients.filter((id) => !ids.includes(id))
    : [...new Set([...form.recipients, ...ids])]
  if (!form.recipients.length) chooseVisibility('private')
}
function restore(item: Partial<FeedRecord>) {
  form.body = item.body || ''
  form.media = item.media_ids || []
  form.review = item.kind === 'review'
  form.topics = item.topics || []
  timezone.value = item.timezone || localZone
  originalTime.value = item.occurred_at || ''
  form.at = localInput(item.occurred_at || new Date(), timezone.value)
  form.visibility = item.visibility || 'private'
  form.recipients = item.recipient_ids || []
  form.display = item.display_location_id || ''
  form.tips = item.experience?.tips || ''
  form.highlights = item.experience?.highlights || ''
  form.cost = item.experience?.cost_minor == null ? '' : String(item.experience.cost_minor / 100)
  form.wait = String(item.experience?.wait_min ?? '')
  audienceExpanded.value = form.visibility === 'selected'
  more.value = !!form.topics.length
}
onMounted(async () => {
  try {
    const [friends, groupList] = await Promise.all([allPages<User>('/friends'), allPages<Group>('/groups')])
    people.value = friends
    groups.value = groupList
    const recent: string[] = app.me?.settings?.default_recipient_ids || []
    if (recent.length)
      people.value.sort((a, b) => Number(recent.includes(b.id)) - Number(recent.includes(a.id)))
    let node = String(route.query.node_id || '')
    if (route.query.draft) {
      const d = await api<Draft>('/record-drafts/' + route.query.draft)
      draft.value = d
      source.value = d.source_record_id || ''
      version.value = d.base_version || undefined
      restore({ ...d.payload, media_ids: d.media_ids })
      node = d.payload.location_id || ''
    } else if (source.value) {
      const item = await api<FeedRecord>('/records/' + source.value)
      if (item.author.id !== app.me?.id) throw new Error('仅作者可编辑')
      version.value = item.version
      restore(item)
      node = item.location_id || ''
    }
    if (node) {
      const p = await api<Place>('/places/' + node)
      if (draft.value || source.value) place.value = p
      else setPlace(p)
    }
    initial.value = snapshot.value
  } catch (e) {
    fatal.value = (e as Error).message
  } finally {
    loading.value = false
  }
})
async function submit(saveDraft = false, confirmed = false) {
  if (busy.value || uploading.value) return
  error.value = ''
  if (!saveDraft) {
    if (!form.media.length && !form.body.trim()) {
      error.value = '请写点什么，或者选一张照片'
      return
    }
    if (form.review && !place.value) {
      error.value = '请先为体验选择地点或区域'
      return
    }
    if (!occurred.value || new Date(occurred.value) > new Date()) {
      error.value = '请确认记录时间'
      return
    }
    if (
      form.visibility === 'selected' &&
      (!activePeople.value.length || activePeople.value.length !== form.recipients.length)
    ) {
      error.value = '请重新选择接收人'
      form.recipients = activePeople.value.map((p) => p.id)
      return
    }
    if (form.visibility === 'public' && !confirmed) {
      preview.value = true
      return
    }
  }
  preview.value = false
  busy.value = true
  try {
    const headers = (v?: number) => ({ 'Idempotency-Key': key, ...(v ? { 'If-Match': String(v) } : {}) })
    if (saveDraft || draft.value) {
      draft.value = await api<Draft>('/record-drafts' + (draft.value ? '/' + draft.value.id : ''), {
        method: draft.value ? 'PATCH' : 'POST',
        headers: headers(draft.value?.version),
        body: JSON.stringify({
          base_version: version.value,
          source_record_id: source.value || null,
          payload: payload.value,
          media_ids: form.media,
        }),
      })
      initial.value = snapshot.value
    }
    if (saveDraft) {
      saved = true
      app.toast('已保存在草稿箱')
      await router.replace('/me/drafts')
      return
    }
    const record = draft.value
      ? await api<FeedRecord>('/record-drafts/' + draft.value.id + '/publish', {
          method: 'POST',
          headers: headers(draft.value.version),
        })
      : await api<FeedRecord>('/records' + (source.value ? '/' + source.value : ''), {
          method: source.value ? 'PATCH' : 'POST',
          headers: headers(version.value),
          body: snapshot.value,
        })
    saved = true
    app.toast(
      form.visibility === 'private'
        ? '已保存到我的足迹'
        : form.visibility === 'public'
          ? '足迹已公开'
          : '已' + label.value,
    )
    await router.replace('/records/' + record.id)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
const choices: { key: Audience; icon: typeof LockKeyhole }[] = [
  { key: 'private', icon: LockKeyhole },
  { key: 'selected', icon: Users },
  { key: 'public', icon: Globe2 },
]
</script>
<template>
  <section class="page editor">
    <header class="page-title">
      <h1>{{ source ? '编辑足迹' : '记足迹' }}</h1>
      <RouterLink to="/me/drafts" class="btn sm"><FilePenLine :size="16" />草稿箱</RouterLink>
    </header>
    <div v-if="loading" class="empty">加载中…</div>
    <p v-else-if="fatal" class="error">{{ fatal }}</p>
    <form v-else class="stack" @submit.prevent="submit()">
      <div class="card stack compose">
        <textarea
          v-model="form.body"
          maxlength="3000"
          class="body"
          placeholder="记下此刻的心情，或分享一个好去处…"
          aria-label="足迹内容"
        />
        <PhotoInput v-model="form.media" @busy="uploading = $event" />
        <div class="two">
          <PlacePicker :model-value="place" @update:model-value="setPlace" placeholder="添加位置（可选）" />
          <input
            v-model="form.at"
            type="datetime-local"
            aria-label="记录时间"
            :max="localInput(new Date(), timezone)"
            required
          />
          <small v-if="timezone !== localZone" class="muted">原记录时区 · {{ timezone }}</small>
        </div>
        <button type="button" class="between extra" :aria-expanded="more" @click="more = !more">
          <span
            ><Hash :size="18" />{{
              form.topics.length ? '已选 ' + form.topics.length + ' 个主题' : '添加主题'
            }}</span
          ><ChevronDown :size="18" />
        </button>
        <TopicInput v-if="more" v-model="form.topics" />
        <label class="between extra review"
          ><span><NotebookPen :size="18" /> 补充探店或体验信息</span
          ><input type="checkbox" v-model="form.review"
        /></label>
        <template v-if="form.review"
          ><div class="two">
            <label class="field"
              >人均（元）<input
                type="number"
                v-model="form.cost"
                min="0"
                step="0.01"
                placeholder="选填" /></label
            ><label class="field"
              >等候（分钟）<input type="number" v-model="form.wait" min="0" step="1" placeholder="选填"
            /></label>
          </div>
          <input v-model="form.highlights" maxlength="500" placeholder="有什么亮点？" /><input
            v-model="form.tips"
            maxlength="500"
            placeholder="出发前需要注意什么？"
        /></template>
      </div>
      <section class="card stack audience">
        <h2>谁可以看</h2>
        <div class="row scopes">
          <button
            v-for="c in choices"
            :key="c.key"
            type="button"
            class="chip scope"
            :class="{ active: form.visibility === c.key }"
            :aria-pressed="form.visibility === c.key"
            @click="chooseVisibility(c.key)"
          >
            <component :is="c.icon" :size="16" />{{ permissions[c.key] }}
          </button>
        </div>
        <div v-if="people.length" class="row wrap">
          <button
            type="button"
            v-for="p in people.slice(0, audienceExpanded ? people.length : 4)"
            :key="p.id"
            class="person row"
            :class="{ chosen: form.visibility === 'selected' && form.recipients.includes(p.id) }"
            :aria-pressed="form.visibility === 'selected' && form.recipients.includes(p.id)"
            @click="toggle([p.id])"
          >
            <Avatar :user="p" :size="27" />{{ p.display_name
            }}<Check v-if="form.visibility === 'selected' && form.recipients.includes(p.id)" :size="15" />
          </button>
        </div>
        <template v-if="form.visibility === 'selected'">
          <div class="row wrap">
            <button
              v-for="g in groups"
              :key="g.id"
              class="chip"
              :disabled="!g.member_ids.length"
              type="button"
              @click="toggle(g.member_ids)"
            >
              {{ g.name }} · {{ g.member_ids.length }}</button
            ><RouterLink class="small muted" to="/me/friends">管理好友与分组 →</RouterLink>
          </div>
          <p class="small muted">
            {{
              activePeople.length
                ? '仅分享给 ' + activePeople.map((p) => p.display_name).join('、')
                : '请选择接收人'
            }}
          </p>
        </template>
        <label v-if="form.visibility !== 'private' && place" class="field"
          >对外展示位置<select v-model="form.display">
            <option value="">隐藏位置</option>
            <option v-for="p in visibleNodes" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select></label
        >
      </section>
      <p v-if="error" class="error">{{ error }}</p>
      <div class="row actions">
        <button type="button" class="btn" :disabled="busy || uploading" @click="submit(true)">保存草稿</button
        ><button type="submit" class="btn primary grow" :disabled="busy || uploading">
          {{ busy ? '保存中…' : label }}
        </button>
      </div>
    </form>
    <Modal v-model="preview" title="预览公开内容"
      ><div class="stack">
        <p class="preview-body">{{ form.body }}</p>
        <div class="row wrap preview-img">
          <img v-for="id in form.media" :key="id" :src="mediaUrl(id, true)" alt="预览" />
        </div>
        <div class="small muted">
          <MapPin :size="15" /> {{ visibleNodes.find((p) => p.id === form.display)?.name || '隐藏位置' }} ·
          {{ form.at.slice(0, 10) }}
        </div>
        <div class="row wrap">
          <span class="pill" v-for="t in form.topics" :key="t.name">{{ t.name }}</span>
        </div>
        <div v-if="form.review">
          <p>{{ form.highlights }} {{ form.tips }}</p>
          <small v-if="form.cost !== ''">人均 ¥{{ form.cost }}　</small
          ><small v-if="form.wait !== ''">等候 {{ form.wait }} 分钟</small>
        </div>
        <button class="btn primary" @click="submit(false, true)">公开发布</button>
      </div></Modal
    >
  </section>
</template>
<style scoped>
.editor {
  max-width: 740px;
}
.compose .body {
  background: repeating-linear-gradient(transparent 0 33px, var(--line) 33px 34px);
  font-size: 17px;
  line-height: 34px;
  min-height: 111px;
  border: 0;
  border-radius: 0;
  padding: 0 3px 8px;
  caret-color: var(--brand);
  background-attachment: local;
}
.compose .body:focus {
  outline: 2px solid var(--leaf);
  outline-offset: 3px;
  box-shadow: none;
}
.two {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
}
.extra {
  border-top: 1px solid var(--line);
  padding-top: 12px;
  min-height: 44px;
  font-weight: 600;
  cursor: pointer;
}
.extra span {
  display: flex;
  align-items: center;
  gap: 10px;
}
.extra span svg {
  color: var(--brand);
  width: 32px;
  height: 32px;
  padding: 7px;
  border-radius: 11px;
  background: var(--soft);
}
.review span svg {
  color: #995022;
  background: #fff1df;
}
.extra > svg {
  color: var(--muted);
  transition: transform 0.2s ease;
}
.extra[aria-expanded='true'] > svg {
  transform: rotate(180deg);
}
.review input {
  appearance: none;
  display: grid;
  align-items: center;
  width: 42px;
  height: 25px;
  border: 1px solid var(--muted);
  border-radius: 18px;
  cursor: pointer;
}
.review input::before {
  content: '';
  height: 17px;
  width: 17px;
  margin-left: 3px;
  border-radius: 50%;
  background: var(--muted);
  transition: transform 0.18s ease;
}
.review input:checked {
  background: var(--brand);
  border-color: var(--brand);
}
.review input:checked::before {
  background: white;
  transform: translateX(17px);
}
@media (forced-colors: active) {
  .review input {
    appearance: auto;
  }
  .review input::before {
    display: none;
  }
}
.audience h2 {
  font-size: 17px;
}
.scopes {
  gap: 6px;
}
.scope {
  min-height: 44px;
  border-radius: 14px;
  flex: 1;
  white-space: nowrap;
}
.scope.active {
  background: var(--brand);
  border-color: var(--brand);
  color: white;
}
.person {
  border: 1px solid var(--line);
  border-radius: 24px;
  padding: 5px 12px 5px 6px;
  font-size: 14px;
  gap: 6px;
}
.person.chosen {
  background: var(--soft);
  color: var(--brand);
  border-color: var(--leaf);
}
.person:hover {
  border-color: var(--leaf);
}
.actions .btn {
  min-height: 50px;
}
.preview-body {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.preview-img img {
  width: 29%;
  aspect-ratio: 1;
  object-fit: cover;
  border-radius: 10px;
}
@media (max-width: 610px) {
  .two {
    grid-template-columns: 100%;
  }
  .scope {
    gap: 4px;
    padding: 5px 3px;
    font-size: 13px;
  }
}
@media (max-width: 359px) {
  .scope {
    flex-direction: column;
    font-size: 12px;
  }
}
</style>
