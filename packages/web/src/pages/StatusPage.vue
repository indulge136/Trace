<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { checkHealth } from '../api/health'

const labels = { pending: '正在检测连接…', online: '前后端已连通', offline: '后端连接失败' }
const state = ref<keyof typeof labels>('pending')

async function refresh() {
  state.value = 'pending'
  try {
    await checkHealth()
    state.value = 'online'
  } catch {
    state.value = 'offline'
  }
}

onMounted(refresh)
</script>

<template>
  <section class="card">
    <header>
      <img src="../icon.svg" width="32" height="32" alt="" />
      Trace
    </header>
    <h1 :class="state" role="status">{{ labels[state] }}</h1>
    <p>Vue 3 <span>→</span> GET /api/v1/health <span>→</span> FastAPI</p>
    <footer>
      <button class="btn primary" :disabled="state === 'pending'" @click="refresh">重新检测</button>
      <a href="/api/docs">查看接口文档 ↗</a>
    </footer>
  </section>
</template>

<style scoped>
section {
  margin: 40px auto;
  width: min(440px, 90vw);
  padding: clamp(20px, 5vw, 36px);
}
header,
footer,
h1 {
  display: flex;
  align-items: center;
  gap: 12px;
}
header {
  font-size: 26px;
  color: var(--brand);
  font-weight: 950;
}
h1 {
  margin: 40px 0 12px;
  font-size: 24px;
}
h1::before {
  content: '';
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--muted);
}
.online::before {
  background: var(--leaf);
  box-shadow: 0 0 0 5px var(--soft);
}
.offline::before {
  background: var(--danger);
  box-shadow: 0 0 0 5px #ffedeb;
}
p {
  color: var(--muted);
  font: 13px/1.7 monospace;
}
span {
  color: var(--brand);
}
footer {
  border-top: 1px solid var(--line);
  margin-top: 32px;
  padding-top: 22px;
  justify-content: space-between;
}
a {
  font-size: 14px;
  font-weight: 600;
  color: var(--brand);
}
a:hover {
  text-decoration: underline;
}
footer {
  flex-wrap: wrap;
}
</style>
