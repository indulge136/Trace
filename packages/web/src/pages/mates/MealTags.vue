<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Plus } from 'lucide-vue-next'
import type { Topic } from '@/types'
import TopicInput from '@/components/TopicInput.vue'
import { mealStyles } from './mates'

const props = defineProps<{ cuisine?: boolean; compact?: boolean }>()
const chosen = defineModel<Topic[]>({ required: true })
const more = ref(false)
const dishes = ['家常菜', '食堂', '火锅', '面食', '烧烤', '自助餐', '甜品', '咖啡']
const options = computed(() => (props.cuisine ? dishes : props.compact ? mealStyles.slice(0, 3) : mealStyles))
const includes = (name: string) => chosen.value.some((item) => item.name === name)
const duration = ['只约这一顿', '长期饭搭子']
function append(current: Topic[], topic: Topic) {
  if (current.some((item) => item.name === topic.name)) return current
  const others =
    !props.cuisine && duration.includes(topic.name)
      ? current.filter((item) => !duration.includes(item.name))
      : current
  return [...others, topic]
}
const extras = computed({
  get: () => chosen.value.filter((item) => !options.value.includes(item.name)),
  set: (value: Topic[]) => {
    const preset = chosen.value.filter((item) => options.value.includes(item.name))
    chosen.value = value.reduce(append, preset)
  },
})
function toggle(topic: Topic) {
  const name = topic.name
  if (includes(name)) {
    chosen.value = chosen.value.filter((item) => item.name !== name)
    return
  }
  chosen.value = append(chosen.value, topic)
}
</script>

<template>
  <div class="field">
    <div
      class="row wrap tags"
      :class="{ compact }"
      role="group"
      :aria-label="cuisine ? '饮食类别' : '相处方式'"
    >
      <button
        v-for="name in options"
        :key="name"
        class="chip"
        type="button"
        :class="{ active: includes(name) }"
        :aria-pressed="includes(name)"
        @click="toggle({ name })"
      >
        <Check v-if="!compact && includes(name)" :size="14" />{{
          compact && name === '随和不强求聊天' ? '不强求聊天' : name
        }}
      </button>
      <button
        v-if="!compact && !cuisine && !extras.length"
        class="chip custom"
        type="button"
        :aria-expanded="more"
        @click="more = !more"
      >
        <Plus :size="14" />自定义
      </button>
    </div>
    <TopicInput
      v-if="!compact && (cuisine || more || extras.length)"
      v-model="extras"
      typed-only
      :placeholder="cuisine ? '其他菜系或口味，回车添加' : '输入自己的相处偏好，回车添加'"
    />
  </div>
</template>

<style scoped>
.tags {
  gap: 7px;
}
.chip {
  min-height: 36px;
  gap: 3px;
  padding-inline: 11px;
}
.chip.active {
  padding-inline: 8px;
}
.custom {
  color: var(--brand);
  border-style: dashed;
}
.compact .chip {
  flex: 1;
  white-space: nowrap;
  min-height: 34px;
  padding-inline: 6px;
  background: transparent;
}
.compact .chip.active {
  background: var(--soft);
  color: var(--brand-strong);
  border-color: var(--leaf);
}
@media (max-width: 359px) {
  .compact {
    gap: 4px;
  }
  .compact .chip {
    font-size: 12px;
    padding-inline: 2px;
  }
}
</style>
