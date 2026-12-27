<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Bookmark,
  BookmarkCheck,
  ChevronLeft,
  ChevronRight,
  GalleryHorizontalEnd,
  Heart,
  MapPin,
  Play,
} from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { useApp } from '@/store'
import { zoneLabel } from '@/time'
import { mediaUrl } from '@/api/client'
import Avatar from '@/components/Avatar.vue'
import Modal from '@/components/Modal.vue'

type Moment = components['schemas']['SharedMoment']
const props = defineProps<{
  moments: Moment[]
  partner: components['schemas']['Person']
  active?: string
  archive?: boolean
  canSave?: boolean
  saving?: boolean
  error?: string
}>()
const emit = defineEmits<{ show: []; jump: [item: Moment]; save: [first: Moment, second: Moment] }>()
const me = useApp().me!
const selected = ref('')

// A replay includes my private journal too. Only pair the adjacent entries that
// each person explicitly shared, with the smallest time gaps taking priority.
const pages = computed(() => {
  const items = props.moments
    .filter((m) => m.shared_in_pair)
    .sort((a, b) => Date.parse(a.occurred_at) - Date.parse(b.occurred_at) || a.id.localeCompare(b.id))
  const choices = []
  for (let i = 1; i < items.length; i++) {
    const first = items[i - 1]
    const second = items[i]
    if (
      first.author_id === second.author_id ||
      first.occurred_at.slice(0, 10) !== second.occurred_at.slice(0, 10)
    )
      continue
    const gap = Date.parse(second.occurred_at) - Date.parse(first.occurred_at)
    if (gap <= 3600000) choices.push({ id: first.id + ':' + second.id, first, second, gap, index: i })
  }
  const used = new Set<string>()
  return choices
    .sort((a, b) => a.gap - b.gap)
    .filter(({ first, second }) => {
      if (used.has(first.id) || used.has(second.id)) return false
      used.add(first.id)
      used.add(second.id)
      return true
    })
    .sort((a, b) => (props.archive ? b.index - a.index : a.index - b.index))
})
const index = computed(() => pages.value.findIndex((page) => page.id === selected.value))
const current = computed(() => pages.value[index.value])
const frames = computed(() => {
  if (!current.value) return []
  return [current.value.first, current.value.second].map((item) => ({
    item,
    author: item.author_id === me.id ? me : props.partner,
  }))
})
const samePlace = computed(() => {
  const pair = current.value
  if (!pair?.first.place_shared || !pair.second.place_shared) return
  if (pair.first.place_id && pair.first.place_id === pair.second.place_id) return pair.first
})
const saved = computed(() => current.value?.first.saved && current.value.second.saved)
const interval = computed(() => {
  const gap = current.value?.gap
  if (gap == null) return ''
  if (gap === 0) return '同一时刻'
  if (gap < 60000) return '相隔不到 1 分钟'
  return '相隔' + (gap % 60000 ? '约 ' : ' ') + Math.round(gap / 60000) + ' 分钟'
})
watch(current, (page) => {
  if (!page) selected.value = ''
})
function show() {
  emit('show')
  const match = pages.value.find((page) => page.first.id === props.active || page.second.id === props.active)
  selected.value = (match || pages.value[0]).id
}
function turn(step: number) {
  const next = pages.value[index.value + step]
  if (next && !props.saving) selected.value = next.id
}
function jump() {
  const item = current.value?.second
  selected.value = ''
  if (item) emit('jump', item)
}
let touch: Touch | undefined
function swipe(event: TouchEvent) {
  if (!touch) return
  const end = event.changedTouches[0]
  const dx = end.clientX - touch.clientX
  const dy = end.clientY - touch.clientY
  touch = undefined
  if (Math.abs(dx) < 40 || Math.abs(dx) <= Math.abs(dy)) return
  if (event.cancelable) event.preventDefault()
  turn(dx < 0 ? 1 : -1)
}
</script>
<template>
  <button v-if="pages.length" type="button" class="coincidence" aria-haspopup="dialog" @click="show">
    <GalleryHorizontalEnd :size="16" /> 不约而同 <b>{{ pages.length }}</b>
  </button>
  <Modal v-if="current" :model-value="true" title="不约而同" @update:model-value="selected = ''">
    <section class="spread" @keydown.left.prevent="turn(-1)" @keydown.right.prevent="turn(1)">
      <div class="period" aria-live="polite">
        <b>{{ current.first.occurred_at.slice(0, 10).replaceAll('-', '.') }}</b>
        <span>{{ zoneLabel(me.timezone) }}</span>
      </div>
      <div
        class="twins"
        :key="current.id"
        @touchstart.passive="touch = $event.touches.length === 1 ? $event.touches[0] : undefined"
        @touchend="swipe"
        @touchcancel="touch = undefined"
      >
        <RouterLink
          v-for="{ item, author } in frames"
          :key="item.id"
          :to="'/records/' + item.id"
          class="leaf"
          :class="{ mine: item.author_id === me.id }"
        >
          <span class="person">
            <Avatar :user="author" :size="24" /> <b>{{ author.display_name }}</b>
          </span>
          <span class="photo" :class="{ words: !item.media_id }">
            <img v-if="item.media_id" :src="mediaUrl(item.media_id)" :alt="item.body || '足迹照片'" />
            <strong v-else>{{ item.body || '在这里留了一条足迹' }}</strong>
            <time :datetime="item.occurred_at">{{ item.occurred_at.slice(11, 16) }}</time>
          </span>
          <span v-if="item.media_id && item.body" class="caption">{{ item.body }}</span>
        </RouterLink>
        <span class="join"><Heart :size="17" fill="currentColor" /></span>
      </div>
      <div class="interval">
        <button
          v-if="pages.length > 1"
          class="icon-btn"
          type="button"
          aria-label="上一组"
          :disabled="saving || index === 0"
          @click="turn(-1)"
        >
          <ChevronLeft :size="19" />
        </button>
        <div aria-live="polite">
          <strong>{{ interval }}</strong
          ><span v-if="pages.length > 1">{{ index + 1 }} / {{ pages.length }}</span>
        </div>
        <button
          v-if="pages.length > 1"
          class="icon-btn"
          type="button"
          aria-label="下一组"
          :disabled="saving || index + 1 === pages.length"
          @click="turn(1)"
        >
          <ChevronRight :size="19" />
        </button>
      </div>
      <RouterLink v-if="samePlace" class="same-place" :to="'/places/' + samePlace.place_id">
        <MapPin :size="14" /><span>同在{{ samePlace.name }}</span
        ><ChevronRight :size="14" />
      </RouterLink>
      <p v-else class="hint">
        {{ archive ? '从已收录的足迹里' : '从彼此分享的足迹里' }}，找出相隔一小时内的两条记录。
      </p>
      <p v-if="error" role="alert">{{ error }}</p>
    </section>
    <template #footer>
      <div class="actions">
        <button
          v-if="canSave"
          type="button"
          class="btn"
          :disabled="saving || saved"
          @click="emit('save', current.first, current.second)"
        >
          <component :is="saved ? BookmarkCheck : Bookmark" :size="16" />{{
            saved ? '已收录两条' : saving ? '收录中…' : '收录两条'
          }}
        </button>
        <button type="button" class="btn primary" :disabled="saving" @click="jump">
          <Play :size="16" />回到这一刻
        </button>
      </div>
      <small v-if="canSave">共同地图册中的足迹会随原分享过期或撤回。</small>
    </template>
  </Modal>
