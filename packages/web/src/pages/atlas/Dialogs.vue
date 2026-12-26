<script setup lang="ts">
import Modal from '@/components/Modal.vue'
import { useAtlas, type Dialog } from './state'
import { mediaUrl } from '@/api/client'
import Members from './Members.vue'
import PlaceForm from './PlaceForm.vue'
import AlbumForm from './AlbumForm.vue'
import TripForm from './TripForm.vue'
const a = useAtlas()
const titles: Record<Dialog, string> = {
  manage: '管理地图册',
  place: '添加地点',
  trip: '新建旅行',
  edit: '编辑旅行',
  plan: '安排地点',
  revise: '调整计划',
  visit: '记录到访',
  photos: '我的照片与配文',
  finish: '整理纪念册',
  lightbox: '查看照片',
  placeInfo: a.target.place?.name || '地点详情',
  archive: '我的投稿',
}
</script>
<template>
  <Modal :model-value="!!a.dialog" :title="titles[a.dialog!]" @update:model-value="!a.busy && a.close()">
    <div class="atlas-dialog stack">
      <p v-if="a.error" class="atlas-error" role="alert">{{ a.error }}</p>
      <Members v-if="a.dialog === 'manage'" />
      <PlaceForm v-else-if="a.dialog === 'place' || a.dialog === 'placeInfo'" />
      <AlbumForm v-else-if="a.dialog === 'photos' || a.dialog === 'finish'" />
      <img v-else-if="a.dialog === 'lightbox' && a.target.photo" :src="mediaUrl(a.target.photo)" alt="照片" />
      <TripForm v-else /></div
  ></Modal>
</template>
