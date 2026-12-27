<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Ban,
  ChevronDown,
  ChevronLeft,
  Ellipsis,
  Footprints,
  Heart,
  Images,
  MailPlus,
  MessageSquare,
  PencilLine,
  UserCheck,
  UserMinus,
  UserPlus,
  UsersRound,
} from 'lucide-vue-next'
import { api, mediaUrl, post } from '@/api/client'
import { useApp } from '@/store'
import type { FeedRecord, Page, User } from '@/types'
import Avatar from '@/components/Avatar.vue'
import ContactButton from '@/components/ContactButton.vue'
import Modal from '@/components/Modal.vue'
import ReportButton from '@/components/ReportButton.vue'
import FootprintMap from '../records/FootprintMap.vue'
import { hasExpired, useExpiry } from '../records/expiry'
import MateCard from '../mates/MateCard.vue'
import type { MatePost } from '../mates/mates'
import ProfileGallery from './ProfileGallery.vue'
import { useAction } from './common'

type Profile = User & {
  is_friend?: boolean
  viewer_groups: string[]
  friend_request?: { incoming: boolean }
  conversation_id?: string
  mates: MatePost[]
  stats: { record_count: number; place_count: number; like_count: number }
}
const app = useApp()
const route = useRoute()
const router = useRouter()
const user = ref<Profile>()
const records = ref<FeedRecord[]>([])
const tab = ref<'records' | 'mates'>('records')
const cursor = ref<string | null>(null)
const { busy, error, run } = useAction()
const loading = ref(false)
const more = ref(false)
const bioOpen = ref(false)
const compact = ref(false)
const identity = ref<HTMLElement>()
const mine = computed(() => !!user.value && app.me?.id === user.value.id)
const showMap = computed(() => mine.value || user.value?.is_friend)
const group = computed(() => {
  const labels = user.value?.viewer_groups ?? []
  return labels.includes('恋人') ? '恋人' : labels[0] || '好友'
})
const cover = computed(() => {
  // Only a public photo can become the backdrop, even when the viewer is a friend.
  const firstPhoto =
    records.value.find((r) => r.kind === 'note' && r.media_ids.length) ??
    records.value.find((r) => r.media_ids.length)
  return firstPhoto?.media_ids[0]
})
const longBio = computed(() => {
  const bio = user.value?.bio || ''
  return bio.length > 38 || bio.split('\n').length > 2
})
watch(identity, (element, _, onCleanup) => {
  if (!element) return
  const observer = new IntersectionObserver(
    ([entry]) => {
      compact.value = entry.boundingClientRect.top < 48
    },
    { rootMargin: '-48px 0px 0px', threshold: 1 },
  )
  observer.observe(element)
  onCleanup(() => observer.disconnect())
})
function back() {
  if (window.history.state?.back) router.back()
  else router.replace(mine.value ? '/me' : '/home/discover')
}
let sequence = 0
async function fetchRecords(id: string, key: number, extra = false) {
  const query = new URLSearchParams({ scope: 'public', author_id: id })
  if (extra && cursor.value) query.set('cursor', cursor.value)
  const result = await api<Page<FeedRecord>>('/records?' + query)
  if (key !== sequence) return
  records.value = extra ? [...records.value, ...result.items] : result.items
  cursor.value = result.next_cursor
}
async function refresh() {
  const id = String(route.params.id)
  const key = ++sequence
  user.value = undefined
  records.value = []
  cursor.value = null
  more.value = false
  error.value = ''
  loading.value = true
  try {
    const data = await api<Profile>('/users/' + id)
    if (key !== sequence) return
    user.value = data
    await fetchRecords(id, key)
  } catch (e) {
    if (key === sequence) error.value = (e as Error).message
  } finally {
    if (key === sequence) loading.value = false
  }
}
watch([() => route.params.id, () => app.me?.id], refresh, { immediate: true })
useExpiry(
  () => records.value,
  () => {
    records.value = records.value.filter((item) => !hasExpired(item))
    void refresh()
  },
  refresh,
)
onBeforeUnmount(() => {
  sequence++
})
async function toggleFriend(person: Profile) {
  more.value = false
  if (!app.requireLogin()) return
  if (person.friend_request) {
    await router.push('/inbox?tab=requests')
    return
  }
  if (person.is_friend && !(await app.confirm('解除好友后，双方的指定分享和地点来信都会被收回。继续吗？')))
    return
  run(async () => {
    if (person.is_friend) await api('/friends/' + person.id, { method: 'DELETE' })
    else await post('/friend-requests', { target_user_id: person.id })
    app.toast(person.is_friend ? '已解除好友' : '已发出好友申请')
    await refresh()
  })
}
async function block(person: Profile) {
  more.value = false
  if (!app.requireLogin() || !(await app.confirm('屏蔽后会解除好友、收回分享并结束私聊。确定屏蔽吗？')))
    return
  run(async () => {
    await post('/blocks/' + person.id, {}, 'PUT')
    app.toast('已屏蔽')
    await router.replace('/me/friends')
  })
}
function count(n: number) {
  return n < 10000 ? n : Number((n / 10000).toFixed(1)) + '万'
}
</script>

