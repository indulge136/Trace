<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Check,
  Copy,
  ChevronRight,
  Footprints,
  Link,
  Pencil,
  Plus,
  Search,
  Trash2,
  UserPlus,
  UsersRound,
} from 'lucide-vue-next'
import { api, post } from '@/api/client'
import Avatar from '@/components/Avatar.vue'
import Modal from '@/components/Modal.vue'
import { useApp } from '@/store'
import type { User } from '@/types'
import { allRows, change, useAction, type Group } from './common'
import Panel from './Panel.vue'
const app = useApp()
const { busy, error, run } = useAction()
const friends = ref<User[]>([])
const groups = ref<Group[]>([])
const query = ref('')
const results = ref<User[]>([])
const searched = ref(false)
const link = ref('')
const add = ref(false)
const editing = ref(false)
const current = ref<Group | null>(null)
const label = ref('')
const selected = ref<string[]>([])
const tab = ref('')
const group = computed(() => groups.value.find((g) => g.id === tab.value))
const shown = computed(() =>
  friends.value.filter((u) => !group.value || group.value.member_ids.includes(u.id)),
)
async function refresh() {
  ;[friends.value, groups.value] = await Promise.all([allRows<User>('/friends'), allRows<Group>('/groups')])
}
watch(
  () => app.me?.id,
  (id) => {
    friends.value = []
    groups.value = []
    link.value = ''
    results.value = []
    if (id) run(refresh)
  },
  { immediate: true },
)
function openEditor(item: Group | null) {
  current.value = item
  label.value = item?.name || ''
  selected.value = [...(item?.member_ids || [])]
  editing.value = true
}
function saveGroup() {
  run(async () => {
    const payload = { name: label.value.trim(), member_ids: selected.value }
    const g = current.value
    const data = g
      ? await change('/groups/' + g.id, payload, g.version, 'PATCH')
      : await post('/groups', payload)
    editing.value = false
    await refresh()
    tab.value = data.id
    app.toast('分组已保存')
  })
}
async function removeGroup(item: Group) {
  if (!(await app.confirm('删除「' + item.name + '」分组？已有好友和历史分享会保留。'))) return
  run(async () => {
    await change('/groups/' + item.id, undefined, item.version, 'DELETE')
    tab.value = ''
    editing.value = false
    await refresh()
  })
}
function search() {
  run(async () => {
    const value = encodeURIComponent(query.value.trim())
    const [exact, fuzzy] = await Promise.all([api('/users?handle=' + value), api('/users?q=' + value)])
    const unique = new Map<string, User>()
    for (const user of [...exact.items, ...fuzzy.items]) if (user.id !== app.me?.id) unique.set(user.id, user)
    results.value = [...unique.values()]
    searched.value = true
  })
}
function createLink() {
  run(async () => {
    const data = await post('/invites')
    link.value = location.origin + '/invite#token=' + encodeURIComponent(data.token)
  })
}
async function copyLink() {
  try {
    await navigator.clipboard.writeText(link.value)
    app.toast('邀请链接已复制')
  } catch {
    app.toast('请长按链接复制')
  }
}
</script>
<template>
  <Panel title="好友与分组" back="/me" :error="error">
    <template #actions
      ><button class="soc-btn primary" @click="add = true"><UserPlus />加好友</button></template
    >
    <div class="soc-stack">
      <RouterLink to="/inbox?tab=requests" class="soc-row soc-card requests">
        <UserPlus :size="20" /><span class="soc-grow">好友与联系申请</span>
        <span class="soc-muted">查看申请</span><ChevronRight :size="17" />
      </RouterLink>
      <div class="soc-rail" role="group" aria-label="按分组筛选好友">
        <button class="soc-tag" :aria-pressed="!tab" @click="tab = ''">全部 {{ friends.length }}</button>
        <button
          v-for="g in groups"
          :key="g.id"
          class="soc-tag"
          :aria-pressed="tab === g.id"
          @click="tab = g.id"
        >
          {{ g.name }} {{ g.member_ids.length }}
        </button>
        <button class="soc-btn ghost" @click="openEditor(null)"><Plus />新建分组</button>
      </div>
      <section class="soc-card soc-stack">
        <header v-if="group" class="soc-row">
          <h2 class="soc-grow">{{ group.name }}</h2>
          <button class="soc-btn" @click="openEditor(group || null)"><Pencil />管理分组</button>
        </header>
        <div v-if="!busy && !shown.length" class="soc-blank">
          <UsersRound />
          <p>{{ group ? '分组里还没有成员' : '还没有好友，试试搜索用户号' }}</p>
          <button class="soc-btn" @click="group && friends.length ? openEditor(group) : (add = true)">
            {{ group && friends.length ? '选择成员' : '添加好友' }}
          </button>
        </div>
        <div v-else class="soc-list">
          <RouterLink v-for="u in shown" :key="u.id" :to="'/users/' + u.id" class="soc-row">
            <Avatar :user="u" :size="48" />
            <div class="soc-grow">
              <h3>{{ u.display_name }}</h3>
              <p class="soc-muted">@{{ u.handle }}</p>
            </div>
            <span class="soc-tag"><Footprints :size="15" />看足迹</span>
          </RouterLink>
        </div>
      </section>
    </div>
    <Modal v-model="add" title="添加好友">
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div class="soc-stack soc-view" style="padding: 0">
        <form class="soc-row" @submit.prevent="search">
          <input
            v-model="query"
            class="soc-field soc-grow"
            placeholder="用户号或可搜索的昵称"
            aria-label="用户号或可搜索的昵称"
            @input="
              () => {
                searched = false
                results = []
              }
            "
          />
          <button class="soc-btn primary" :disabled="busy || !query.trim()"><Search />搜索</button>
        </form>
        <p v-if="searched && !results.length" class="soc-muted">没有找到用户，请确认用户号。</p>
        <RouterLink
          v-for="u in results"
          :key="u.id"
          class="soc-row"
          :to="'/users/' + u.id"
          @click="add = false"
        >
          <Avatar :user="u" />
          <div class="soc-grow">
            <h3>{{ u.display_name }}</h3>
            <p class="soc-muted">@{{ u.handle }}</p>
          </div>
          <span class="soc-muted">查看资料</span>
        </RouterLink>
        <button v-if="!link" class="soc-btn" :disabled="busy" @click="createLink">
          <Link />创建邀请链接
        </button>
        <template v-else>
          <label class="soc-label"
            >一次性邀请链接，7 天内有效<input
              readonly
              :value="link"
              class="soc-field"
              @focus="($event.target as HTMLInputElement).select()"
          /></label>
          <button class="soc-btn" @click="copyLink"><Copy />复制链接</button>
        </template>
      </div>
    </Modal>
    <Modal v-model="editing" :title="current ? '管理分组' : '新建分组'">
      <form class="soc-view soc-stack" style="padding: 0" @submit.prevent="saveGroup">
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <label class="soc-label"
          >分组名称<input
            v-model="label"
            class="soc-field"
            maxlength="40"
            required
            placeholder="给这组好友起个名字"
        /></label>
        <p class="soc-muted">修改分组仅影响以后分享。过去的收件人可在原足迹中调整。</p>
        <label v-for="u in friends" :key="u.id" class="soc-row"
          ><Avatar :user="u" /><span class="soc-grow">{{ u.display_name }}</span
          ><input type="checkbox" v-model="selected" :value="u.id"
        /></label>
        <div class="soc-row">
          <button v-if="current" type="button" class="soc-btn danger" @click="removeGroup(current)">
            <Trash2 />删除
          </button>
          <button class="soc-btn primary soc-grow" :disabled="busy || !label.trim()">
            <Check />保存分组
          </button>
        </div>
      </form>
    </Modal>
  </Panel>
</template>

<style scoped>
.requests {
  background: var(--soft);
  border-color: #d6ecdc;
  font-weight: 650;
  gap: 6px;
}
.requests .soc-muted {
  color: var(--brand-strong);
}
.soc-list .soc-tag {
  padding: 8px 12px;
  cursor: pointer;
}
</style>
