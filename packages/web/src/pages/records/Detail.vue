<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { MapPin, PenLine, Trash2, CalendarDays, Footprints, ChevronLeft, NotebookPen } from 'lucide-vue-next'
import type { FeedRecord } from '@/types'
import { api, mediaUrl, post } from '@/api/client'
import { useApp } from '@/store'
import { permissions, reactions, recordTime } from './shared'
import Avatar from '@/components/Avatar.vue'
import RecordActions from '@/components/RecordActions.vue'
import PostKind from '@/components/PostKind.vue'
import MateSuggestion from '@/components/MateSuggestion.vue'
import Comments from './Comments.vue'
import ReportButton from '@/components/ReportButton.vue'
import Modal from '@/components/Modal.vue'
const app = useApp(),
  route = useRoute(),
  router = useRouter()
const path = '/records/' + route.params.id
const item = ref<FeedRecord>(),
  error = ref(''),
  loading = ref(false),
  photo = ref('')
const mine = computed(() => !!item.value && item.value.author.id === app.me?.id)
const comments = ref<InstanceType<typeof Comments>>()
function back() {
  history.state?.back ? router.back() : router.replace('/')
}
let generation = 0
async function load() {
  const token = ++generation
  try {
    const result = await api<FeedRecord>(path)
    if (token !== generation) return
    item.value = result
    if (!result.media_ids.includes(photo.value)) photo.value = ''
    error.value = ''
  } catch (e) {
    if (token === generation) {
      error.value = (e as Error).message
      item.value = undefined
      photo.value = ''
    }
  }
}
async function act(type: 'delete' | 'private' | 'reaction', kind?: string) {
  if (!item.value || loading.value) return
  if (
    type !== 'reaction' &&
    !(await app.confirm(
      type === 'delete' ? '确定删除这条足迹及关联图片吗？' : '收回后这条记录将仅自己可见。',
    ))
  )
    return
  loading.value = true
  try {
    if (type === 'delete') {
      await api(path, { method: 'DELETE' })
      router.replace('/me/records')
      return
    }
    if (type === 'private')
      await api(path + '/audience', {
        method: 'PUT',
        headers: { 'If-Match': String(item.value.version) },
        body: JSON.stringify({ visibility: 'private', recipient_ids: [] }),
      })
    else if (item.value.my_reaction === kind) await api(path + '/reaction', { method: 'DELETE' })
    else await post(path + '/reaction', { kind }, 'PUT')
    await load()
  } catch (e) {
    app.toast((e as Error).message, 'error')
  } finally {
    loading.value = false
  }
}
let timer = 0
onMounted(() => {
  load()
  window.addEventListener('focus', load)
  timer = window.setInterval(() => {
    if (!document.hidden && !loading.value) load()
  }, 20000)
})
onBeforeUnmount(() => {
  window.removeEventListener('focus', load)
  clearInterval(timer)
})
</script>
<template>
  <section class="page entry">
    <header class="page-title" :class="{ own: mine }">
      <button class="btn sm desktop-back" @click="back"><ChevronLeft :size="17" />返回</button
      ><RouterLink v-if="mine" to="/record" class="btn sm"><Footprints :size="17" />再记一条</RouterLink>
    </header>
    <div v-if="error" class="empty card">{{ error }}<RouterLink to="/" class="btn">回到首页</RouterLink></div>
    <article v-else-if="item" class="card stack">
      <header class="between">
        <RouterLink :to="'/users/' + item.author.id" class="row author"
          ><Avatar :user="item.author" :size="44" /><span
            ><b>{{ item.author.display_name }}</b
            ><small class="muted">{{ recordTime(item) }} · {{ permissions[item.visibility] }}</small></span
          ></RouterLink
        >
        <div class="row">
          <PostKind :kind="item.kind" /><ReportButton v-if="!mine" kind="record" :id="item.id" />
        </div>
      </header>
      <div
        v-if="item.media_ids.length"
        class="gallery"
        :class="{
          single: item.media_ids.length === 1,
          pair: item.media_ids.length === 2 || item.media_ids.length === 4,
        }"
      >
        <button v-for="mid in item.media_ids" :key="mid" @click="photo = mid">
          <img :src="mediaUrl(mid, item.media_ids.length > 1)" alt="查看足迹照片" />
        </button>
      </div>
      <p class="body-text">{{ item.body }}</p>
      <div v-if="item.kind === 'review'" class="experience">
        <div class="row wrap">
          <b><NotebookPen :size="16" /> 地点体验</b
          ><span v-if="item.experience.cost_minor != null">人均 ¥{{ item.experience.cost_minor / 100 }}</span
          ><span v-if="item.experience.wait_min != null">等候 {{ item.experience.wait_min }} 分钟</span>
        </div>
        <p v-if="item.experience.highlights">亮点 · {{ item.experience.highlights }}</p>
        <p v-if="item.experience.tips">提醒 · {{ item.experience.tips }}</p>
      </div>
      <div v-if="item.place || item.topics.length" class="row wrap">
        <RouterLink v-if="item.place" class="chip active" :to="'/places/' + item.place.id"
          ><MapPin :size="15" />{{ item.place.name }}</RouterLink
        ><span class="pill" v-for="t in item.topics" :key="t.name">#{{ t.name }}</span>
      </div>
      <RecordActions :record="item" detail @comment="comments?.focus()" />
      <MateSuggestion v-if="item.visibility === 'public'" :record="item" />
      <section v-if="mine && item.recipients?.length" class="stack">
        <h3>仅分享给</h3>
        <div class="row wrap">
          <span v-for="r in item.recipients" :key="r.id" class="row"
            ><Avatar :user="r" :size="28" />{{ r.display_name
            }}<b v-if="r.reaction">· {{ reactions[r.reaction] }}</b></span
          >
        </div>
      </section>
      <div v-if="!mine && item.visibility === 'selected'" class="row wrap">
        <button
          v-for="(name, key) in reactions"
          :key="key"
          class="chip"
          :class="{ active: item.my_reaction === key }"
          :aria-pressed="item.my_reaction === key"
          @click="act('reaction', String(key))"
        >
          {{ item.my_reaction === key ? '已回应 · ' : '' }}{{ name }}
        </button>
      </div>
      <footer v-if="mine" class="row wrap controls">
        <RouterLink class="btn sm" :to="'/record?edit=' + item.id"
          ><PenLine :size="15" />编辑与分享</RouterLink
        ><button class="btn sm" v-if="item.visibility !== 'private'" @click="act('private')">收回</button
        ><RouterLink class="btn sm" :to="'/day/' + item.author.id + '?date=' + item.occurred_at.slice(0, 10)"
          ><CalendarDays :size="15" />查看这一天</RouterLink
        ><button type="button" class="icon-btn" aria-label="删除足迹" @click="act('delete')">
          <Trash2 :size="17" />
        </button>
      </footer>
    </article>
    <Comments
      v-if="item"
      ref="comments"
      :key="item.id"
      :record="item"
      @count="item.comment_count = $event"
      @unavailable="load"
    />
    <Modal :model-value="!!photo" title="照片" @update:model-value="photo = ''"
      ><img v-if="photo" :src="mediaUrl(photo)" alt="足迹原图"
    /></Modal>
  </section>
