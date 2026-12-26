<script setup lang="ts">
import { defineAsyncComponent, onMounted, ref } from 'vue'
import { Camera, X } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { api, mediaUrl } from '@/api/client'
import type { FeedRecord } from '@/types'
import { useApp } from '@/store'
import PhotoViewer from '@/components/PhotoViewer.vue'

const MatchCamera = defineAsyncComponent(() => import('./MatchCamera.vue'))
const props = defineProps<{ placeId: string; disabled: boolean }>()
const emit = defineEmits<{ accept: [file: File]; reference: [photo: string] }>()
const route = useRoute()
const app = useApp()
const preview = ref('')
const photo = ref('')
const day = ref('')
const camera = ref(false)
const unavailable = ref(false)
onMounted(async () => {
  const { revisit, frame } = route.query
  if (typeof revisit !== 'string') return
  try {
    const entry = await api<FeedRecord>('/records/' + encodeURIComponent(revisit))
    const index = Number(frame || 0)
    if (entry.author.id === app.me?.id && entry.place?.id === props.placeId && entry.media_ids[index]) {
      photo.value = entry.media_ids[index]
      emit('reference', photo.value)
      day.value = entry.occurred_at.slice(0, 10)
    } else unavailable.value = true
  } catch {
    unavailable.value = true
  }
})
function hide() {
  photo.value = ''
  emit('reference', '')
}
function accept(file: File) {
  camera.value = false
  emit('accept', file)
}
</script>
<template>
  <section v-if="photo" class="guide">
    <button class="thumb" type="button" aria-label="查看参考照" @click="preview = photo">
      <img :src="mediaUrl(photo, true)" alt="" />
    </button>
    <div>
      <b><span>老地方 · </span>参考照</b><small>{{ day.replaceAll('-', '.') }}</small>
    </div>
    <button class="shoot" type="button" :disabled="disabled" @click="camera = true">
      <Camera :size="17" />照着拍
    </button>
    <button type="button" class="dismiss" aria-label="移除参考照" @click="hide">
      <X :size="16" />
    </button>
    <MatchCamera v-if="camera" :reference="photo" :day="day" @close="camera = false" @accept="accept" />
    <PhotoViewer v-if="preview" v-model="preview" :ids="[photo]" title="参考照" />
  </section>
  <p v-else-if="unavailable" class="small muted">参考照暂时无法查看，可以继续记录。</p>
</template>
<style scoped>
.guide {
  display: flex;
  align-items: center;
  padding: 8px 4px 8px 8px;
  gap: 10px;
  border-radius: 16px;
  background: #eff7e8;
  color: #1c603e;
}
.thumb,
.thumb img {
  display: block;
  width: 50px;
  height: 50px;
  object-fit: cover;
  border-radius: 11px;
}
.guide b {
  display: block;
  font-size: 14px;
}
.guide small {
  display: block;
  font-variant-numeric: tabular-nums;
  font-size: 12px;
}
.shoot,
.dismiss {
  min-height: 39px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.shoot {
  flex: none;
  white-space: nowrap;
  margin-left: auto;
  gap: 5px;
  background: white;
  border-radius: 14px;
  font-weight: 700;
  font-size: 14px;
  padding: 0 11px;
}
.dismiss {
  width: 32px;
}
@media (max-width: 389px) {
  .guide {
    gap: 6px;
  }
  .guide b,
  .shoot {
    font-size: 13px;
  }
  .shoot {
    padding-inline: 6px;
  }
  .thumb,
  .thumb img {
    width: 42px;
    height: 42px;
  }
}
@media (max-width: 360px) {
  .guide b span {
    display: none;
  }
  .guide .dismiss {
    width: 28px;
  }
}
</style>
