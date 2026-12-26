<script setup lang="ts">
import { ref, onMounted, computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '@/api/client'
import { useAtlas, type Entry, type Member } from './state'
import type { User, Page } from '@/types'
const a = useAtlas()
const friends = ref<User[]>([]),
  archive = ref<Entry[]>([]),
  friend = ref(String(useRoute().query.invite || '')),
  q = ref('')
const available = computed(() => friends.value.filter((f) => !a.members.some((m) => m.partner.id === f.id)))
const canInvite = computed(() => available.value.some((f) => f.id === friend.value))
let seq = 0
async function search() {
  const key = ++seq
  try {
    const r = await api<Page<User>>('/friends?limit=100&q=' + encodeURIComponent(q.value))
    if (key !== seq) return
    friends.value = r.items
    if (!canInvite.value) friend.value = ''
  } catch (e) {
    a.error = (e as Error).message
  }
}
watch(q, () => {
  friend.value = ''
  search()
})
async function load() {
  try {
    archive.value = await api<Entry[]>('/atlas-archive')
  } catch (e) {
    a.error = (e as Error).message
  }
}
onMounted(() => {
  search()
  load()
})
async function leave(m: Member) {
  if (
    m.status === 'active' &&
    !(await a.app.confirm(
      '解除后，两人将无法访问共同地图册，各自只能取回或删除本人投稿。重新邀请将创建空白新册。确定解除？',
    ))
  )
    return
  await a.send('/atlases/' + m.id + '/membership', undefined, 'DELETE', m.version, () => a.go())
  await load()
}
async function erase(e: Entry) {
  if (await a.app.confirm('确认删除这份投稿及照片？此操作无法撤销。')) {
    await a.send('/atlas-archive/' + e.id, undefined, 'DELETE', e.version)
    await load()
  }
}
</script>
<template>
  <div class="stack">
    <div v-for="m in a.members" :key="m.id" class="card stack">
      <div class="between wrap">
        <b>{{ m.partner.display_name }} · @{{ m.partner.handle }}</b
        ><small>{{
          m.status === 'active' ? '共同地图册' : m.incoming ? '邀请你加入' : '等待对方确认'
        }}</small>
      </div>
      <div class="row wrap">
        <button
          v-if="m.status === 'pending' && m.incoming"
          class="btn primary"
          @click="
            a.send('/atlases/invitations/' + m.id + '/accept', {}, 'POST', m.version, () =>
              a.go(undefined, false, undefined, m.id),
            )
          "
        >
          接受邀请
        </button>
        <button v-if="m.status === 'active'" class="btn" @click="a.go(undefined, false, undefined, m.id)">
          打开地图册
        </button>
        <button v-if="!m.demo" class="btn danger" @click="leave(m)">
          {{ m.status === 'active' ? '解除地图册' : m.incoming ? '拒绝邀请' : '撤回邀请' }}
        </button>
      </div>
    </div>
    <form
      v-if="!a.member?.demo"
      class="card stack"
      @submit.prevent="
        a.send('/atlases/invitations', { user_id: friend }, 'POST', undefined, () => {
          friend = ''
          a.app.toast('邀请已发送')
        })
      "
    >
      <div class="between">
        <h2>邀请好友</h2>
        <RouterLink class="chip" to="/me/friends">添加好友</RouterLink>
      </div>
      <input v-model="q" type="search" placeholder="查找好友昵称或用户号" />
      <select v-model="friend" required aria-label="选择好友">
        <option value="">
          {{ available.length ? '选择一位好友' : '暂无可邀请的好友' }}
        </option>
        <option v-for="f in available" :key="f.id" :value="f.id">
          {{ f.display_name }} · @{{ f.handle }}
        </option>
      </select>
      <button class="btn primary" :disabled="!canInvite || a.busy">发送邀请</button>
    </form>
    <div v-if="archive.length" class="card stack">
      <h3>已解除地图册 · 我的投稿</h3>
      <div v-for="e in archive" :key="e.id" class="stack">
        <p>{{ e.caption }}</p>
        <div class="row wrap">
          <a
            v-for="(id, i) in e.photos"
            :key="id"
            class="chip"
            :href="'/api/v1/atlas-archive/' + e.id + '/' + id"
            download
            >下载照片 {{ i + 1 }}</a
          >
          <button class="chip" @click="erase(e)">删除投稿</button>
        </div>
      </div>
    </div>
  </div>
</template>
