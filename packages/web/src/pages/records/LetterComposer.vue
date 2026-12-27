<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import {
  Check,
  ChevronRight,
  Clock3,
  Heart,
  LockKeyhole,
  Mail,
  MapPin,
  Search,
  Send,
  UserRound,
} from 'lucide-vue-next'
import { api, requestKey, serverNow } from '@/api/client'
import Avatar from '@/components/Avatar.vue'
import Modal from '@/components/Modal.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import { useApp } from '@/store'
import { instant, localInput, localZone, zoneLabel } from '@/time'
import type { Place, User } from '@/types'
import { allRows } from '../social/common'

const props = defineProps<{ placeId?: string; friendId?: string }>()
const emit = defineEmits<{ saved: [sent: boolean]; cancel: [] }>()
const app = useApp()
const toFriend = ref(!!props.friendId)
const place = ref<Place | null>(null)
const placeLoading = ref(!!props.placeId)
const recipient = ref<User>()
const friends = ref<User[]>([])
const choosing = ref(false)
const query = ref('')
const loading = ref(false)
const friendError = ref('')
const body = ref('')
const byDate = ref(false)
const when = ref(localInput(new Date(serverNow() + 86400000 * 365)))
const days = ref(90)
const busy = ref(false)
const error = ref('')
let previous = ''
let key = ''

const results = computed(() => {
  const term = query.value.trim().toLowerCase()
  return friends.value.filter((u) => (u.display_name + '@' + u.handle).toLowerCase().includes(term))
})
const title = computed(() =>
  toFriend.value ? '写给' + (recipient.value?.display_name ?? '好友') : '给未来的自己',
)
const canSend = computed(() => {
  if (!body.value.trim() || place.value?.kind !== 'place' || busy.value) return false
  return toFriend.value ? !!recipient.value && place.value.scope === 'public' : !byDate.value || !!when.value
})
const isDemo = computed(() => app.config.demo_enabled && /^trace_demo(_[0-9]+)?$/.test(app.me?.handle ?? ''))

async function loadFriends() {
  if (loading.value) return
  loading.value = true
  friendError.value = ''
  try {
    friends.value = await allRows<User>('/friends')
    const id = recipient.value?.id ?? props.friendId
    recipient.value = friends.value.find((friend) => friend.id === id)
    if (id && !recipient.value) friendError.value = '这位好友当前不可用，请重新选择。'
  } catch (e) {
    friendError.value = (e as Error).message
  } finally {
    loading.value = false
  }
}
function choose() {
  query.value = ''
  choosing.value = true
  loadFriends()
}
function selectFriend(user: User) {
  recipient.value = user
  friendError.value = ''
  choosing.value = false
}
function checkPlace() {
  if (toFriend.value && place.value?.scope === 'private') {
    place.value = null
    app.toast('好友信只能放在公开地点，请另选一个地点')
  }
}
function changeRecipient(friend: boolean) {
  toFriend.value = friend
  error.value = ''
  checkPlace()
  if (friend && !recipient.value) choose()
}
onMounted(async () => {
  if (props.friendId) loadFriends()
  if (!props.placeId) return
  try {
    const selected = await api<Place>('/places/' + encodeURIComponent(props.placeId))
    if (selected.kind !== 'place') throw Error('请在这个区域里选一个具体地点')
    place.value = selected
    checkPlace()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    placeLoading.value = false
  }
})
function leave() {
  if (!app.me) return true
  if (busy.value) return false
  return !body.value.trim() || app.confirm('离开后，这封还没寄出的信会丢失。确认离开？')
}
onBeforeRouteLeave(leave)
onBeforeRouteUpdate(leave)

