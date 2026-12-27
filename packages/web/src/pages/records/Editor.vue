<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import {
  LockKeyhole,
  Check,
  FilePenLine,
  Hash,
  ChevronDown,
  MapPin,
  NotebookPen,
  Hourglass,
  Images,
  LocateFixed,
  Route,
} from 'lucide-vue-next'
import { api, mediaUrl, requestKey } from '@/api/client'
import { useApp } from '@/store'
import type { Audience, FeedRecord, Group, Place, Topic, User } from '@/types'
import { isDay, localZone, localInput, instant, zoneLabel } from '@/time'
import { allPages, localTime, permissions, type Draft } from './shared'
import { choices, contentFields, durations, fieldKeys, quickRecord, type RecordField } from './quickRecord'
import PhotoInput from '@/components/PhotoInput.vue'
import PhotoGuide from './PhotoGuide.vue'
import Avatar from '@/components/Avatar.vue'
import TopicInput from '@/components/TopicInput.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import Modal from '@/components/Modal.vue'
import VoiceReply from './VoiceReply.vue'
import { clock, savePrivate } from './capture'
const app = useApp(),
  route = useRoute(),
  router = useRouter()
const draft = ref<Draft>(),
  source = ref(String(route.query.edit || '')),
  version = ref<number>()
// Existing records and drafts retain their own fields, media and audience.
const restoring = Boolean(source.value || route.query.draft)
const guide = !restoring && typeof route.query.revisit === 'string' && !!route.query.node_id
const revisitPhoto = ref('')
const photos = ref<InstanceType<typeof PhotoInput>>()
const calendarZone = app.me?.timezone || localZone
const date = route.query.date
const backfill =
  !restoring && isDay(date) && date < localInput(new Date(), calendarZone).slice(0, 10) ? date : ''
const defaults = quickRecord(restoring ? null : app.me?.settings?.quick_record)
// A letter should not reveal a visit just because the usual quick-record preset is public.
if (!restoring && route.query.from === 'letter') {
  defaults.visibility = 'private'
  defaults.show_location = false
}
let canPrefillLocation = !restoring && defaults.show_location
const expanded = ref(false)
const compact = computed(
  () => !expanded.value && (defaults.shown.length < fieldKeys.length || defaults.photo_limit < 9),
)
function visible(field: RecordField) {
  return (
    expanded.value ||
    defaults.shown.includes(field) ||
    (field === 'location' && !!route.query.node_id) ||
    (field === 'photo' && guide) ||
    (field === 'time' && !!backfill)
  )
}
const photoOnly = computed(
  () => visible('photo') && !visible('text') && !visible('voice') && !visible('location'),
)
const placePlaceholder = computed(() => {
  if (form.review) return '选择探店地点（必选）'
  return contentFields.some(visible) ? '添加位置（可选）' : '选择要记录的地点'
})
const busy = ref(false),
  loading = ref(true),
  uploading = ref(false),
  error = ref(''),
  fatal = ref('')
const place = ref<Place | null>(null),
  people = ref<User[]>([]),
  groups = ref<Group[]>([])
const preview = ref(false),
  audienceExpanded = ref(defaults.visibility === 'selected'),
  more = ref(!!defaults.topics.length)
