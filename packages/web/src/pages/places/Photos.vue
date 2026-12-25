<script setup lang="ts">
import { mediaUrl } from '@/api/client'
defineProps<{ ids: string[] }>()
</script>

<template>
  <div v-if="ids.length" class="images">
    <a v-for="(id, index) in ids" :key="id" :href="mediaUrl(id)" target="_blank" rel="noopener">
      <img loading="lazy" :src="mediaUrl(id, true)" :alt="'附图 ' + (index + 1)" />
    </a>
  </div>
</template>

<style scoped>
.images {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.images a {
  width: calc(33.3333% - 4px);
  max-width: 148px;
}
.images a:only-child {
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
.images a:only-child img {
  aspect-ratio: auto;
  max-height: 330px;
  object-fit: contain;
  object-position: left;
}
</style>
