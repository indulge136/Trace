<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api } from '@/api/client'
import { format } from '@/api/visits'
const data = ref<{
    available: number
    reserved: number
    entries: { id: string; kind: string; amount: number; incoming: boolean; at: string; task_id?: string }[]
  }>(),
  error = ref('')
const kinds: Record<string, string> = {
  grant: '初始赠送',
  reserve: '发布预留',
  refunded: '预留退回',
  paid: '验收发放',
}
onMounted(async () => {
  try {
    data.value = await api('/visits/wallet')
  } catch (e) {
    error.value = (e as Error).message
  }
})
</script>
<template>
  <section class="page stack visits">
    <RouterLink class="v-link" to="/visits">‹ 探店大厅</RouterLink>
    <h1>模拟积分</h1>
    <p v-if="error" class="v-error">{{ error }}</p>
    <template v-if="data"
      ><div class="card stack">
        <h2>可用 {{ data.available }} 分 · 预留 {{ data.reserved }} 分</h2>
        <p class="muted">仅限展示体验，初始 100 分，不可充值或提现。</p>
      </div>
      <h3>最近变动</h3>
      <component
        v-for="e in data.entries"
        :key="e.id"
        class="card between"
        :is="e.task_id ? 'RouterLink' : 'div'"
        :to="e.task_id ? '/visits/' + e.task_id : undefined"
      >
        <div>
          {{ kinds[e.kind] }}
          <p class="small muted">{{ format(e.at) }}</p>
        </div>
        <b
          >{{ e.kind === 'reserve' ? '−' : e.kind === 'paid' && !e.incoming ? '已划转 ' : '+'
          }}{{ e.amount }}</b
        ></component
      >
    </template>
  </section>
</template>
