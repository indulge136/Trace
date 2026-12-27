<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ChevronRight, Heart, MapPin } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import { api, ApiError, post } from '@/api/client'
import Avatar from '@/components/Avatar.vue'

type Wish = components['schemas']['SharedWish']
const props = defineProps<{ id: string; reveal?: boolean }>()
const emit = defineEmits<{ unavailable: [] }>()
const path = '/records/' + props.id + '/wishes'
const cards = ref<Wish[]>([])
const panel = ref<HTMLElement>()
const pending = ref('')
const message = ref('')
let generation = 0
let timer = 0

async function refresh() {
  if (pending.value || document.hidden) return
  const request = ++generation
  try {
    const items = await api<Wish[]>(path)
    if (request !== generation) return
    cards.value = items
    message.value = ''
  } catch (e) {
    if (request !== generation) return
    if (e instanceof ApiError && [401, 404].includes(e.status)) cards.value = []
    message.value = '想去清单加载失败，点击重试'
  }
}
function wishLabel(card: Wish) {
  if (card.wanted) return card.partner_wants ? '都想去' : '已想去'
  return card.partner_wants ? '我也想去' : '加入想去'
}
async function toggle(card: Wish) {
  if (pending.value) return
  const request = ++generation
  pending.value = card.atlas_id
  message.value = ''
  try {
    const result = await post<Wish>(
      path + '/' + card.atlas_id,
      { public_id: card.public_id, wanted: !card.wanted },
      'PUT',
    )
    if (request === generation) Object.assign(card, result)
  } catch (e) {
    if (request !== generation) return
    if (e instanceof ApiError && [401, 404].includes(e.status)) {
      cards.value = cards.value.filter((item) => item.atlas_id !== card.atlas_id)
      emit('unavailable')
    }
    message.value = (e as Error).message
  } finally {
    if (request === generation) pending.value = ''
  }
}
onMounted(async () => {
  timer = window.setInterval(refresh, 20000)
  window.addEventListener('focus', refresh)
  await refresh()
  if (props.reveal) {
    await nextTick()
    panel.value?.scrollIntoView({ block: 'nearest' })
  }
})
onBeforeUnmount(() => {
  generation++
  clearInterval(timer)
  window.removeEventListener('focus', refresh)
})
</script>

<template>
  <div v-if="cards.length || message" class="shared-wishes" ref="panel" aria-live="polite">
    <section
      v-for="card in cards"
      :key="card.atlas_id"
      class="wish-panel"
      :class="{ matched: card.wanted && card.partner_wants }"
      :aria-label="'和' + card.partner.display_name + '的想去清单'"
    >
      <div class="landmark">
        <b><MapPin :size="15" />{{ card.name }}</b>
        <span class="companion"
          ><Avatar :user="card.partner" :size="19" />
          <span>{{
            card.partner_wants
              ? card.partner.display_name + ' 想去这里'
              : '和' + card.partner.display_name + '的共同地图'
          }}</span>
        </span>
      </div>
      <button
        class="want"
        type="button"
        :disabled="!!pending"
        :aria-pressed="card.wanted"
        :aria-label="card.wanted ? '取消我的想去' : undefined"
        @click="toggle(card)"
      >
        <Heart :size="16" :fill="card.wanted ? 'currentColor' : 'none'" />
        {{ wishLabel(card) }}
      </button>
      <div class="destination">
        <small>{{ card.wanted ? '已加入共同地图' : '只保存地点，双方可见' }}</small>
        <RouterLink
          v-if="card.spot_id"
          :to="{ path: '/me/atlas', query: { space: card.atlas_id, view: 'map', spot: card.spot_id } }"
          >查看地图<ChevronRight :size="14"
        /></RouterLink>
      </div>
    </section>
    <button type="button" class="retry" v-if="message" @click="refresh">{{ message }}</button>
  </div>
</template>

<style scoped>
.shared-wishes {
  order: 1;
  display: grid;
  gap: 10px;
  width: 100%;
  min-width: 0;
  flex: 0 0 100%;
  scroll-margin-bottom: calc(92px + env(safe-area-inset-bottom));
}
.wish-panel {
  display: grid;
  text-align: left;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  column-gap: 10px;
  border-radius: 18px;
  padding: 12px 12px 6px;
  color: var(--ink);
  background: linear-gradient(120deg, #e7f7ee 2%, #f6fbf4 64%, #fff2f3);
  border: 1px solid #d8eadb;
  animation: emerge 240ms ease-out;
}
.landmark b,
.companion,
.want,
.destination,
.destination a {
  display: flex;
  align-items: center;
  gap: 5px;
}
.landmark b {
  font-size: 15px;
  overflow-wrap: anywhere;
  line-height: 1.35;
}
.landmark svg {
  color: var(--brand);
  flex-shrink: 0;
}
.companion {
  font-size: 12px;
  font-weight: 550;
  margin-top: 5px;
}
.companion span {
  overflow-wrap: anywhere;
}
.want {
  justify-content: center;
  min-height: 42px;
  padding: 5px 11px;
  background: white;
  color: #a63558;
  border: 1px solid #f2d9df;
  border-radius: 22px;
  font-size: 13px;
  font-weight: 700;
  transition: background-color 0.22s;
}
.want[aria-pressed='true'] {
  background: #ffe6ed;
}
.matched .want {
  background: #b93660;
  border-color: #b93660;
  color: white;
}
.matched .want svg {
  animation: heartbeat 0.53s ease-out;
}
.destination {
  margin-top: 8px;
  border-top: 1px dashed #c8ddd1;
  justify-content: space-between;
  grid-column: 1/-1;
  min-height: 33px;
}
.destination small {
  color: #496957;
  font-size: 12px;
  font-weight: 500;
}
.destination a {
  min-height: 38px;
  gap: 0;
  color: var(--brand-strong);
  font-size: 13px;
  font-weight: 700;
}
.retry {
  color: #973146;
  font-size: 13px;
  min-height: 40px;
}
@keyframes emerge {
  from {
    opacity: 0;
    transform: translateY(-5px);
  }
}
@keyframes heartbeat {
  35% {
    transform: scale(1.32);
  }
  60% {
    transform: scale(0.89);
  }
  82% {
    transform: scale(1.1);
  }
}
</style>
