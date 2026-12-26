<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import { Route, UserPlus } from 'lucide-vue-next'
import { post } from '@/api/client'
import { useApp } from '@/store'
import { useAction } from './common'
import Panel from './Panel.vue'
const app = useApp()
const route = useRoute()
const router = useRouter()
const { error, busy, run } = useAction()
const token = new URLSearchParams(route.hash.slice(1)).get('token') || route.query.token
function redeem() {
  run(async () => {
    const request = await post('/invites/redeem', { token })
    app.toast(request.incoming ? '对方也向你发出了邀请' : '申请已送达')
    await router.replace('/inbox?tab=requests')
  })
}
</script>
<template>
  <Panel title="好友邀请" :error="error">
    <div class="soc-card soc-blank soc-ticket">
      <Route class="soc-trail" aria-hidden="true" />
      <UserPlus />
      <p>{{ token ? '确认后将向邀请人发出好友申请。' : '邀请链接不完整' }}</p>
      <button class="soc-btn primary" :disabled="busy || !token" @click="redeem">确认申请</button>
    </div>
  </Panel>
</template>

<style scoped>
.soc-ticket {
  padding-block: 42px;
  color: var(--brand-strong);
}
.soc-ticket .lucide-user-plus {
  background: var(--surface);
}
</style>
