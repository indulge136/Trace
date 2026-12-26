<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Coins } from 'lucide-vue-next'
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
    <RouterLink class="v-link only-desktop" to="/visits">‹ 帮我看看</RouterLink>
    <header class="mobile-toolbar"><h1>模拟积分</h1></header>
    <p v-if="error" class="v-error">{{ error }}</p>
    <template v-if="data"
      ><div class="card stack wallet">
        <h2>
          可用 <strong>{{ data.available }}</strong> 分
        </h2>
        <p>预留 {{ data.reserved }} 分</p>
        <Coins aria-hidden="true" class="coins" />
        <p class="small">仅限展示体验，初始 100 分，不可充值或提现。</p>
      </div>
      <h3>最近变动</h3>
      <component
        v-for="e in data.entries"
        :key="e.id"
        class="card between movement"
        :is="e.task_id ? 'RouterLink' : 'div'"
        :to="e.task_id ? '/visits/' + e.task_id : undefined"
      >
        <div>
          {{ kinds[e.kind] }}
          <p class="small muted">{{ format(e.at) }}</p>
        </div>
        <b :class="{ credit: e.kind !== 'reserve' && (e.kind !== 'paid' || e.incoming) }"
          >{{ e.kind === 'reserve' ? '−' : e.kind === 'paid' && !e.incoming ? '已划转 ' : '+'
          }}{{ e.amount }}</b
        ></component
      >
    </template>
  </section>
</template>

<style scoped>
.wallet {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  color: white;
  background: var(--brand-strong);
  gap: 4px;
  font-variant-numeric: tabular-nums;
}
.wallet h2 {
  font-size: 16px;
  color: inherit;
}
.wallet strong {
  font-size: 38px;
  line-height: 1.2;
  font-family: var(--display);
  color: var(--sun);
}
.coins {
  position: absolute;
  right: 20px;
  top: 12px;
  width: 76px;
  height: 76px;
  color: var(--sun);
  fill: var(--brand);
  transform: rotate(12deg);
  z-index: -1;
}
.wallet .small {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed #ffffff6b;
  color: var(--soft);
}
.movement {
  padding-block: 14px;
  font-weight: 600;
}
a.movement:hover {
  border-color: var(--leaf);
}
.movement p {
  font-weight: 400;
}
.movement b {
  font-size: 17px;
  font-variant-numeric: tabular-nums;
}
.credit {
  color: var(--brand);
}
</style>