</template>
<style scoped>
.entry {
  max-width: 740px;
}
.entry small {
  display: block;
}
.author b {
  font-size: 16px;
}
.author:hover b {
  color: var(--brand);
}
.body-text {
  white-space: pre-wrap;
  font-size: 17px;
  line-height: 1.8;
}
.body-text:empty {
  display: none;
}
.gallery {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
  border-radius: 16px;
  overflow: hidden;
}
.gallery button {
  border-radius: 7px;
  overflow: hidden;
  cursor: zoom-in;
  outline-offset: -4px;
}
.gallery button:focus-visible {
  outline: 3px solid var(--sun);
}
.gallery.pair {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.gallery img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  transition: transform 0.24s ease;
}
@media (hover: hover) {
  .gallery:not(.single) button:hover img {
    transform: scale(1.03);
  }
}
.gallery.single {
  grid-template-columns: 1fr;
}
.single img {
  aspect-ratio: auto;
  max-height: 510px;
  object-fit: contain;
  background: var(--bg);
}
.controls {
  padding-top: 18px;
  border-top: 1px solid var(--line);
}
.controls button:last-child {
  margin-left: auto;
  color: var(--danger);
}
.experience {
  background: #fff8e6;
  padding: 15px;
  border-radius: 16px;
  font-size: 14px;
  color: #85471d;
}
.experience .row {
  gap: 5px 14px;
}
.experience b {
  margin-right: auto;
}
.experience p {
  margin-top: 6px;
  color: #665240;
}
@media (max-width: 899px) {
  .desktop-back,
  .page-title:not(.own) {
    display: none;
  }
  .page-title.own {
    justify-content: flex-end;
    margin-bottom: 10px;
  }
  .entry .between {
    gap: 6px;
  }
  .entry .between .row {
    gap: 6px;
  }
  .entry .between .row:last-child {
    flex: none;
  }
  .entry small {
    font-size: 12px;
  }
  .controls {
    gap: 5px;
    padding-top: 12px;
  }
  .controls .btn {
    padding-inline: 9px;
    gap: 4px;
  }
  .body-text {
    font-size: 16px;
  }
}
</style>
