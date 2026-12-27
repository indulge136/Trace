<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { Check, ChevronDown, ChevronRight, ImagePlus, Images, LockKeyhole, MapPin, X } from 'lucide-vue-next'
import { requestKey, upload } from '@/api/client'
import { useApp } from '@/store'
import { localZone, instant, localInput } from '@/time'
import PlacePicker from '@/components/PlacePicker.vue'
import type { FeedRecord } from '@/types'
import { distance, savePrivate } from './capture'
import { groupFrom, imageCopy, readPhoto, type PhotoGroup, type Snapshot } from './photoDiary'

const app = useApp()
const route = useRoute()
const router = useRouter()
const owner = app.me?.id
const groups = ref<PhotoGroup[]>([])
const saved = ref<FeedRecord[]>([])
const reading = ref('')
const saving = ref('')
const busy = computed(() => !!reading.value || !!saving.value)
const error = ref('')
const selected = computed(() => groups.value.filter((group) => group.selected))
const count = computed(() => groups.value.reduce((n, g) => n + g.photos.length, 0))
let disposed = false
function summarize(group: PhotoGroup) {
  if (group.place) return group.place.name
  if (!group.point) return '待补位置'
  return group.name.trim() || '照片地点'
}
function clear(group: PhotoGroup) {
  group.photos.forEach((photo) => URL.revokeObjectURL(photo.url))
  groups.value = groups.value.filter((item) => item.id !== group.id)
}
async function beforeLeaving() {
  if (busy.value) {
    app.toast('请等照片处理完成')
    return false
  }
  return !count.value || (await app.confirm('离开将放弃尚未保存的照片分组，原照片仍在相册。'))
}
onBeforeRouteLeave(beforeLeaving)
onBeforeRouteUpdate(beforeLeaving)
onBeforeUnmount(() => {
  disposed = true
  for (const group of groups.value) group.photos.forEach((photo) => URL.revokeObjectURL(photo.url))
})
function append(photo: Snapshot) {
  const group = groups.value.find(
    (g) =>
      g.photos.length < 9 &&
      !g.place &&
      !g.key &&
      g.at.slice(0, 10) === photo.at.slice(0, 10) &&
      g.point &&
      photo.point &&
      distance(g.point, photo.point) <= 100,
  )
  if (!group) {
    groups.value.push(groupFrom(photo))
    return
  }
  group.photos.push(photo)
  group.photos.sort((a, b) => a.at.localeCompare(b.at))
  if (photo.at < group.at) group.at = photo.at
}
onMounted(async () => {
  if (!route.hash.startsWith('#receive-')) return
  const receive = route.hash.slice('#receive-'.length)
  await router.replace({ path: route.path, query: route.query, hash: '' })
  const worker = navigator.serviceWorker?.controller
  if (!worker || disposed) {
    error.value = '无法接收系统分享，请从下方重新选择照片。'
    return
  }
  const channel = new MessageChannel()
  reading.value = '接收照片…'
  const photos = await new Promise<File[]>((resolve) => {
    const timeout = window.setTimeout(() => resolve([]), 5000)
    channel.port1.onmessage = (event) => {
      clearTimeout(timeout)
      resolve(event.data)
    }
    worker.postMessage({ receive }, [channel.port2])
  })
  channel.port1.close()
  reading.value = ''
  if (!photos.length) error.value = '本次分享已失效，请重新选择照片。'
  else if (!disposed && owner === app.me?.id) await readFiles(photos)
})
function read(event: Event) {
  const input = event.target as HTMLInputElement
  const files = [...(input.files || [])]
  input.value = ''
  return readFiles(files)
}
async function readFiles(files: File[]) {
  if (busy.value || !files.length) return
  error.value = ''
  try {
    for (const [i, file] of files.entries()) {
      reading.value = '读取照片 ' + (i + 1) + ' / ' + files.length
      const photo = await readPhoto(file)
      if (disposed) {
        URL.revokeObjectURL(photo.url)
        return
      }
      append(photo)
    }
    groups.value.sort((a, b) => a.at.localeCompare(b.at))
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    reading.value = ''
  }
}
function remove(group: PhotoGroup, id: string) {
  const photo = group.photos.find((p) => p.id === id)
  if (!photo) return
  URL.revokeObjectURL(photo.url)
  group.photos = group.photos.filter((p) => p !== photo)
  if (!group.photos.length) clear(group)
  else if (photo.at === group.at) {
    group.at = group.photos[0].at
    group.point = group.photos[0].point
  }
}
function forgetLocation(group: PhotoGroup) {
  group.point = null
  group.photos.forEach((photo) => (photo.point = null))
}
function toggleAll() {
  const next = selected.value.length !== groups.value.length
  groups.value.forEach((group) => (group.selected = next))
}
function split(group: PhotoGroup) {
  const index = groups.value.indexOf(group)
  if (index === -1) return
  const [first, ...other] = group.photos
  groups.value.splice(index, 1, { ...group, photos: [first], expanded: false }, ...other.map(groupFrom))
}
function merge() {
  const photos = selected.value.flatMap((group) => group.photos)
  const body = selected.value
    .map((g) => g.body.trim())
    .filter(Boolean)
    .join('\n')
  if (photos.length > 9 || body.length > 3000) {
    error.value = '每条足迹最多 9 张照片、3000 字。'
    return
  }
  const group = { ...selected.value[0], body, photos, expanded: true }
  groups.value = [...groups.value.filter((g) => !g.selected), group].sort((a, b) => a.at.localeCompare(b.at))
  error.value = ''
}
function verifyOwner() {
  if (!owner || app.me?.id !== owner || disposed) throw new Error('当前账号已变更')
}
async function saveGroup(group: PhotoGroup) {
  verifyOwner()
  if (!group.at || group.at > localInput(new Date())) throw new Error('请确认照片的拍摄时间。')
  const at = instant(group.at, localZone)
  const media_ids: string[] = []
  for (const photo of group.photos) {
    if (!photo.mediaId) {
      const file = await imageCopy(photo)
      verifyOwner()
      photo.mediaId = await upload(file, photo.id)
    }
    media_ids.push(photo.mediaId)
  }
  verifyOwner()
  const base = { timezone: localZone, body: group.body.trim(), media_ids }
  const useGps = group.point && !group.place
  const data = useGps
    ? { ...base, ...group.point, name: summarize(group), arrived_at: at, departed_at: at }
    : { ...base, visibility: 'private', location_id: group.place?.id, occurred_at: at }
  const signature = JSON.stringify(data)
  if (!group.key || group.signature !== signature) {
    group.signature = signature
    group.key = requestKey()
  }
  const record = await savePrivate(data, group.key, useGps ? '/records/stops' : '/records')
  saved.value.push(record)
  clear(group)
}
async function save() {
  if (busy.value || !selected.value.length) return
  const toSave = selected.value
  if (
    toSave.some((g) => !g.point && !g.place) &&
    !(await app.confirm('部分照片缺少位置，先作为私密足迹保存，之后再补位置？'))
  )
    return
  error.value = ''
  for (const [i, group] of toSave.entries()) {
    saving.value = '正在保存 ' + (i + 1) + ' / ' + toSave.length
    try {
      await saveGroup(group)
    } catch (e) {
      group.expanded = true
      error.value = (e as Error).message
      saving.value = ''
      return
    }
  }
  saving.value = ''
  app.toast('已保留 ' + toSave.length + ' 条私密足迹')
}
</script>
<template>
  <section class="card stack journal">
    <header class="between wrap">
      <h2>整理今天</h2>
      <small class="muted"><LockKeyhole :size="14" />仅自己可见</small>
    </header>
    <p class="small muted">
      在本机读取拍摄时间和位置，同一天相距 100 米内的照片自动归组。确认后仅上传勾选的足迹。
    </p>
    <label class="chooser" :class="{ small: count }">
      <component :is="count ? ImagePlus : Images" :size="count ? 20 : 30" />
      <b>{{ reading || (count ? '继续选照片' : '从相册选择照片') }}</b>
      <small v-if="!count && !reading">JPEG、PNG、WebP · 可多选</small>
      <input type="file" multiple accept="image/jpeg,image/png,image/webp" :disabled="busy" @change="read" />
    </label>
    <template v-if="count">
      <div class="between wrap">
        <strong>{{ count }} 张照片 · {{ groups.length }} 组</strong>
        <button type="button" class="btn" :disabled="busy" @click="toggleAll">
          {{ selected.length === groups.length ? '全不选' : '全选' }}
        </button>
      </div>
      <p v-if="selected.length > 1" class="small muted">合并分组时沿用第一组的时间和地点。</p>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div class="row wrap command">
        <button class="btn primary grow" type="button" :disabled="busy || !selected.length" @click="save">
          <LockKeyhole :size="16" />{{ saving || '私密保存 ' + selected.length + ' 组' }}
        </button>
        <button class="btn" type="button" v-if="selected.length > 1" :disabled="busy" @click="merge">
          合并
        </button>
      </div>
    </template>
    <article
      v-for="group in groups"
      :key="group.id"
      :inert="!!saving"
      class="stack photos"
      :class="{ chosen: group.selected }"
    >
      <div class="row">
        <label class="row grow">
          <input v-model="group.selected" type="checkbox" />
          <div class="grow">
            <h3>{{ summarize(group) }}</h3>
            <small class="muted">{{ group.at.replace('T', ' ') }} · {{ group.photos.length }} 张</small>
          </div>
        </label>
        <button
          type="button"
          class="row change"
          :aria-expanded="group.expanded"
          @click="group.expanded = !group.expanded"
        >
          {{ group.expanded ? '收起' : '编辑' }}<ChevronDown :size="16" />
        </button>
      </div>
      <div class="previews">
        <div v-for="photo in group.photos" :key="photo.id">
          <img :src="photo.url" alt="待整理照片" loading="lazy" />
          <button type="button" aria-label="移除这张照片" @click="remove(group, photo.id)">
            <X :size="17" />
          </button>
        </div>
      </div>
      <small v-if="group.photos[0].fallback" class="muted">缺少拍摄时间，已采用文件时间，可编辑。</small>
      <button
        v-if="!group.point && !group.place && !group.expanded"
        type="button"
        class="missing row"
        @click="group.expanded = true"
      >
        <MapPin :size="16" />补充地点<ChevronRight :size="16" />
      </button>
      <template v-if="group.expanded">
        <label class="field"
          >记录时间<input type="datetime-local" v-model="group.at" :max="localInput(new Date())"
        /></label>
        <template v-if="group.point && !group.place">
          <label class="field">私人地点名称<input maxlength="100" v-model="group.name" /></label>
          <div class="between wrap">
            <small class="muted">{{ group.point.lat.toFixed(5) }}，{{ group.point.lon.toFixed(5) }}</small>
            <button type="button" class="btn" @click="forgetLocation(group)">移除定位</button>
          </div>
        </template>
        <PlacePicker v-model="group.place" :placeholder="group.point ? '改用已有地点' : '选择或添加地点'" />
        <textarea v-model="group.body" aria-label="照片感想" placeholder="想记点什么？" maxlength="3000" />
        <button v-if="group.photos.length > 1" type="button" class="btn" @click="split(group)">
          按照片拆分
        </button>
      </template>
    </article>
    <p v-if="error && !count" role="alert" class="error">{{ error }}</p>
    <RouterLink v-for="item in saved" :key="item.id" class="row kept" :to="'/records/' + item.id"
      ><Check :size="17" /><strong class="grow"
        >{{ item.place?.name || item.occurred_at.slice(0, 10) }} · 已保留</strong
      ><ChevronRight :size="16"
    /></RouterLink>
    <RouterLink v-if="saved.length" class="btn" to="/me/records">查看我的足迹</RouterLink>
  </section>