<template>
  <article class="soc-view profile" :class="{ 'has-map': showMap }">
    <nav class="profile-bar" :class="{ compact: compact || !user }" aria-label="个人主页导航">
      <button class="round" aria-label="返回" @click="back">
        <ChevronLeft :size="25" />
      </button>
      <span v-if="compact && user" class="short-name">{{ user.display_name }}</span>
      <div class="bar-actions">
        <button v-if="!app.me" class="sign-in" @click="app.requireLogin">登录</button>
        <button v-if="user && !mine" class="round" aria-label="更多操作" @click="more = true">
          <Ellipsis />
        </button>
      </div>
    </nav>
    <template v-if="user">
      <header class="cover">
        <img
          v-if="cover || user.avatar_id"
          :src="mediaUrl(cover || user.avatar_id!)"
          alt=""
          class="backdrop"
          :class="{ blurred: !cover }"
        />
        <div ref="identity" class="identity">
          <Avatar :user="user" :size="88" />
          <div class="names">
            <div class="name-line">
              <h1>{{ user.display_name }}</h1>
              <span
                v-if="user.is_friend"
                class="relation"
                :class="{ partner: group === '恋人' }"
                :title="user.viewer_groups.join('、')"
              >
                <Heart v-if="group === '恋人'" :size="13" fill="currentColor" /><UserCheck
                  v-else
                  :size="14"
                />
                <span>{{ group }}</span>
              </span>
            </div>
            <p class="handle">@{{ user.handle }}</p>
          </div>
        </div>
        <div v-if="user.bio" class="about">
          <p :class="{ clamped: longBio && !bioOpen }">{{ user.bio }}</p>
          <button
            v-if="longBio"
            :aria-expanded="bioOpen"
            :aria-label="bioOpen ? '收起简介' : '展开简介'"
            @click="bioOpen = !bioOpen"
          >
            <ChevronDown :size="18" />
          </button>
        </div>
        <div v-if="user.interests?.length" class="interests" aria-label="兴趣">
          <span v-for="name in user.interests" :key="name"># {{ name }}</span>
        </div>
      </header>
      <div class="sheet">
        <div class="overview">
          <dl class="stats" aria-label="公开内容统计">
            <div>
              <dt>公开动态</dt>
              <dd>{{ count(user.stats.record_count) }}</dd>
            </div>
            <div>
              <dt>打卡地点</dt>
              <dd>{{ count(user.stats.place_count) }}</dd>
            </div>
            <div>
              <dt>获赞</dt>
              <dd>{{ count(user.stats.like_count) }}</dd>
            </div>
          </dl>
          <div class="actions" :class="{ friends: user.is_friend }">
            <RouterLink v-if="mine" to="/me/settings" class="soc-btn"><PencilLine />编辑资料</RouterLink>
            <template v-else>
              <button
                v-if="!user.is_friend"
                class="soc-btn primary"
                :disabled="busy"
                @click="toggleFriend(user)"
              >
                <UserPlus v-if="!user.friend_request" />
                {{ user.friend_request ? (user.friend_request.incoming ? '处理申请' : '已申请') : '加好友' }}
              </button>
              <RouterLink
                v-if="user.is_friend"
                class="write-letter"
                aria-label="写地点信"
                title="写地点信"
                :to="{ path: '/me/capsules', query: { to: user.id } }"
                ><MailPlus :size="19" /><span>写地点信</span></RouterLink
              >
              <RouterLink
                v-if="user.conversation_id"
                class="soc-btn"
                :class="{ primary: user.is_friend }"
                :to="'/conversations/' + user.conversation_id"
                ><MessageSquare />发消息</RouterLink
              >
              <ContactButton v-else :user="user" />
            </template>
          </div>
        </div>
        <div class="columns">
          <FootprintMap
            v-if="showMap"
            :key="user.id"
            :author-id="mine ? undefined : user.id"
            @access-lost="refresh"
          />
          <section class="posts">
            <nav class="post-tabs" aria-label="主页内容">
              <button :aria-pressed="tab === 'records'" @click="tab = 'records'">
                <Images :size="18" />公开足迹
              </button>
              <button :aria-pressed="tab === 'mates'" @click="tab = 'mates'">
                <UsersRound :size="19" />正在约饭
              </button>
            </nav>
            <p v-if="error" class="soc-error" role="alert">
              {{ error }} <button @click="refresh">重试</button>
            </p>
            <template v-if="tab === 'records'">
              <ProfileGallery
                v-if="records.length"
                :records="records"
                @likes="user.stats.like_count += $event"
              />
              <p v-else-if="loading" class="soc-blank" role="status">正在加载足迹…</p>
              <p v-else-if="!error" class="soc-blank"><Footprints />还没有公开足迹</p>
              <button
                v-if="cursor"
                class="soc-btn more-posts"
                :disabled="busy"
                @click="run(() => fetchRecords(String(route.params.id), sequence, true))"
              >
                加载更多
              </button>
            </template>
            <div v-else class="soc-stack">
              <MateCard v-for="mate in user.mates" :key="mate.id" :entry="mate" />
              <p v-if="!user.mates.length" class="soc-blank"><UsersRound />暂时没有进行中的饭约</p>
            </div>
          </section>
        </div>
      </div>
      <Modal v-model="more" title="更多操作">
        <div class="options">
          <ReportButton kind="user" :id="user.id">举报</ReportButton>
          <button v-if="user.is_friend" :disabled="busy" @click="toggleFriend(user)">
            <UserMinus :size="18" />解除好友
          </button>
          <button class="danger" :disabled="busy" @click="block(user)"><Ban :size="18" />屏蔽</button>
        </div>
      </Modal>
    </template>
    <div v-else class="waiting soc-blank">
      <template v-if="error"
        ><p role="alert">{{ error }}</p>
        <button class="soc-btn" @click="refresh">重新加载</button></template
      >
      <p v-else role="status">正在加载个人主页…</p>
    </div>
  </article>
