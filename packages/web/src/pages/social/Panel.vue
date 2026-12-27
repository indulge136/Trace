<script setup lang="ts">
import { ArrowLeft, LogIn } from 'lucide-vue-next'
import { useRouter } from 'vue-router'
import { useApp } from '@/store'
const props = defineProps<{ title: string; back?: string; guest?: boolean; error?: string }>()
const app = useApp()
const router = useRouter()
function goBack() {
  if (window.history.state?.back) router.back()
  else router.push(props.back || '/me')
}
</script>

<template>
  <section class="soc-view">
    <header class="soc-head" :class="{ 'mobile-toolbar': !guest }">
      <button v-if="back" type="button" class="soc-icon soc-back" aria-label="返回" @click="goBack">
        <ArrowLeft />
      </button>
      <h1 class="soc-grow">
        <span>{{ title }}</span>
      </h1>
      <slot v-if="app.me || guest" name="actions" />
    </header>
    <div v-if="!app.me && !guest" class="soc-card soc-blank">
      <LogIn />
      <p>登录后查看{{ title }}</p>
      <button class="soc-btn primary" @click="app.requireLogin()">登录或注册</button>
    </div>
    <template v-else>
      <p v-if="error" class="soc-error" role="alert" style="margin-bottom: 14px">{{ error }}</p>
      <slot />
    </template>
  </section>
</template>