</template>
<style scoped>
.journal {
  gap: 12px;
}
.chooser {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border-radius: 16px;
  min-height: 162px;
  border: 1px dashed var(--leaf);
  color: var(--brand-strong);
  background: var(--soft);
  overflow: hidden;
}
.chooser svg {
  transform: rotate(-6deg);
  transition: transform 0.2s;
}
.chooser:active svg {
  transform: rotate(3deg);
}
.chooser.small {
  min-height: 56px;
  flex-direction: row;
}
.chooser:focus-within {
  outline: 2px solid var(--leaf);
}
.chooser input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}
.photos {
  border-block-start: 1px solid var(--line);
  padding-block-start: 12px;
  gap: 10px;
  animation: photo-appear 0.24s ease-out;
}
.photos label {
  cursor: pointer;
}
.photos:not(.chosen) img {
  opacity: 0.5;
}
.previews {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(78px, 30%), 1fr));
  gap: 7px;
}
.previews div {
  position: relative;
  overflow: hidden;
  border-radius: 14px;
}
.previews img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  transition: opacity 0.2s;
}
.previews button {
  position: absolute;
  top: 0;
  right: 0;
  width: 44px;
  height: 44px;
  display: grid;
  place-items: start end;
  padding: 5px;
}
.previews svg {
  box-sizing: content-box;
  padding: 4px;
  color: var(--surface);
  background: #112019a8;
  border-radius: 50%;
}
.change,
.missing,
.kept {
  color: var(--brand);
  min-height: 44px;
  gap: 4px;
  font-size: 14px;
}
.change svg {
  transition: transform 0.2s;
}
.change[aria-expanded='true'] svg {
  transform: rotate(180deg);
}
.command {
  position: sticky;
  top: var(--mobile-top, 0);
  z-index: 5;
  background: var(--surface);
  padding-block: 5px;
}
@keyframes photo-appear {
  from {
    opacity: 0.45;
    transform: translateY(6px);
  }
}
</style>
