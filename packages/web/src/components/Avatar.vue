<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { User } from '@/types'
import { mediaUrl } from '@/api/client'
const props = withDefaults(defineProps<{ user: User; size?: number }>(), { size: 40 })
const broken = ref(false)
watch(
  () => props.user?.avatar_id,
  () => (broken.value = false),
)
const palette = ['#177d70', '#ad6436', '#587c9d', '#826895', '#577d4a', '#b56164']
const color = computed(() => palette[(props.user?.display_name?.codePointAt(0) || 0) % palette.length])
</script>
<template>
  <span
    class="user-pic"
    :style="{ width: size + 'px', height: size + 'px', background: color, fontSize: size * 0.42 + 'px' }"
  >
    <img
      v-if="user?.avatar_id && !broken"
      :src="mediaUrl(user.avatar_id, true)"
      alt=""
      @error="broken = true"
    />
    <template v-else>{{ user?.display_name?.slice(0, 1) || '我' }}</template>
  </span>
</template>
<style scoped>
.user-pic {
  display: inline-grid;
  place-items: center;
  color: white;
  overflow: hidden;
  flex-shrink: 0;
  border-radius: 50%;
  font-weight: 600;
  line-height: 1;
}
.user-pic img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
</style>
