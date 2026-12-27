<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { localZone, zoneNames } from '@/time'

const zone = defineModel<string>({ default: localZone })
defineProps<{ label: string }>()
const emit = defineEmits<{ change: [] }>()
const list = useId()
const choices = computed(() => Intl.supportedValuesOf?.('timeZone') ?? [])
const custom = ref(false)
const choice = computed({
  get: () => (custom.value || !Object.hasOwn(zoneNames, zone.value) ? 'other' : zone.value),
  set(value: string) {
    custom.value = value === 'other'
    if (custom.value) return
    zone.value = value
    emit('change')
  },
})
</script>
<template>
  <div class="field">
    <label class="field"
      >{{ label }}
      <select v-model="choice">
        <option v-for="(name, key) in zoneNames" :key="key" :value="key">{{ name }}</option>
        <option value="other">其他时区</option>
      </select>
    </label>
    <label class="field" v-if="choice === 'other'"
      >时区名称
      <input
        v-model.trim="zone"
        :list="list"
        required
        placeholder="例如 Asia/Manila"
        @change="emit('change')"
      />
      <datalist :id="list"><option v-for="id in choices" :key="id" :value="id" /></datalist>
    </label>
  </div>
</template>
