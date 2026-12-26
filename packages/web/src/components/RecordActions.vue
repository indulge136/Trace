<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Heart, MessageCircle, Bookmark } from 'lucide-vue-next'
import { api } from '@/api/client'
import { useApp } from '@/store'
import type { FeedRecord, Engagement } from '@/types'
const props = defineProps<{ record: FeedRecord; detail?: boolean }>()
const emit = defineEmits<{
  comment: []
  change: [state: Omit<Engagement, 'comment_count'>]
}>()
const app = useApp()
const router = useRouter()
const pending = ref(false)
const liked = ref(false),
  favorited = ref(false),
  likes = ref(0),
  favorites = ref(0)
function sync(record: FeedRecord) {
  liked.value = record.liked
  favorited.value = record.favorited
  likes.value = record.like_count
  favorites.value = record.favorite_count
}
watch(
  () => props.record,
  (record) => {
    if (!pending.value) sync(record)
  },
  { immediate: true },
)
async function toggle(kind: 'like' | 'favorite') {
  if (pending.value || !app.requireLogin()) return
  const id = props.record.id
  const enabled = kind === 'like' ? liked : favorited
  const count = kind === 'like' ? likes : favorites
  const path = kind === 'like' ? '/records/' + id + '/like' : '/favorites/record/' + id
  const previous = { enabled: enabled.value, count: count.value }
  enabled.value = !previous.enabled
  count.value = Math.max(0, previous.count + (enabled.value ? 1 : -1))
  pending.value = true
  try {
    const data = await api<Partial<Engagement> | null>(path, { method: enabled.value ? 'PUT' : 'DELETE' })
    if (data) {
      liked.value = data.liked ?? liked.value
      likes.value = data.like_count ?? likes.value
      favorited.value = data.favorited ?? favorited.value
      favorites.value = data.favorite_count ?? favorites.value
    }
    emit('change', {
      liked: liked.value,
      like_count: likes.value,
      favorited: favorited.value,
      favorite_count: favorites.value,
    })
    if (kind === 'favorite') app.toast(favorited.value ? '已加入我的收藏' : '已取消收藏')
  } catch (e) {
    enabled.value = previous.enabled
    count.value = previous.count
    app.toast((e as Error).message, 'error')
  } finally {
    pending.value = false
    if (id !== props.record.id) sync(props.record)
  }
}
function label(total: number, fallback: string) {
  if (!total) return props.detail ? '' : fallback
  return total >= 10000 ? Number((total / 10000).toFixed(1)) + '万' : total
}
function comment() {
  if (props.detail) emit('comment')
  else router.push('/records/' + props.record.id + '#comments')
}
</script>
<template>
  <div class="engagement" :class="{ detail }" @click.stop>
    <button
      type="button"
      :aria-label="liked ? '取消点赞' : '点赞'"
      :aria-pressed="liked"
      :disabled="pending"
      :class="{ liked }"
      @click="toggle('like')"
    >
      <Heart :size="detail ? 20 : 16" :fill="liked ? 'currentColor' : 'none'" /><span v-if="detail">{{
        liked ? '已赞' : '点赞'
      }}</span
      >{{ label(likes, '赞') }}
    </button>
    <button type="button" aria-label="评论" @click="comment">
      <MessageCircle :size="detail ? 20 : 16" /><span v-if="detail">评论</span
      >{{ label(record.comment_count, '评论') }}
    </button>
    <button
      type="button"
      :aria-label="favorited ? '取消收藏' : '收藏'"
      :aria-pressed="favorited"
      :disabled="pending"
      :class="{ favorited }"
      @click="toggle('favorite')"
    >
      <Bookmark :size="detail ? 20 : 16" :fill="favorited ? 'currentColor' : 'none'" /><span v-if="detail">{{
        favorited ? '已收藏' : '收藏'
      }}</span
      >{{ label(favorites, '收藏') }}
    </button>
  </div>
</template>
<style scoped>
.engagement {
  display: flex;
  flex: none;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
button {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.2;
  min-height: 38px;
  min-width: 42px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 0 6px;
  border-radius: 20px;
  transition:
    color 0.15s,
    background 0.15s,
    transform 0.15s;
  white-space: nowrap;
}
button:active {
  transform: scale(0.93);
}
button:disabled {
  opacity: 1;
}
.liked {
  color: #d13751;
}
.favorited {
  color: #a96609;
}
button[aria-pressed='true'] svg {
  animation: pop 0.28s ease-out;
}
.detail {
  width: 100%;
  margin: 0;
  justify-content: space-around;
  gap: 5px;
  color: #40554a;
  border-top: 1px solid var(--line);
  padding-top: 8px;
}
.detail button {
  font-size: 14px;
  min-height: 42px;
  gap: 6px;
  flex: 1;
}
@media (hover: hover) {
  button:hover {
    background: var(--soft);
    color: var(--brand);
  }
  button.liked:hover {
    color: #d13751;
  }
}
@media (max-width: 370px) {
  .detail button {
    font-size: 13px;
    gap: 3px;
    padding: 0 2px;
  }
  button {
    padding: 0 4px;
  }
}
@keyframes pop {
  0% {
    transform: scale(0.8);
  }
  55% {
    transform: scale(1.35);
  }
  100% {
    transform: scale(1);
  }
}
</style>
