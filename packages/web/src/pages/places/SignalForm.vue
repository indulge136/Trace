<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowLeft, Check, Clock3, MapPin, Search } from 'lucide-vue-next'
import type { Place } from '@/types'
import PlacePicker from '@/components/PlacePicker.vue'
import { distance } from '../records/capture'
import { postDistance } from './shared'
import { topics, type Topic, type Site } from './signals'

const props = defineProps<{
  place?: Place
  center?: [number, number]
  radius?: number
  nearby: Site[]
  busy: boolean
  error: string
}>()
const emit = defineEmits<{
  back: []
  send: [id: string, topic: Topic, state: boolean]
}>()
const picker = ref<InstanceType<typeof PlacePicker>>()
const picked = ref<Site | Place>()
const target = computed(() => props.place || picked.value)
const selected = ref<{ topic: Topic; state: boolean }>()
const invalid = ref('')
function choose(place: Site | Place | null) {
  if (!place) return
  const { lat, lon } = place
  if (
    props.center &&
    props.radius &&
    (lat == null ||
      lon == null ||
      distance({ lat, lon }, { lat: props.center[0], lon: props.center[1] }) > props.radius)
  ) {
    invalid.value = '请选择当前范围内标有坐标的地点'
    picked.value = undefined
    return
  }
  invalid.value = ''
  picked.value = place
}
function submit() {
  if (!target.value || !selected.value || props.busy) return
  emit('send', target.value.id, selected.value.topic, selected.value.state)
}
</script>
<template>
  <form class="signal-form" @submit.prevent="submit">
    <button class="back" type="button" :disabled="busy" @click="emit('back')">
      <ArrowLeft :size="16" />返回提醒
    </button>
    <div class="pin">
      <MapPin :size="17" /><strong>{{ target?.name || '在哪儿看到的？' }}</strong>
      <button v-if="!place" type="button" class="search" @click="picker?.open()">
        <Search :size="14" />{{ picked ? '换地点' : '搜索地点' }}
      </button>
    </div>
    <div v-if="!place && nearby.length" class="choices" role="group" aria-label="附近地点">
      <button
        type="button"
        v-for="p in nearby"
        :key="p.id"
        :aria-pressed="target?.id === p.id"
        @click="choose(p)"
      >
        {{ p.name }}<small>{{ postDistance(p.distance_m) }}</small>
      </button>
    </div>
    <p v-if="invalid" role="alert">{{ invalid }}</p>
    <div class="menu" role="group" aria-label="选择一种现场情况">
      <div class="option" v-for="(topic, kind) in topics" :key="kind">
        <span><component :is="topic.icon" :size="16" />{{ topic.name }}</span>
        <button
          v-for="state in [true, false]"
          :key="String(state)"
          type="button"
          :class="{ caution: !state }"
          :aria-pressed="selected?.topic === kind && selected.state === state"
          @click="selected = { topic: kind, state }"
        >
          <Check v-if="selected?.topic === kind && selected.state === state" :size="13" />{{
            state ? topic.yes : topic.no
          }}
        </button>
      </div>
    </div>
    <small class="duration"><Clock3 :size="15" />公开地点和情况，隐藏昵称，30 分钟后过期。</small>
    <p v-if="error" role="alert">{{ error }}</p>
    <button class="btn primary" type="submit" :disabled="!target || !selected || busy">
      {{ busy ? '发布中…' : '发布提醒' }}
    </button>
    <PlacePicker
      v-if="!place"
      ref="picker"
      :model-value="null"
      public-only
      place-only
      modal-only
      @update:model-value="choose"
    />
  </form>
</template>
<style scoped>
.signal-form,
.menu {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
}
.back,
.pin,
.search,
.option span,
.option button,
.duration {
  display: flex;
  align-items: center;
  gap: 5px;
}
.back,
.search {
  font-size: 13px;
  font-weight: 650;
  color: var(--brand-strong);
  min-height: 36px;
  width: fit-content;
}
.pin {
  min-height: 44px;
  color: var(--brand-strong);
  padding: 5px 12px;
  background: var(--soft);
  border-radius: 14px;
}
.pin strong {
  font-size: 15px;
  flex: 1;
  line-height: 1.35;
  overflow-wrap: anywhere;
}
.search {
  flex: none;
}
.choices {
  display: flex;
  gap: 7px;
  overflow: auto;
  scrollbar-width: none;
}
.choices button {
  display: grid;
  gap: 3px;
  background: var(--bg);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 7px 10px;
  text-align: left;
  min-width: max-content;
  font-size: 13px;
  font-weight: 650;
}
.choices small {
  font-size: 11px;
  color: var(--muted);
}
.choices [aria-pressed='true'] {
  border-color: var(--brand);
  color: var(--brand-strong);
  background: var(--soft);
}
.menu {
  gap: 7px;
}
.option {
  display: grid;
  grid-template-columns: 62px repeat(2, minmax(0, 1fr));
  gap: 6px;
  align-items: center;
}
.option span {
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}
.option button {
  justify-content: center;
  gap: 2px;
  min-height: 43px;
  background: var(--bg);
  border-radius: 13px;
  font-weight: 650;
  font-size: 14px;
  transition:
    background 0.2s,
    transform 0.2s;
}
.option button:active {
  transform: scale(0.96);
}
.option [aria-pressed='true'] {
  background: var(--brand);
  color: white;
}
.option [aria-pressed='true'].caution {
  background: #a94a1a;
}
.duration {
  font-size: 12px;
  color: var(--muted);
}
.duration svg {
  flex: none;
}
[role='alert'] {
  color: var(--danger);
  font-size: 13px;
}
@media (max-width: 360px) {
  .option {
    grid-template-columns: 52px repeat(2, minmax(0, 1fr));
    gap: 4px;
  }
  .option button {
    font-size: 13px;
  }
  .option span {
    gap: 3px;
  }
  .menu {
    gap: 5px;
  }
  .signal-form {
    gap: 8px;
  }
}
@media (max-height: 645px) {
  .signal-form {
    gap: 6px;
  }
  .signal-form .back {
    min-height: 30px;
  }
  .option button {
    min-height: 36px;
  }
  .menu {
    gap: 4px;
  }
  .choices button {
    padding-block: 4px;
  }
  .signal-form .btn {
    position: sticky;
    bottom: 0;
    box-shadow: 0 0 0 5px white;
  }
}
</style>