async function seal() {
  if (!canSend.value || !place.value) return
  busy.value = true
  error.value = ''
  const sending = toFriend.value
  try {
    const info = sending
      ? { recipient_id: recipient.value!.id, days: days.value }
      : { unlock_at: byDate.value ? instant(when.value, localZone) : null }
    const payload = JSON.stringify({ ...info, place_id: place.value.id, letter: body.value.trim() })
    if (previous !== payload) {
      key = requestKey()
      previous = payload
    }
    await api(sending ? '/me/capsules/sent' : '/me/capsules', {
      method: 'POST',
      headers: { 'Idempotency-Key': key },
      body: payload,
    })
    body.value = ''
    app.toast(sending ? '已寄给' + recipient.value!.display_name : '已封存，只有你能拆开这封信')
    emit('saved', sending)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form class="stack composer" @submit.prevent="seal">
    <fieldset class="stack" :disabled="busy">
      <div class="people" role="group" aria-label="写给谁">
        <button type="button" :aria-pressed="!toFriend" @click="changeRecipient(false)">
          <UserRound :size="17" />给自己
        </button>
        <button type="button" :aria-pressed="toFriend" @click="changeRecipient(true)">
          <Mail :size="17" />给好友
        </button>
      </div>
      <div class="address">
        <template v-if="toFriend">
          <button type="button" class="row addressee" @click="choose">
            <Avatar v-if="recipient" :user="recipient" :size="32" />
            <UserRound v-else :size="18" />
            <span class="grow">{{
              recipient?.display_name ?? (loading ? '正在读取好友…' : '选择收信人')
            }}</span>
            <small v-if="recipient" class="muted">更换</small><ChevronRight :size="16" />
          </button>
          <p v-if="friendError && !choosing" role="alert">{{ friendError }}</p>
        </template>
        <p v-if="placeLoading" role="status" class="muted">正在读取地点…</p>
        <PlacePicker
          v-else
          :key="String(toFriend)"
          v-model="place"
          :public-only="toFriend"
          place-only
          :placeholder="toFriend ? '选择一个公开地点' : '把信留在哪个地点？'"
        />
      </div>
      <div class="stationery">
        <div class="between">
          <label for="letter-body">{{ title }}</label>
          <span class="stamp" aria-hidden="true"><Heart :size="18" fill="currentColor" /></span>
        </div>
        <textarea
          id="letter-body"
          v-model="body"
          rows="5"
          required
          maxlength="2000"
          :placeholder="toFriend ? '等你下次到这里，记得去看一眼……' : '下次再来，你最想记起今天的哪件小事？'"
        />
        <small class="muted">{{ body.length }} / 2000</small>
      </div>
      <div v-if="toFriend" class="field">
        <b>这封信在这里留多久？</b>
        <div class="duration" role="group" aria-label="保留天数">
          <button
            v-for="n in [7, 30, 90, 365]"
            :key="n"
            type="button"
            class="chip"
            :aria-pressed="days === n"
            :class="{ active: days === n }"
            @click="days = n"
          >
            {{ n }} 天
          </button>
        </div>
        <p class="instruction">
          好友先看到地点，收下后在这里新记足迹才能拆信。到期或解除好友后信件消失，寄出后也能撤回。
        </p>
        <p class="privacy"><LockKeyhole :size="14" />你看不到对方是否收下、到访或拆信。</p>
      </div>
      <div v-else class="field">
        <b>什么时候可以拆信？</b>
        <div class="row wrap">
          <button
            type="button"
            class="chip"
            :class="{ active: !byDate }"
            :aria-pressed="!byDate"
            @click="byDate = false"
          >
            <MapPin :size="15" />下次到访
          </button>
          <button
            type="button"
            class="chip"
            :class="{ active: byDate }"
            :aria-pressed="byDate"
            @click="byDate = true"
          >
            <Clock3 :size="15" />指定时间
          </button>
        </div>
        <label v-if="byDate" class="field"
          >开启时间 · {{ zoneLabel(localZone) }}<input v-model="when" type="datetime-local" required
        /></label>
        <p v-else class="instruction">在同一地点新记一条足迹即可拆信。私密足迹也可以，无需后台定位。</p>
      </div>
      <small v-if="isDemo" class="muted">展示账号由多人共用。请用独立账号写私人信件。</small>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="row">
        <button type="button" class="btn" @click="emit('cancel')">取消</button>
        <button class="btn primary grow" :disabled="!canSend">
          <Send v-if="toFriend" :size="16" /><LockKeyhole v-else :size="16" />
          {{ busy ? '正在封存…' : toFriend ? '寄出这封信' : '封存这封信' }}
        </button>
      </div>
    </fieldset>
  </form>
  <Modal v-model="choosing" title="选择收信人">
    <div class="stack picker">
      <label class="row"
        ><Search :size="18" /><input v-model="query" type="search" placeholder="搜索好友昵称或账号"
      /></label>
      <p v-if="loading" role="status">正在读取好友…</p>
      <p v-else-if="friendError" role="alert">
        {{ friendError }} <button v-if="!friends.length" class="btn sm" @click="loadFriends">重试</button>
      </p>
      <template v-if="!loading">
        <RouterLink v-if="!friends.length && !friendError" class="btn" to="/me/friends"
          >去添加好友</RouterLink
        >
        <p v-else-if="!results.length && !friendError" class="muted">没有找到匹配的好友</p>
        <button v-for="user in results" :key="user.id" class="row friend" @click="selectFriend(user)">
          <Avatar :user="user" :size="40" />
          <span class="grow"
            >{{ user.display_name }}<small class="muted">@{{ user.handle }}</small></span
          >
          <Check v-if="user.id === recipient?.id" :size="18" />
        </button>
      </template>
    </div>
  </Modal>
</template>

<style scoped>
fieldset {
  padding: 0;
  border: none;
  margin: 0;
  min-width: 0;
}
.people,
.duration {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}
.people {
  padding: 4px;
  border-radius: 17px;
  background: #e6eee5;
}
.people button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: #54675c;
  border-radius: 14px;
  min-height: 40px;
  font-weight: 700;
  transition:
    color 0.2s,
    background 0.2s,
    box-shadow 0.2s;
}
.people [aria-pressed='true'] {
  background: white;
  box-shadow: var(--shadow);
  color: var(--brand-strong);
}
.address {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}
.addressee {
  width: 100%;
  text-align: left;
  padding: 9px 13px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: white;
  font-weight: 700;
  color: var(--brand-strong);
}
.stationery {
  min-width: 0;
  border-radius: var(--radius);
  padding: 15px 18px 10px;
  border: 1px solid #efe0be;
  color: #503f27;
  background: linear-gradient(130deg, #fffdf8, #fff8e6);
  box-shadow: 0 3px 0 #f2e5c8;
}
.stationery label {
  font-size: 17px;
  font-weight: 750;
}
.stamp {
  border: 2px dashed #ffac80;
  background: #ffe5cf;
  padding: 6px;
  color: #e96136;
  display: grid;
  transform: rotate(8deg);
  border-radius: 4px;
}
.stationery small,
.friend small {
  display: block;
}
.stationery small {
  text-align: right;
}
textarea {
  border: none;
  border-radius: 3px;
  background: repeating-linear-gradient(transparent 0 31px, #eadfc7 31px 32px) local;
  color: inherit;
  resize: vertical;
  line-height: 32px;
  padding: 0;
  margin: 6px 0;
  width: 100%;
  min-height: 96px;
  display: block;
}
textarea:focus {
  box-shadow: none;
}
.duration {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.duration .chip {
  padding-inline: 2px;
  min-height: 40px;
}
.privacy,
.instruction {
  font-size: 13px;
  color: #586c5d;
}
.privacy {
  display: flex;
  align-items: baseline;
  color: var(--brand-strong);
  gap: 4px;
}
.privacy svg {
  flex: none;
  transform: translateY(2px);
}
.picker {
  gap: 8px;
}
.friend {
  padding: 6px;
  border-radius: 12px;
  text-align: left;
  overflow-wrap: anywhere;
}
.friend:hover {
  background: var(--soft);
}
[role='alert'] {
  color: var(--danger);
  font-size: 14px;
}
@media (max-height: 710px) {
  textarea {
    height: 96px;
  }
}
</style>