const listening = ref(false)
const voice = ref<string | null>()
const originalVoice = ref('')
const hasVoice = computed(() => !!voice.value || !!originalVoice.value)
function changeVoice(value: string) {
  voice.value = value || (source.value || draft.value ? null : undefined)
  originalVoice.value = ''
}
const locating = ref(false)
const form = reactive({
  body: '',
  media: [] as string[],
  topics: defaults.topics.map((name): Topic => ({ name })),
  review: defaults.review,
  at: backfill ? backfill + 'T12:00' : localTime(),
  visibility: defaults.visibility,
  duration: defaults.share_duration,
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
const shownPlace = computed(() => visibleNodes.value.find((p) => p.id === form.display))
const label = computed(() => {
  if (form.visibility === 'private') return '仅自己保存'
  if (form.visibility === 'public') return '预览并公开'
  if (!activePeople.value.length) return '请选择好友'
  return activePeople.value.length === 1
    ? '分享给' + activePeople.value[0].display_name
    : '分享给 ' + activePeople.value.length + ' 位好友'
})
const timezone = ref(backfill ? calendarZone : localZone),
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
  voice_pcm: voice.value,
  topics: form.topics.map(({ id, name }) => ({ id, name })),
  timezone: timezone.value,
  occurred_at: occurred.value,
  location_id: place.value?.id || null,
  display_location_id: form.visibility === 'private' ? null : shownPlace.value?.id || null,
  visibility: form.visibility,
  share_duration: form.visibility === 'private' ? null : form.duration,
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
const editedRecord = ref<FeedRecord>()
const relayNotice = computed(() => {
  const previous = editedRecord.value
  if (!previous?.relay) return ''
  const current = payload.value
  if (
    current.visibility === 'public' &&
    current.kind === 'note' &&
    previous.display_location_id === current.display_location_id &&
    previous.media_ids[0] === current.media_ids[0]
  )
    return ''
  return previous.relay.source_id === previous.id
    ? '保存这些修改会结束你发起的街角接力。'
    : '保存这些修改会把这张照片移出街角接力。'
})
const initial = ref('')
let key = requestKey(),
  saved = false
watch(snapshot, () => {
  key = requestKey()
})
async function canLeave() {
  if (saved) return true
  if (listening.value) {
    app.toast('请先完成或取消录音')
    return false
  }
  if (busy.value || uploading.value || locating.value) {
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
  const same = p?.id === place.value?.id
  place.value = p
  if (same) form.display = shownPlace.value?.id || ''
  else form.display = canPrefillLocation && p?.scope === 'public' ? p.id : ''
  canPrefillLocation = false
}
function chooseVisibility(option: Audience) {
  form.visibility = option
  if (option !== 'selected') form.recipients = []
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
function restore(item: Omit<Partial<FeedRecord>, 'topics'> & { topics?: (Topic | string)[] }) {
  form.body = item.body || ''
  form.media = item.media_ids || []
  form.review = item.kind === 'review'
  form.topics = (item.topics || []).map((topic) => (typeof topic === 'string' ? { name: topic } : topic))
  timezone.value = item.timezone || localZone
  originalTime.value = item.occurred_at || ''
  form.at = localInput(item.occurred_at || new Date(), timezone.value)
  form.recipients = item.recipient_ids || []
  chooseVisibility(item.visibility || 'private')
  form.duration = item.share_duration || null
  form.display = item.display_location_id || ''
  form.tips = item.experience?.tips || ''
  form.highlights = item.experience?.highlights || ''
  form.cost = item.experience?.cost_minor == null ? '' : String(item.experience.cost_minor / 100)
  form.wait = String(item.experience?.wait_min ?? '')
  more.value = !!form.topics.length
}
async function loadAudience() {
  const [friends, groupList] = await Promise.all([allPages<User>('/friends'), allPages<Group>('/groups')])
  people.value = friends
  groups.value = groupList
  const recent: string[] = app.me?.settings?.default_recipient_ids || []
  if (recent.length)
    people.value.sort((a, b) => Number(recent.includes(b.id)) - Number(recent.includes(a.id)))
}
async function expandAll() {
  expanded.value = true
  error.value = ''
  if (defaults.shown.includes('audience')) return
  try {
    await loadAudience()
  } catch (e) {
    error.value = (e as Error).message
  }
}
onMounted(async () => {
  try {
    if (visible('audience')) await loadAudience()
    let node = String(route.query.node_id || '')
    if (route.query.draft) {
      const d = await api<Draft>('/record-drafts/' + route.query.draft)
      draft.value = d
      source.value = d.source_record_id || ''
      version.value = d.base_version || undefined
      restore({ ...d.payload, media_ids: d.media_ids })
      voice.value = d.payload.voice_pcm
      if (d.has_voice) originalVoice.value = '/api/v1/record-drafts/' + d.id + '/voice'
      if (source.value) {
        const original = await api<FeedRecord>('/records/' + source.value).catch(() => undefined)
        editedRecord.value = original
        if (!d.has_voice && voice.value !== null && original?.voice_ms)
          originalVoice.value = '/api/v1/records/' + original.id + '/voice'
      }
      node = d.payload.location_id || ''
    } else if (source.value) {
      const item = await api<FeedRecord>('/records/' + source.value)
      if (item.author.id !== app.me?.id) throw new Error('仅作者可编辑')
      version.value = item.version
      editedRecord.value = item
      restore(item)
      if (item.voice_ms) originalVoice.value = '/api/v1/records/' + item.id + '/voice'
      node = item.location_id || ''
    }
    if (node) {
      const p = await api<Place>('/places/' + node)
      if (restoring) place.value = p
      else setPlace(p)
    }
    // Drafts keep the old identifier after a place merge. Never publish an unlisted alias.
    form.display = shownPlace.value?.id || ''
    initial.value = snapshot.value
  } catch (e) {
    fatal.value = (e as Error).message
  } finally {
    loading.value = false
  }
})
let point: GeolocationPosition | undefined
const hereKey = requestKey()
async function saveHere() {
  if (locating.value || busy.value || uploading.value || listening.value) return
  const owner = app.me?.id
  error.value = ''
  locating.value = true
  try {
    if (!navigator.geolocation || !window.isSecureContext) throw new Error('请使用安全连接，或手动添加位置。')
    point ||= await new Promise<GeolocationPosition>((resolve, reject) =>
      navigator.geolocation.getCurrentPosition(
        resolve,
        () => reject(new Error('无法获取位置，请检查定位权限，或手动添加位置。')),
        { timeout: 12000, maximumAge: 0, enableHighAccuracy: true },
      ),
    )
    if (!owner || app.me?.id !== owner) return
    if (point.coords.accuracy > 100) {
      point = undefined
      throw new Error('距离误差超过 100 米，请稍后重试或手动添加位置。')
    }
    const at = new Date(point.timestamp).toISOString()
    const item = await savePrivate(
      {
        name: clock(point.timestamp) + ' 的位置',
        lat: point.coords.latitude,
        lon: point.coords.longitude,
        arrived_at: at,
        departed_at: at,
        timezone: localZone,
      },
      hereKey,
    )
    saved = true
    app.toast('已记下当前位置，仅自己可见')
    await router.replace('/records/' + item.id)
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    locating.value = false
  }
}
async function submit(saveDraft = false, confirmed = false) {
  if (busy.value || uploading.value || listening.value || locating.value) return
  error.value = ''
  if (!saveDraft) {
    const empty = !form.media.length && !form.body.trim() && !hasVoice.value
    if (empty && (!place.value || form.review)) {
      if (photoOnly.value) error.value = '请选择或拍摄一张照片'
      else error.value = form.review ? '请写下体验、录语音或选一张照片' : '请填写足迹内容'
      return
    }
    if (empty && form.visibility !== 'private' && !shownPlace.value) {
      error.value = '仅记录地点时，请选择要分享的位置'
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
    const compare =
      revisitPhoto.value && record.media_ids.length && record.location_id === route.query.node_id
    await router.replace({
      path: '/records/' + record.id,
      state: compare ? { revisitPhoto: revisitPhoto.value } : undefined,
    })
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <section class="page editor">
    <header class="page-title mobile-toolbar">
      <h1>{{ source ? '编辑足迹' : backfill ? '补记足迹' : '记足迹' }}</h1>
      <div class="row links">
        <RouterLink to="/me/journey?mode=quick" class="btn sm"><Route :size="16" />记录方式</RouterLink>
        <RouterLink v-if="visible('drafts')" to="/me/drafts" class="btn sm"
          ><FilePenLine :size="16" />草稿箱</RouterLink
        >
      </div>
    </header>
    <div v-if="loading" class="empty">加载中…</div>
    <p v-else-if="fatal" class="error">{{ fatal }}</p>
    <form v-else class="stack" :class="{ expanded }" :inert="locating || busy" @submit.prevent="submit()">
      <div class="card stack compose" :class="{ 'single-photo': photoOnly && defaults.photo_limit === 1 }">
        <textarea
          v-if="visible('text')"
          v-model="form.body"
          rows="2"
          maxlength="3000"
          class="body"
          placeholder="记下此刻的心情，或分享一个好去处…"
          aria-label="足迹内容"
        />
        <PhotoGuide
          v-if="guide && place && place.id === route.query.node_id && !form.media.length"
          :place-id="place.id"
          :disabled="listening || busy || uploading || locating"
          @reference="revisitPhoto = $event"
          @accept="photos?.addPhoto($event)"
        />
        <PhotoInput
          v-if="visible('photo')"
          ref="photos"
          v-model="form.media"
          :max="expanded ? 9 : defaults.photo_limit"
          @busy="uploading = $event"
        />
        <div v-if="visible('voice') || visible('shortcuts')" class="row wrap quick">
          <VoiceReply
            v-if="visible('voice')"
            :model-value="voice || ''"
            :source="originalVoice"
            :disabled="uploading || busy || locating"
            @update:model-value="changeVoice"
            @busy="listening = $event"
          />
          <template
            v-if="
              visible('shortcuts') &&
              !backfill &&
              !source &&
              !draft &&
              !place &&
              initial === snapshot &&
              !listening &&
              !hasVoice &&
              !form.media.length &&
              !form.body
            "
          >
            <button
              v-if="visible('location') && form.visibility === 'private' && !form.review"
              type="button"
              class="chip"
              :disabled="listening || uploading || locating"
              @click="saveHere"
            >
              <LocateFixed :size="16" />{{ locating ? '定位中…' : '只记当前位置' }}
            </button>
            <RouterLink class="chip" to="/me/journey?mode=photos"><Images :size="16" />整理今天</RouterLink>
          </template>
        </div>
        <div
          v-if="visible('location') || visible('time')"
          :class="visible('location') && visible('time') ? 'two' : 'field'"
        >
          <PlacePicker
            v-if="visible('location')"
            :model-value="place"
            @update:model-value="setPlace"
            :placeholder="placePlaceholder"
          />
          <input
            v-if="visible('time')"
            v-model="form.at"
            type="datetime-local"
            aria-label="记录时间"
            :max="localInput(new Date(), timezone)"
            required
          />
          <small v-if="timezone !== localZone" class="muted">原记录按{{ zoneLabel(timezone) }}显示</small>
        </div>
        <button
          v-if="visible('topics')"
          type="button"
          class="between extra"
          :aria-expanded="more"
          @click="more = !more"
        >
          <span
            ><Hash :size="18" />{{
              form.topics.length ? '已选 ' + form.topics.length + ' 个主题' : '添加主题'
            }}</span
          ><ChevronDown :size="18" />
        </button>
        <TopicInput v-if="more" v-model="form.topics" />
        <label v-if="visible('review')" class="between extra review"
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
      <div v-if="compact" class="between options wrap">
        <span v-if="!visible('audience')" class="row small"><LockKeyhole :size="15" />仅自己可见</span>
        <button type="button" class="row small" @click="expandAll">
          展开全部选项<ChevronDown :size="17" />
        </button>
      </div>
      <section v-if="visible('audience') || form.visibility !== 'private'" class="card stack audience">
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
        <label v-if="form.visibility !== 'private'" class="duration between">
          <span><Hourglass :size="17" /> 分享时长</span>
          <select v-model="form.duration" aria-label="分享时长">
            <option v-for="d in durations" :key="d.label" :value="d.value">{{ d.label }}</option>
          </select>
        </label>
        <p v-if="form.visibility !== 'private' && form.duration" class="small muted">
          到期后自动收回，原足迹仅自己可见。
        </p>
        <label v-if="form.visibility !== 'private' && place" class="field"
          >对外展示位置<select v-model="form.display">
            <option value="">隐藏位置</option>
            <option v-for="p in visibleNodes" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select></label
        >
      </section>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="relayNotice" class="small muted" role="status">{{ relayNotice }}</p>
      <div class="row actions">
        <button
          v-if="visible('drafts')"
          type="button"
          class="btn"
          :disabled="busy || uploading || listening"
          @click="submit(true)"
        >
          保存草稿</button
        ><button type="submit" class="btn primary grow" :disabled="busy || uploading || listening">
          <LockKeyhole v-if="!visible('audience')" :size="16" />{{ busy ? '保存中…' : label }}
        </button>
      </div>
    </form>
    <Modal v-model="preview" title="预览公开内容"
      ><div class="stack">
        <p v-if="relayNotice" class="small muted">{{ relayNotice }}</p>
        <p class="preview-body">{{ form.body }}</p>
        <strong v-if="hasVoice" class="small">包含一段语音，发布后所有人均可收听。</strong>
        <div class="row wrap preview-img">
          <img v-for="id in form.media" :key="id" :src="mediaUrl(id, true)" alt="预览" />
        </div>
        <div class="small muted">
          <MapPin :size="15" /> {{ shownPlace?.name || '隐藏位置' }} ·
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
        <p v-if="form.duration" class="small muted">
          <Hourglass :size="15" /> {{ durations.find((d) => d.value === form.duration)?.label }} ·
          到期后仅自己可见
        </p>
        <button class="btn primary" @click="submit(false, true)">公开发布</button>
      </div></Modal
    >
  </section>
</template>
<style scoped>
.editor {
  max-width: 740px;
}
.duration select {
  width: auto;
}
.duration svg {
  color: var(--brand);
}
.duration {
  animation: show-duration 0.2s ease-out;
}
@keyframes show-duration {
  from {
    opacity: 0.3;
    transform: translateY(-4px);
  }
}
.quick {
  gap: 8px;
}
.quick:empty {
  display: none;
}
.options {
  margin-block: -7px;
  padding-inline: 5px;
  color: var(--muted);
}
.options .row {
  gap: 6px;
}
.options button {
  margin-left: auto;
  min-height: 44px;
  color: var(--brand);
  font-weight: 650;
}
.expanded .compose > *,
.expanded .audience {
  animation: show-duration 0.2s ease-out;
}
.quick :deep(.voice > .btn:not(.danger)) {
  color: var(--brand-strong);
  background: var(--soft);
  border-color: transparent;
}
.quick .chip {
  min-height: 44px;
  gap: 5px;
  padding-inline: 10px;
}
.editor .links {
  gap: 6px;
}
@media (max-width: 480px) {
  .editor .page-title {
    gap: 8px;
  }
  .editor .links .btn {
    padding-inline: 9px;
    gap: 4px;
    min-height: 44px;
  }
  .quick {
    gap: 5px;
  }
  .quick .chip,
  .quick :deep(.voice > .btn) {
    font-size: 12px;
    padding-inline: 7px;
    gap: 3px;
  }
}
@media (max-width: 365px) {
  .editor .links .btn svg {
    display: none;
  }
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
@media (max-width: 899px) {
  .editor {
    padding-bottom: 12px;
  }
  .editor .actions {
    position: sticky;
    bottom: 0;
    z-index: 10;
    padding: 14px 0 calc(10px + env(safe-area-inset-bottom));
    background: linear-gradient(transparent, var(--bg) 18%);
  }
  .actions .btn {
    min-height: 46px;
  }
  .editor :is(input, textarea, select, button) {
    scroll-margin-block: 72px 95px;
  }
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
  .editor {
    padding-top: 12px;
  }
  .editor .page-title {
    margin-bottom: 12px;
  }
  .compose {
    gap: 10px;
  }
  .compose .body {
    min-height: 78px;
  }
  .compose :deep(.photos:not(:has(.photo)) .add-img) {
    height: 54px;
    width: calc((100% - 10px) / 2);
    flex-direction: row;
    border-radius: 14px;
    gap: 8px;
    font-weight: 650;
  }
  .compose :deep(.add-img svg) {
    width: 20px;
    height: 20px;
  }
  .quick {
    justify-content: space-between;
  }
  .quick .chip {
    flex: 1 0 auto;
  }
  .two {
    grid-template-columns: 100%;
    gap: 9px;
  }
  .scope {
    gap: 4px;
    padding: 5px 3px;
    font-size: 13px;
  }
}
@media (max-width: 359px) {
  .quick > .chip svg {
    display: none;
  }
  .scope {
    flex-direction: column;
    font-size: 12px;
  }
}
.compose.single-photo :deep(.photos:not(:has(.photo)) .add-img) {
  flex: 1;
  height: clamp(145px, 24dvh, 260px);
  flex-direction: column;
  gap: 11px;
  border-radius: 16px;
  font-size: 15px;
  font-weight: 650;
}
.compose.single-photo :deep(.add-img svg) {
  width: 32px;
  height: 32px;
}
.compose.single-photo :deep(.add-img.camera) {
  color: #9e481d;
  background: #ffefdf;
  border-color: #e7ad81;
}
.compose.single-photo :deep(.photo) {
  width: 100%;
  height: clamp(170px, 44dvh, 435px);
  background: var(--bg);
  animation: show-duration 0.2s ease-out;
}
.compose.single-photo :deep(.photo img) {
  object-fit: contain;
}
.compose.single-photo :deep(.photo button) {
  width: 44px;
  height: 44px;
  place-items: center;
}
</style>
