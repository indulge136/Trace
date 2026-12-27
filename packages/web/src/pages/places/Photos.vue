<script setup lang="ts">
import { ref } from 'vue'
import PhotoViewer from '@/components/PhotoViewer.vue'
import { mediaUrl } from '@/api/client'
defineProps<{ ids: string[]; compact?: boolean; title?: string }>()
const current = ref('')
</script>

<template>
  <div v-if="ids.length" class="images" :class="{ compact }">
    <button type="button" v-for="(id, index) in ids" :key="id" @click="current = id">
      <img loading="lazy" :src="mediaUrl(id, true)" :alt="(title || '附图') + ' ' + (index + 1)" />
    </button>
    <PhotoViewer v-if="current" v-model="current" :ids="ids" :title="title" />
  </div>
</template>

<style scoped>
.images {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.images button {
  width: calc(33.3333% - 4px);
  max-width: 148px;
}
.images button:only-child {
  width: 100%;
  max-width: 340px;
}
.images img {
  border-radius: 12px;
  display: block;
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
}
.images button:only-child img {
  aspect-ratio: auto;
  max-height: 330px;
  object-fit: contain;
  object-position: left;
}
.images.compact button {
  width: min(100px, calc(33.33% - 4px));
}
.images.compact button img {
  aspect-ratio: 1;
  object-fit: cover;
}
</style>