</template>
<style scoped>
.coincidence,
.person,
.interval,
.period,
.actions,
.join {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
}
.coincidence {
  margin-left: auto;
  min-height: 38px;
  padding: 0 11px;
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
  color: #95324f;
  border-radius: 20px;
  background: linear-gradient(100deg, #fff2ec, #ffebf2);
}
.coincidence:hover {
  background: #ffe0eb;
}
.coincidence b {
  display: grid;
  place-items: center;
  min-width: 20px;
  padding-inline: 4px;
  border-radius: 10px;
  font-variant-numeric: tabular-nums;
  background: white;
  font-size: 12px;
}
.spread {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
}
.period {
  font-size: 13px;
  color: var(--muted);
}
.period b {
  color: var(--ink);
  font-size: 17px;
  font-variant-numeric: tabular-nums;
}
.twins {
  position: relative;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
  touch-action: pan-y pinch-zoom;
}
.leaf {
  --tint: #ffedf3;
  --shade: #9a3050;
  --drift: 10px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 9px;
  border-radius: 20px;
  padding: 10px;
  background: var(--tint);
  animation: open-leaf 300ms cubic-bezier(0.18, 0.68, 0.22, 1) 60ms backwards;
}
.leaf:first-child {
  --drift: -10px;
  animation-delay: 0s;
}
.leaf.mine {
  --tint: var(--soft);
  --shade: var(--brand-strong);
}
.leaf:hover {
  box-shadow: inset 0 0 0 1px var(--shade);
}
.person {
  color: var(--shade);
  justify-content: flex-start;
  font-size: 13px;
}
.person b {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.photo {
  position: relative;
  overflow: hidden;
  height: clamp(126px, 26dvh, 242px);
  border-radius: 14px;
  background: #ffffffa8;
}
.photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.photo time {
  position: absolute;
  bottom: 8px;
  left: 8px;
  background: #0c211bcc;
  border-radius: 12px;
  padding: 1px 8px;
  color: white;
  font-size: 14px;
  font-weight: 750;
  font-variant-numeric: tabular-nums;
}
.words {
  display: grid;
  align-items: center;
  background: repeating-linear-gradient(#ffffffb8 0 25px, #29392913 25px 26px);
  color: var(--shade);
  padding: 0 12px 30px;
  flex: 1 0 clamp(126px, 26dvh, 242px);
}
.words strong,
.caption {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
  overflow-wrap: anywhere;
}
.words strong {
  line-height: 26px;
}
.caption {
  font-size: 14px;
  line-height: 1.5;
}
.join {
  position: absolute;
  left: 50%;
  top: 49%;
  width: 36px;
  height: 36px;
  transform: translate(-50%, -50%);
  border-radius: 50%;
  color: #db4667;
  background: white;
  pointer-events: none;
  box-shadow: 0 3px 16px #56222722;
  animation: reveal 320ms ease-out 160ms backwards;
}
.interval {
  gap: 20px;
}
.interval div {
  text-align: center;
  min-width: 120px;
}
.interval span,
.hint,
small {
  display: block;
  text-align: center;
  color: var(--muted);
  font-size: 12px;
}
.same-place {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 32px;
  color: var(--brand-strong);
  gap: 4px;
  background: var(--soft);
  border-radius: 16px;
  padding: 4px 12px;
  font-weight: 650;
  font-size: 13px;
  max-width: 100%;
  overflow: hidden;
  justify-self: center;
}
.same-place span {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.same-place svg {
  flex-shrink: 0;
}
.actions .btn {
  flex: 1;
  padding-inline: 8px;
  font-size: 14px;
}
small {
  margin-top: 6px;
}
[role='alert'] {
  font-size: 13px;
  color: var(--danger);
}
@keyframes open-leaf {
  from {
    opacity: 0.15;
    transform: translateX(var(--drift)) scale(0.97);
  }
}
@keyframes reveal {
  from {
    opacity: 0;
    scale: 0.68;
  }
}
@media (max-width: 360px), (max-height: 665px) {
  .spread {
    gap: 7px;
  }
  .leaf {
    gap: 6px;
    padding: 8px;
  }
  .caption {
    font-size: 13px;
    -webkit-line-clamp: 2;
  }
  .actions .btn {
    font-size: 13px;
  }
}
@media (max-height: 620px) {
  .photo {
    height: clamp(96px, 22dvh, 136px);
  }
  .words {
    flex-basis: clamp(96px, 22dvh, 136px);
  }
}
@media (max-height: 540px) and (min-width: 540px) {
  .spread {
    grid-template-columns: minmax(0, 1fr) 152px;
    grid-template-rows: 1fr auto 1fr;
    align-items: center;
  }
  .period {
    flex-direction: column;
    gap: 0;
  }
  .twins {
    grid-area: 1 / 1 / 4 / 2;
  }
  .interval {
    gap: 2px;
  }
  .interval div {
    min-width: 0;
    font-size: 13px;
  }
  .interval button {
    flex-shrink: 0;
    width: 35px;
  }
  .photo {
    height: clamp(72px, 24dvh, 112px);
  }
  .words {
    flex-basis: clamp(72px, 24dvh, 112px);
  }
  .words strong {
    -webkit-line-clamp: 2;
    line-height: 20px;
  }
  .same-place {
    max-width: 150px;
    padding-inline: 6px;
  }
  [role='alert'] {
    grid-column: 1 / -1;
  }
}
</style>