</template>

<style scoped>
.profile {
  --pad: 28px;
  --bar: calc(64px + env(safe-area-inset-top));
  --overlap: 28px;
  max-width: 1120px;
  padding: 20px 24px 48px;
}
.profile-bar,
.bar-actions,
.identity,
.name-line,
.relation,
.about,
.interests,
.overview,
.stats,
.actions,
.post-tabs,
.post-tabs button {
  display: flex;
  align-items: center;
}
.profile-bar {
  position: sticky;
  top: 0;
  height: var(--bar);
  margin-bottom: calc(-1 * var(--bar));
  z-index: 6;
  justify-content: space-between;
  color: white;
  padding: env(safe-area-inset-top) 16px 0;
  transition:
    background 0.18s,
    color 0.18s;
}
.round {
  flex: none;
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #092d1b80;
  backdrop-filter: blur(12px);
}
.bar-actions {
  gap: 8px;
  margin-left: auto;
}
.sign-in {
  padding: 7px 15px;
  min-height: 44px;
  border-radius: 99px;
  background: #092d1b80;
  font-size: 14px;
}
.compact {
  background: #fffffff5;
  color: var(--ink);
  backdrop-filter: blur(18px);
  box-shadow: 0 1px 0 var(--line);
}
.compact button {
  background: none;
}
.short-name {
  font-size: 17px;
  font-weight: 700;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  margin-inline: 10px;
}
.cover {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  border-radius: var(--overlap) var(--overlap) 0 0;
  background:
    radial-gradient(circle at 86% 18%, var(--sun) 0 42px, transparent 43px),
    linear-gradient(115deg, var(--brand-strong), var(--leaf) 65%, #93dd97);
  min-height: 278px;
  padding: calc(var(--bar) + 16px) var(--pad) calc(var(--overlap) + 20px);
  display: flex;
  justify-content: end;
  flex-direction: column;
  gap: 10px;
  color: white;
  text-shadow: 0 1px 6px #050c117d;
}
.backdrop,
.cover::after {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: -1;
  object-fit: cover;
  object-position: 50% 51%;
}
.blurred {
  filter: blur(23px);
  transform: scale(1.25);
}
.cover::after {
  content: '';
  background:
    linear-gradient(90deg, #061c12bd, #0c251511 86%), linear-gradient(0deg, #041b11b3, transparent 86%);
}
.identity {
  gap: 18px;
}
.identity :deep(.user-pic) {
  box-shadow:
    0 0 0 3px white,
    0 0 0 6px #ffffff38,
    0 4px 18px #09241340;
  margin: 5px;
}
.names {
  min-width: 0;
}
.name-line {
  gap: 10px;
}
.name-line h1 {
  font-size: 32px;
  font-weight: 800;
  letter-spacing: 0;
  line-height: 1.25;
  overflow-wrap: anywhere;
}
.relation {
  flex: none;
  max-width: 108px;
  background: var(--soft);
  color: var(--brand-strong);
  border-radius: 20px;
  padding: 3px 10px;
  gap: 4px;
  text-shadow: none;
  font-size: 12px;
  font-weight: 600;
}
.relation span {
  text-overflow: ellipsis;
  white-space: nowrap;
  overflow: hidden;
}
.partner {
  background: #ffe8ee;
  color: #a82546;
}
.handle {
  font-size: 14px;
  overflow-wrap: anywhere;
  color: #ffffffeb;
  padding-top: 3px;
}
.about {
  font-size: 15px;
  white-space: pre-line;
  overflow-wrap: anywhere;
  max-width: 580px;
}
.clamped {
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}
.about button {
  flex: none;
  width: 44px;
  padding-block: 10px;
  margin-block: -8px;
}
.about button[aria-expanded='true'] svg {
  transform: rotate(180deg);
}
.interests {
  gap: 7px;
  overflow-x: auto;
  scrollbar-width: none;
  white-space: nowrap;
  font-size: 12px;
}
.interests span {
  background: #102c1d54;
  border: 1px solid #ffffff45;
  backdrop-filter: blur(12px);
  padding: 3px 10px;
  border-radius: 18px;
}
.sheet {
  position: relative;
  background: var(--surface);
  border-radius: var(--overlap);
  box-shadow: var(--shadow);
  margin-top: calc(-1 * var(--overlap));
  padding: 0 var(--pad) 28px;
}
.overview {
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-block: 16px;
  border-bottom: 1px solid var(--line);
}
.stats {
  margin: 0;
  flex: 1;
  max-width: 270px;
  justify-content: space-between;
  gap: 18px;
  white-space: nowrap;
}
.stats div {
  display: flex;
  flex-direction: column-reverse;
  text-align: center;
  line-height: 1.4;
  gap: 2px;
}
dt {
  font-size: 13px;
  color: var(--soc-muted);
}
dd {
  margin: 0;
  font-family: var(--display);
  font-size: 23px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.actions {
  gap: 8px;
  margin-left: auto;
}
.write-letter {
  display: inline-flex;
  justify-content: center;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  min-width: 44px;
  padding: 0 16px;
  border: 1px solid #cde8d1;
  border-radius: 28px;
  font-size: 14px;
  color: var(--brand-strong);
  background: var(--soft);
  transition:
    transform 0.18s,
    background 0.18s;
}
.write-letter:hover {
  background: #d2f4dc;
}
.write-letter:active {
  transform: scale(0.95);
}
@media (max-width: 550px) {
  .write-letter {
    padding: 0;
  }
  .write-letter span {
    display: none;
  }
}
.actions :deep(:is(.soc-btn, .btn)) {
  min-height: 44px;
  font-size: 14px;
  border-radius: 28px;
  padding: 8px 19px;
}
.actions.friends :deep(.btn) {
  background: var(--brand);
  color: white;
}
.columns {
  padding-top: 14px;
}
.posts {
  min-width: 0;
}
.post-tabs {
  gap: 32px;
  margin-bottom: 18px;
}
.post-tabs button {
  position: relative;
  min-height: 46px;
  gap: 7px;
  color: var(--soc-muted);
  font-size: 16px;
  font-weight: 550;
}
.post-tabs button[aria-pressed='true'] {
  color: var(--brand-strong);
  font-weight: 750;
}
.post-tabs button[aria-pressed='true']::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 50%;
  width: 36px;
  height: 5px;
  transform: translateX(-50%) rotate(-4deg);
  border-radius: 68% 28% 62% 35%;
  background: var(--leaf);
}
.more-posts {
  margin: 20px auto 0;
}
.options {
  display: grid;
}
.options > :deep(button) {
  display: grid;
  grid-template-columns: 18px auto;
  align-items: center;
  gap: 12px;
  justify-content: start;
  min-height: 48px;
  width: 100%;
  padding-inline: 12px;
  border: 0;
  border-radius: 12px;
  font: inherit;
}
.options .danger {
  color: var(--danger);
}
.options > :deep(button:hover) {
  background: var(--bg);
}
.waiting {
  padding: calc(var(--bar) + 40px) 0;
}
@media (min-width: 1100px) {
  .has-map .columns {
    display: grid;
    grid-template-columns: minmax(0, 0.89fr) minmax(0, 1.11fr);
    gap: 28px;
    align-items: start;
    padding-top: 24px;
  }
  .has-map .footprint-map {
    position: sticky;
    top: calc(var(--bar) + 12px);
  }
  .has-map .post-tabs {
    margin-top: -6px;
  }
}
@media (max-width: 1099px) {
  .profile {
    max-width: 780px;
    --pad: 18px;
  }
  .columns {
    padding-top: 0;
  }
  .has-map .posts {
    margin-top: 12px;
  }
  .footprint-map {
    border: none;
    border-bottom: 1px solid var(--line);
    border-radius: 0;
    box-shadow: none;
    --gutter: 0px;
  }
  .footprint-map :deep(.canvas) {
    border-radius: 16px;
  }
  .post-tabs {
    margin-bottom: 14px;
  }
}
@media (max-width: 899px) {
  .profile {
    --bar: calc(56px + env(safe-area-inset-top));
    --overlap: 24px;
    --pad: 15px;
    padding: 0;
  }
  .profile-bar {
    padding-inline: 10px;
  }
  .cover {
    min-height: 250px;
    padding: calc(var(--bar) + 20px) 20px calc(var(--overlap) + 16px);
    border-radius: 0;
    gap: 9px;
  }
  .cover::after {
    background: linear-gradient(0deg, #061d11e0, #0c2a1699 55%, #09211312);
  }
  .identity {
    gap: 13px;
  }
  .identity :deep(.user-pic) {
    width: 68px !important;
    height: 68px !important;
    font-size: 28px !important;
  }
  .name-line h1 {
    font-size: 25px;
  }
  .name-line {
    gap: 7px;
  }
  .relation {
    max-width: 78px;
  }
  .about {
    font-size: 14px;
  }
  .sheet {
    border-bottom-left-radius: 0;
    border-bottom-right-radius: 0;
    min-height: 46svh;
  }
  .overview {
    padding: 12px 2px;
  }
  .stats {
    max-width: 218px;
  }
  dt {
    font-size: 12px;
  }
  dd {
    font-size: 19px;
  }
  .actions :deep(:is(.soc-btn, .btn)) {
    padding-inline: 14px;
  }
  .actions {
    gap: 6px;
  }
  .has-map .posts {
    margin-top: 5px;
  }
  .post-tabs {
    justify-content: center;
    gap: 44px;
    margin: 4px 0 12px;
  }
  .post-tabs button {
    font-size: 15px;
  }
}
@media (max-width: 420px) {
  .profile {
    --pad: 12px;
  }
  .overview {
    gap: 8px;
  }
  .stats {
    gap: 12px;
    max-width: 201px;
  }
  .stats div {
    min-width: 36px;
  }
  .actions :deep(:is(.soc-btn, .btn)) {
    padding-inline: 11px;
  }
  .actions.friends :deep(:is(.soc-btn, .btn)) {
    padding-inline: 13px;
  }
  .actions:not(.friends):has(button + *) :deep(svg) {
    display: none;
  }
}
@media (max-width: 359px) {
  .cover {
    padding-inline: 15px;
    min-height: 226px;
  }
  .stats {
    gap: 6px;
    max-width: 164px;
  }
  .actions.friends :deep(.soc-btn svg) {
    display: none;
  }
  .actions :deep(:is(.soc-btn, .btn)) {
    font-size: 13px;
    padding-inline: 9px;
  }
}
</style>
