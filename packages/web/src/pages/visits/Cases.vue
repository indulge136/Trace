<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api } from '@/api/client'
import { format, useWrite } from '@/api/visits'
import { useRouter } from 'vue-router'
const url = '/admin/visit-disputes'
type Item = {
  id: string
  title: string
  version: number
  assigned: boolean
  taken: boolean
  deadline?: string
}
const items = ref<Item[]>([]),
  router = useRouter(),
  { error, busy, write } = useWrite()
onMounted(async () => {
  try {
    items.value = (await api<{ items: Item[] }>(url)).items
  } catch (e) {
    error.value = (e as Error).message
  }
})
async function assign(item: Item) {
  if (item.assigned || (await write(url + '/' + item.id + '/assign', {}, item)))
    router.push('/admin/visits/' + item.id)
}
</script>
<template>
  <section class="page stack visits">
    <h1>探店争议</h1>
    <p v-if="error" class="v-error">{{ error }}</p>
    <p v-else-if="!items.length">暂无待处理争议</p>
    <div class="card between wrap" v-for="item in items" :key="item.id">
      <div>
        {{ item.title }}
        <p class="small muted">
          {{ item.deadline ? '请于 ' + format(item.deadline) + ' 前处理' : '已超时，优先处理' }}
        </p>
      </div>
      <button class="btn" :disabled="busy || (item.taken && !item.assigned)" @click="assign(item)">
        {{ item.assigned ? '查看证据' : item.taken ? '已有经办人' : '领取争议' }}
      </button>
    </div>
  </section>
</template>
