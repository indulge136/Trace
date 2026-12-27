<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { FilePenLine, Trash2 } from 'lucide-vue-next'
import { api, mediaUrl } from '@/api/client'
import { useApp } from '@/store'
import { allPages, type Draft } from './shared'
const app = useApp(),
  items = ref<Draft[]>([]),
  busy = ref(true)
async function discard(d: Draft) {
  if (!(await app.confirm('放弃这份草稿？'))) return
  try {
    await api('/record-drafts/' + d.id, { method: 'DELETE' })
    items.value = items.value.filter((i) => i.id !== d.id)
  } catch (e) {
    app.toast((e as Error).message, 'error')
  }
}
onMounted(async () => {
  try {
    items.value = await allPages('/record-drafts')
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    busy.value = false
  }
})
</script>
<template>
  <section class="page">
    <header class="page-title mobile-toolbar">
      <h1>草稿箱</h1>
      <RouterLink class="btn primary" to="/record"><FilePenLine :size="17" />写新足迹</RouterLink>
    </header>
    <div class="stack">
      <article v-for="d in items" :key="d.id" class="card row">
        <RouterLink class="row grow" :to="'/record?draft=' + d.id"
          ><img
            v-if="d.media_ids.length"
            :src="mediaUrl(d.media_ids[0], true)"
            width="64"
            height="64"
            alt="草稿图片"
          /><FilePenLine v-else />
          <div>
            <b>{{ d.payload.body?.slice(0, 60) || (d.has_voice ? '语音足迹' : '未命名草稿') }}</b>
            <p class="small muted">
              {{ d.source_record_id ? '修改记录' : '新增记录' }} ·
              {{ new Date(d.updated_at).toLocaleString() }}
            </p>
          </div> </RouterLink
        ><button class="icon-btn" aria-label="删除草稿" @click="discard(d)"><Trash2 :size="18" /></button>
      </article>
      <div v-if="!items.length && !busy" class="empty card"><FilePenLine />还没有未完成的足迹</div>
    </div>
  </section>
</template>
<style scoped>
.page {
  max-width: 740px;
}
article {
  gap: 6px;
}
article .row {
  gap: 14px;
}
article b {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  margin-bottom: 3px;
}
article a:hover b {
  color: var(--brand);
}
article .icon-btn:hover {
  color: var(--danger);
}
article a > svg,
img {
  width: 64px;
  height: 64px;
  flex: none;
  object-fit: cover;
  border-radius: 15px;
}
article a > svg {
  color: var(--brand);
  background: var(--soft);
  padding: 19px;
}
</style>
