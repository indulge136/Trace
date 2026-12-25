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
  <main>
    <header>
      <svg viewBox="0 0 32 32" width="32" height="32" fill="none" aria-hidden="true">
        <rect width="32" height="32" rx="9" fill="#2259dc" />
        <path d="M5 17h5l4-10 4 18 4-10h5" stroke="white" stroke-width="2.4" stroke-linejoin="round" />
      </svg>
      Trace
    </header>
    <h1 :class="state" role="status">{{ labels[state] }}</h1>
    <p>Vue 3 <span>→</span> GET /api/v1/health <span>→</span> FastAPI</p>
    <footer>
      <button :disabled="state === 'pending'" @click="refresh">重新检测</button>
      <a href="/api/docs">查看接口文档 ↗</a>
    </footer>
  </main>
</template>

<style>
body { margin: 0; background: #f4f7fb; color: #15213b; font-family: system-ui, sans-serif; }
#app { min-height: 100dvh; display: grid; place-items: center; }
main { width: min(440px, 90vw); box-sizing: border-box; padding: clamp(20px, 5vw, 36px);
  background: white; border: 1px solid #dfe6ef; border-radius: 20px; box-shadow: 0 14px 40px #15213b09; }
header, footer, h1 { display: flex; align-items: center; gap: 12px; }
header { font-size: 22px; font-weight: 700; }
h1 { margin: 40px 0 12px; font-size: 24px; }
h1::before { content: ''; width: 10px; height: 10px; border-radius: 50%; background: #8191aa; }
.online::before { background: #099765; box-shadow: 0 0 0 5px #e2f7ef; }
.offline::before { background: #dc3e31; box-shadow: 0 0 0 5px #ffedeb; }
p { color: #52637b; font: 13px/1.7 monospace; }
span { color: #8594ae; }
footer { border-top: 1px solid #e8ecf4; margin-top: 32px; padding-top: 22px; justify-content: space-between; }
a, button { font: 600 14px system-ui; color: #2259dc; text-decoration: none; }
a:hover { text-decoration: underline; }
button { border: 0; border-radius: 8px; background: #2259dc; color: white; padding: 10px 16px; cursor: pointer; }
button:hover { background: #1744b2; }
button:disabled { opacity: .55; cursor: wait; }
</style>
