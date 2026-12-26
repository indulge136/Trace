<script setup lang="ts">
import { ref, computed } from 'vue'
import { Star, Plus, X, Check } from 'lucide-vue-next'
import { requestKey, upload, mediaUrl } from '@/api/client'
import { useAtlas, photos, stamp } from './state'
const a = useAtlas()
const t = a.target.trip!,
  s = a.target.stop
const mine = s && a.my(s)
const pics = ref([...(mine?.photos || [])])
const pick = ref(s ? mine?.pick || '' : t.cover || '')
const caption = ref(mine?.caption || '')
const pending = t.plans.filter((p) => p.status === 'pending')
const keep = ref<string[]>([])
const failed = ref<{ key: string; file: File }[]>([])
const moving = ref(false),
  to = ref(''),
  chosen = ref<string[]>([])
const target = computed(() => t.stops.find((x) => x.id === to.value))
const busyCount = ref(0)
async function batch(items: typeof failed.value) {
  if (a.busy) return
  a.busy = true
  a.error = ''
  failed.value = []
  try {
    for (const item of items) {
      busyCount.value++
      try {
        const id = await upload(item.file, item.key)
        if (!pics.value.includes(id)) pics.value.push(id)
        if (!pick.value) pick.value = id
      } catch (e) {
        failed.value.push(item)
        a.error = (e as Error).message
      }
    }
  } finally {
    a.busy = false
    busyCount.value = 0
  }
}
function files(event: Event) {
  const el = event.target as HTMLInputElement
  const items = Array.from(el.files || [], (file) => ({ key: requestKey(), file }))
  el.value = ''
  if (pics.value.length + items.length > 9) {
    a.error = '每人每站最多 9 张，请减少本次选择的数量'
    return
  }
  batch(items)
}
function remove(id: string) {
  pics.value = pics.value.filter((x) => x !== id)
  if (pick.value === id) pick.value = pics.value[0] || ''
}
function save() {
  if (!s)
    return a.send(
      '/atlas-trips/' + t.id + '/finish',
      {
        cover: pick.value || null,
        keep: Object.fromEntries(
          pending.filter((p) => keep.value.includes(p.id)).map((p) => [p.id, p.version]),
        ),
      },
      'POST',
      t.version,
      () => a.go(t, true),
    )
  if (moving.value && target.value)
    return a.send(
      '/atlas-stops/' + s.id + '/move',
      { photos: chosen.value, target_id: to.value, target_version: a.my(target.value)?.version || 0 },
      'POST',
      mine?.version,
    )
  a.send(
    '/atlas-stops/' + s.id + '/mine',
    { photos: pics.value, pick: pick.value || null, caption: caption.value },
    'PUT',
    mine?.version || 0,
    () => a.app.toast('已保存到这一站'),
  )
}
</script>
<template>
  <template v-if="!s">
    <p>{{ t.title }} · {{ t.stops.length }} 站 · {{ photos(t).length }} 张照片</p>
    <template v-if="photos(t).length"
      ><h3>选择封面</h3>
      <div class="photo-grid">
        <button v-for="id in photos(t)" :key="id" :aria-pressed="pick === id" @click="pick = id">
          <img :src="mediaUrl(id, true)" alt="封面候选" loading="lazy" /><Check v-if="pick === id" />
        </button></div
    ></template>
    <template v-if="pending.length"
      ><h3>还有 {{ pending.length }} 站没确认</h3>
      <small>勾选的地点会标为「本次未去」并留给下次，其余保持待确认。</small>
      <label class="row" v-for="p in pending" :key="p.id"
        ><input type="checkbox" :value="p.id" v-model="keep" />{{ p.day }} ·
        {{ a.spots[p.place_id].name }}</label
      ></template
    >
    <button class="btn primary" :disabled="a.busy" @click="save">确认成册</button>
  </template>
  <template v-else>
    <div class="between">
      <b>{{ a.spots[s.place_id].name }} · {{ stamp(s) }}</b
      ><small>{{ pics.length }} / 9 张</small>
    </div>
    <template v-if="moving">
      <p>勾选要移到同一行程另一站的照片。</p>
      <div class="photo-grid">
        <label v-for="pic in mine?.photos" :key="pic"
          ><img :src="mediaUrl(pic, true)" alt="移动照片" /><input
            type="checkbox"
            :value="pic"
            v-model="chosen"
        /></label>
      </div>
      <select v-model="to" aria-label="移到哪一站">
        <option value="">选择目标站</option>
        <option v-for="other in t.stops.filter((x) => x.id !== s?.id)" :key="other.id" :value="other.id">
          {{ a.spots[other.place_id].name }} · {{ other.day }} {{ stamp(other) }}
        </option>
      </select>
      <button class="btn" @click="moving = false">返回</button>
      <button class="btn primary" :disabled="!target || !chosen.length || a.busy" @click="save">
        确认移动
      </button>
    </template>
    <template v-else>
      <div class="photo-grid">
        <div v-for="pic in pics" :key="pic">
          <button @click="pick = pic" :aria-pressed="pick === pic">
            <img :src="mediaUrl(pic, true)" alt="选作代表照" /><Star v-if="pick === pic" fill="#ffc46d" />
          </button>
          <button class="discard" aria-label="移除照片" @click="remove(pic)" :disabled="a.busy">
            <X :size="15" />
          </button>
        </div>
        <label v-if="pics.length < 9" class="add-photos"
          ><Plus />上传照片<input
            type="file"
            multiple
            accept="image/jpeg,image/png,image/webp"
            aria-label="上传照片"
            @change="files"
            :disabled="a.busy || !!failed.length"
        /></label>
      </div>
      <small class="muted"
        >点照片选为代表照。每张最多 12 MiB，支持
        JPEG、PNG、WebP。保存为处理后的展示图，请自行保留原片。</small
      >
      <p v-if="busyCount">正在上传第 {{ busyCount }} 张…</p>
      <div v-if="failed.length" class="stack">
        <span>{{ failed.map((f) => f.file.name).join('、') }} 上传失败</span>
        <button class="btn" :disabled="a.busy" @click="batch(failed)">
          仅重试失败的 {{ failed.length }} 张
        </button>
        <button
          class="chip"
          @click="
            () => {
              failed = []
              a.error = ''
            }
          "
        >
          忽略失败项
        </button>
      </div>
      <textarea v-model="caption" maxlength="1000" placeholder="那天你记住了什么？"></textarea>
      <button
        v-if="
          mine?.photos.length &&
          t.stops.length > 1 &&
          pics.join() === mine.photos.join() &&
          caption === mine.caption &&
          pick === (mine.pick || '')
        "
        class="chip"
        @click="moving = true"
      >
        移动照片到另一站
      </button>
      <button class="btn primary" :disabled="a.busy || !!failed.length" @click="save">保存这一页</button>
    </template>
  </template>
</template>
