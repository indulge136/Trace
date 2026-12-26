<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Camera, Check, Download, LogOut, ShieldCheck, Trash2 } from 'lucide-vue-next'
import { api, post, upload } from '@/api/client'
import { useApp } from '@/store'
import type { User, Place } from '@/types'
import Avatar from '@/components/Avatar.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import Modal from '@/components/Modal.vue'
import Panel from './Panel.vue'
import { allRows, change, dateTime, notificationKinds, useAction } from './common'

type Device = { id: string; current: boolean; created_at: string; expires_at: string }
const router = useRouter()
const app = useApp()
const { busy, error, run } = useAction()
const route = useRoute()
const tab = ref(route.query.tab === 'alerts' ? 'alerts' : 'profile')
const tabs: Record<string, string> = {
  profile: '个人资料',
  privacy: '隐私',
  alerts: '通知',
  security: '账号与安全',
}
const profile = ref<User & { version?: number }>()
const topics = ref('')
const settings = ref<Record<string, any>>({})
const friends = ref<User[]>([])
const blocks = ref<{ id: string; display_name: string }[]>([])
const home = ref<Place | null>(null)
const devices = ref<Device[]>([])
const oldPassword = ref('')
const newPassword = ref('')
const deletePassword = ref('')
const quitting = ref(false)
const stale = ref(false)
const options = [
  { key: 'discoverable', name: '允许通过昵称找到我', hint: '关闭后仍能用完整用户号查找。' },
  { key: 'show_interests', name: '在资料页展示兴趣', hint: '你可以随时修改兴趣列表。' },
  { key: 'allow_stranger_contact', name: '接受陌生人的联系申请', hint: '申请通过后才可以私聊。' },
  { key: 'personalization', name: '个性化推荐', hint: '从近期公开足迹中提取兴趣，辅助匹配饭搭子。' },
]
async function loadSecurity() {
  ;[devices.value, blocks.value] = await Promise.all([
    api('/me/sessions').then((r) => r.items),
    api('/blocks').then((r) => r.items),
  ])
}
async function load() {
  const current = await api('/me')
  if (current.id !== app.me?.id) return
  profile.value = current
  settings.value = current.settings
  topics.value = current.interests.join('、')
  home.value = null
  stale.value = false
  if (current.settings.home_node_id) {
    try {
      home.value = await api('/places/' + current.settings.home_node_id)
    } catch {
      home.value = null
    }
  }
  friends.value = await allRows<User>('/friends')
  await loadSecurity()
}
watch(
  () => app.me?.id,
  (id) => {
    profile.value = undefined
    if (id) run(load)
  },
  { immediate: true },
)
async function photo(event: Event) {
  const input = event.currentTarget as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (file)
    await run(async () => {
      const id = await upload(file)
      if (profile.value) profile.value.avatar_id = id
    })
}
function save() {
  run(async () => {
    const user = profile.value!
    try {
      const next = await change(
        '/me',
        {
          display_name: user.display_name,
          avatar_id: user.avatar_id,
          bio: user.bio,
          timezone: user.timezone,
          interests: topics.value
            .split(/[，,、\n]/)
            .map((t) => t.trim())
            .filter(Boolean),
          settings: { ...settings.value, home_node_id: home.value?.id || null },
        },
        user.version,
        'PATCH',
      )
      profile.value = next
      await app.refresh()
      app.toast('设置已保存')
    } catch (e) {
      stale.value = (e as { status?: number }).status === 412
      throw e
    }
  })
}
async function endSession(device: Device) {
  if (!(await app.confirm('退出这台设备上的登录？'))) return
  run(async () => {
    await api('/me/sessions/' + device.id, { method: 'DELETE' })
    await loadSecurity()
  })
}
function password() {
  run(async () => {
    await post(
      '/me/password',
      { current_password: oldPassword.value, new_password: newPassword.value },
      'PUT',
    )
    oldPassword.value = ''
    newPassword.value = ''
    await loadSecurity()
    app.toast('密码已更新，其他设备已退出')
  })
}
function exportRecords() {
  run(async () => {
    const task = await post('/me/exports')
    const link = document.createElement('a')
    link.href = task.download_url
    link.download = 'trace-export.zip'
    link.click()
  })
}
async function leave(remove: boolean) {
  if (!remove && !(await app.confirm('确定退出当前账号？'))) return
  run(async () => {
    if (remove) await post('/me', { current_password: deletePassword.value }, 'DELETE')
    else await post('/auth/logout')
    deletePassword.value = ''
    quitting.value = false
    await app.refresh()
    await router.replace('/login')
  })
}
function unblock(id: string) {
  run(async () => {
    await api('/blocks/' + id, { method: 'DELETE' })
    await loadSecurity()
    app.toast('已解除屏蔽')
  })
}
</script>
<template>
  <Panel title="账号与隐私" back="/me" :error="error">
    <template #actions
      ><button class="soc-btn ghost" :disabled="busy" @click="leave(false)">
        <LogOut />退出登录
      </button></template
    >
    <div v-if="profile">
      <nav class="soc-tabs">
        <button
          v-for="(title, key) in tabs"
          :key="key"
          :aria-current="tab === key ? 'page' : undefined"
          @click="tab = key"
        >
          {{ title }}
        </button>
      </nav>
      <div v-if="tab === 'security'" class="soc-stack">
        <form class="soc-card soc-stack" @submit.prevent="password">
          <h2>修改密码</h2>
          <label class="soc-label"
            >当前密码<input
              type="password"
              autocomplete="current-password"
              class="soc-field"
              v-model="oldPassword"
              required
          /></label>
          <label class="soc-label"
            >新密码<input
              type="password"
              autocomplete="new-password"
              class="soc-field"
              v-model="newPassword"
              placeholder="至少 8 个字符"
              minlength="8"
              required
          /></label>
          <button class="soc-btn primary" :disabled="busy"><ShieldCheck />修改密码并退出其他设备</button>
        </form>
        <section class="soc-card soc-stack">
          <h2>登录会话</h2>
          <div v-for="d in devices" :key="d.id" class="soc-row">
            <div class="soc-grow">
              <h3>{{ d.current ? '当前设备' : '其他设备' }} · {{ dateTime(d.created_at) }} 登录</h3>
              <p class="soc-muted">{{ dateTime(d.expires_at) }} 到期</p>
            </div>
            <button v-if="!d.current" class="soc-btn" :disabled="busy" @click="endSession(d)">退出</button>
          </div>
        </section>
        <div class="soc-card soc-stack">
          <button class="soc-btn" :disabled="busy" @click="exportRecords">
            <Download />导出我的足迹与照片
          </button>
          <button class="soc-btn danger" @click="quitting = true"><Trash2 />注销账号</button>
        </div>
      </div>
      <form v-else class="soc-stack" @submit.prevent="save">
        <section v-if="tab === 'profile'" class="soc-card soc-stack">
          <div class="soc-flex edit-avatar">
            <Avatar :user="profile" :size="62" />
            <label class="soc-btn replace"
              ><Camera />更换头像<input type="file" accept="image/jpeg,image/png,image/webp" @change="photo"
            /></label>
            <button
              type="button"
              v-if="profile.avatar_id"
              class="soc-btn ghost"
              @click="profile.avatar_id = null"
            >
              移除头像
            </button>
          </div>
          <p class="soc-muted soc-long">用户号 @{{ profile.handle }}</p>
          <label class="soc-label"
            >昵称<input v-model="profile.display_name" class="soc-field" maxlength="30" required
          /></label>
          <label class="soc-label"
            >个人简介<textarea
              v-model="profile.bio"
              class="soc-field"
              rows="3"
              maxlength="240"
              placeholder="介绍一下自己"
            />
          </label>
          <label class="soc-label"
            >我的兴趣<input v-model="topics" class="soc-field" placeholder="多个兴趣用顿号隔开"
          /></label>
          <div class="soc-label">
            常驻地（仅自己可见）<PlacePicker v-model="home" placeholder="选择常驻地" />
          </div>
          <label class="soc-label"
            >时区<input v-model="profile.timezone" class="soc-field" list="timezones" required
          /></label>
          <datalist id="timezones">
            <option
              v-for="zone in ['Asia/Shanghai', 'Asia/Tokyo', 'America/New_York', 'Europe/London', 'UTC']"
              :key="zone"
              :value="zone"
            />
          </datalist>
        </section>
        <template v-else-if="tab === 'privacy'">
          <section class="soc-list soc-card">
            <label class="soc-row" v-for="option in options" :key="option.key"
              ><span class="soc-grow"
                >{{ option.name }}<br /><span class="soc-muted">{{ option.hint }}</span></span
              ><input class="toggle" type="checkbox" v-model="settings[option.key]"
            /></label>
          </section>
          <section class="soc-card soc-stack">
            <h2>常用收件人</h2>
            <p class="soc-muted">在分享时快速选取，发布前可以随时调整。</p>
            <RouterLink v-if="!friends.length" class="soc-btn" to="/me/friends">添加好友</RouterLink>
            <label v-for="u in friends" :key="u.id" class="soc-row"
              ><Avatar :user="u" /><span class="soc-grow">{{ u.display_name }}</span
              ><input type="checkbox" :value="u.id" v-model="settings.default_recipient_ids"
            /></label>
          </section>
          <section class="soc-card soc-stack">
            <h2>已屏蔽的用户</h2>
            <p v-if="!blocks.length" class="soc-muted">暂无屏蔽</p>
            <div v-for="u in blocks" :key="u.id" class="soc-row">
              <span class="soc-grow">{{ u.display_name }}</span
              ><button class="soc-btn" type="button" :disabled="busy" @click="unblock(u.id)">解除屏蔽</button>
            </div>
          </section>
        </template>
        <section v-else class="soc-card soc-list">
          <h2>静音以下通知</h2>
          <label class="soc-row" v-for="(name, k) in notificationKinds" :key="k">
            <span class="soc-grow">{{ name }}</span
            ><input class="toggle" type="checkbox" v-model="settings.muted" :value="k" />
          </label>
        </section>
        <button v-if="stale" type="button" class="soc-btn" @click="run(load)">
          放弃当前编辑并加载最新设置
        </button>
        <button class="soc-btn primary" :disabled="busy"><Check />保存设置</button>
      </form>
      <Modal v-model="quitting" title="注销账号">
        <form class="stack" @submit.prevent="leave(true)">
          <p>注销后将退出全部设备，清除好友关系并停止展示内容。建议先导出自己的照片和记录。</p>
          <label class="field"
            >输入当前密码确认<input
              type="password"
              autocomplete="current-password"
              v-model="deletePassword"
              required
          /></label>
          <p v-if="error" class="error">{{ error }}</p>
          <button class="btn danger" :disabled="busy || !deletePassword">确认注销</button>
        </form>
      </Modal>
    </div>
  </Panel>
</template>

<style scoped>
.edit-avatar {
  gap: 12px;
}
.edit-avatar :deep(.user-pic) {
  box-shadow: 0 0 0 4px var(--soft);
  margin: 4px;
}
.replace {
  position: relative;
  overflow: hidden;
}
.replace input {
  position: absolute;
  inset: 0;
  width: 100%;
  opacity: 0;
  cursor: pointer;
}
.replace:focus-within {
  outline: 3px solid var(--brand);
  outline-offset: 2px;
}
label.soc-row {
  cursor: pointer;
}
@media (forced-colors: none) {
  .soc-row input.toggle {
    cursor: pointer;
    appearance: none;
    width: 44px;
    height: 26px;
    padding: 3px;
    margin: 0;
    border: 0;
    background: #78897d;
    border-radius: 16px;
  }
  .toggle::before {
    content: '';
    display: block;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: var(--surface);
    box-shadow: 0 1px 4px #0b23182e;
  }
  .soc-row input.toggle:checked {
    background: var(--brand);
  }
  .toggle:checked::before {
    transform: translateX(18px);
  }
}
@media (prefers-reduced-motion: no-preference) {
  .toggle::before {
    transition: transform 180ms;
  }
}
</style>
