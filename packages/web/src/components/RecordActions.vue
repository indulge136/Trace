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
  change: [state: Omit<Engagement, 'comment_count'>, id: string]
}>()
const app = useApp()
const router = useRouter()
const pending = ref(false)
function engagement({ liked, favorited, like_count, favorite_count }: Engagement) {
  return { liked, favorited, like_count, favorite_count }
}
const state = ref(engagement(props.record))
watch(
  () => props.record,
  (record, before) => {
    if (!pending.value || record.id !== before.id) state.value = engagement(record)
  },
)
async function toggle(kind: 'like' | 'favorite') {
  if (pending.value || !app.requireLogin()) return
  const id = props.record.id
  const enabled = kind === 'like' ? 'liked' : 'favorited'
  const count = kind === 'like' ? 'like_count' : 'favorite_count'
  const path = kind === 'like' ? '/records/' + id + '/like' : '/favorites/record/' + id
  const previous = state.value
  const next = { ...previous, [enabled]: !previous[enabled] }
  next[count] = Math.max(0, previous[count] + (next[enabled] ? 1 : -1))
  state.value = next
  pending.value = true
  try {
    const data = await api<Partial<Engagement> | null>(path, { method: next[enabled] ? 'PUT' : 'DELETE' })
    // A swipe can change the displayed post before the server replies.
    const saved = {
      liked: data?.liked ?? next.liked,
      like_count: data?.like_count ?? next.like_count,
      favorited: data?.favorited ?? next.favorited,
      favorite_count: data?.favorite_count ?? next.favorite_count,
    }
    if (id === props.record.id) state.value = saved
    emit('change', saved, id)
    if (kind === 'favorite') app.toast(saved.favorited ? '已加入我的收藏' : '已取消收藏')
  } catch (e) {
    if (id === props.record.id) state.value = previous
    app.toast((e as Error).message, 'error')
  } finally {
    pending.value = false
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
      :aria-label="state.liked ? '取消点赞' : '点赞'"
      :aria-pressed="state.liked"
      :disabled="pending"
      :class="{ liked: state.liked }"
      @click="toggle('like')"
    >
      <Heart :size="detail ? 20 : 16" :fill="state.liked ? 'currentColor' : 'none'" /><span v-if="detail">{{
        state.liked ? '已赞' : '点赞'
      }}</span
      >{{ label(state.like_count, '赞') }}
    </button>
    <button type="button" aria-label="评论" @click="comment">
      <MessageCircle :size="detail ? 20 : 16" /><span v-if="detail">评论</span
      >{{ label(record.comment_count, '评论') }}
    </button>
    <button
      type="button"
      :aria-label="state.favorited ? '取消收藏' : '收藏'"
      :aria-pressed="state.favorited"
      :disabled="pending"
      :class="{ favorited: state.favorited }"
      @click="toggle('favorite')"
    >
      <Bookmark :size="detail ? 20 : 16" :fill="state.favorited ? 'currentColor' : 'none'" /><span
        v-if="detail"
        >{{ state.favorited ? '已收藏' : '收藏' }}</span
      >{{ label(state.favorite_count, '收藏') }}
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
