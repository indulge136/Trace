<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowRight, Eye, EyeOff, MapPinned, UserRound } from 'lucide-vue-next'
import { useRoute, useRouter } from 'vue-router'
import { post } from '@/api/client'
import { useApp } from '@/store'
import { useAction } from './common'

const app = useApp()
const router = useRouter()
const route = useRoute()
const registering = computed(() => route.path === '/register')
const handle = ref('')
const name = ref('')
const password = ref('')
const visible = ref(false)
const { busy, error, run } = useAction()
watch(registering, () => {
  error.value = ''
  password.value = ''
  visible.value = false
})
function submit(demo = false) {
  run(async () => {
    if (demo) {
      await post('/auth/demo')
    } else {
      const action = registering.value ? 'register' : 'login'
      await post('/auth/' + action, {
        handle: handle.value.trim(),
        display_name: name.value.trim(),
        password: password.value,
      })
    }
    await app.refresh()
    const dest = String(route.query.redirect || '')
    const safe = /^\/(?![\/\\])/.test(dest) && !/^\/(login|register)/.test(dest)
    await router.replace(safe ? dest : '/home/discover')
  })
}
</script>

<template>
  <div class="soc-view auth">
    <section class="soc-card auth-box">
      <div class="marker"><MapPinned :size="26" /></div>
      <h1>{{ registering ? '创建账号' : '登录 Trace' }}</h1>
      <p class="soc-muted">
        {{ registering ? '好友可以通过用户号找到你。' : '继续记录足迹，查看亲友近况。' }}
      </p>
      <div v-if="app.config.demo_enabled && !registering" class="quick-demo">
        <button class="btn" type="button" :disabled="busy" @click="submit(true)">
          <UserRound :size="17" />一键登录展示账号
        </button>
        <small class="muted">共用账号，已准备好亲友动态和个人足迹。</small>
      </div>
      <form class="soc-stack auth-form" @submit.prevent="submit()">
        <label class="soc-label"
          >用户号
          <input
            v-model="handle"
            class="soc-field"
            autocomplete="username"
            required
            maxlength="40"
            placeholder="输入用户号"
            autocapitalize="none"
            spellcheck="false"
          />
          <span v-if="registering" class="soc-muted">3–40 位英文字母、数字、下划线或短横线</span>
        </label>
        <label v-if="registering" class="soc-label"
          >昵称（可选）
          <input
            v-model="name"
            class="soc-field"
            autocomplete="nickname"
            placeholder="你想被怎样称呼？"
            maxlength="30"
          />
        </label>
        <label class="soc-label"
          >密码
          <span class="passfield">
            <input
              v-model="password"
              class="soc-field"
              :type="visible ? 'text' : 'password'"
              :placeholder="registering ? '至少 8 个字符' : '输入密码'"
              :autocomplete="registering ? 'new-password' : 'current-password'"
              required
              :minlength="registering ? 8 : 1"
              maxlength="256"
            />
            <button
              class="soc-icon"
              :aria-label="visible ? '隐藏密码' : '显示密码'"
              type="button"
              @click="visible = !visible"
            >
              <EyeOff v-if="visible" /><Eye v-else />
            </button>
          </span>
        </label>
        <p v-if="error" class="soc-error" role="alert">{{ error }}</p>
        <button class="soc-btn primary" :disabled="busy">
          {{ busy ? '请稍候…' : registering ? '注册并登录' : '登录' }} <ArrowRight />
        </button>
      </form>
      <p class="switch">
        {{ registering ? '已有账号？' : '还没有账号？' }}
        <RouterLink :to="{ path: registering ? '/login' : '/register', query: route.query }">{{
          registering ? '直接登录' : '创建账号'
        }}</RouterLink>
      </p>
    </section>
  </div>
</template>

<style scoped>
.auth {
  max-width: 476px;
  display: grid;
  align-items: center;
  min-height: min(78dvh, 760px);
}
.auth-box {
  padding: clamp(22px, 6vw, 36px);
  border-radius: 24px;
  box-shadow: 0 20px 64px #19352f0c;
}
.marker {
  display: grid;
  place-items: center;
  background: var(--soc-soft);
  color: var(--brand);
  width: 52px;
  height: 52px;
  border-radius: 18px;
  margin-bottom: 20px;
}
.auth-box h1 {
  margin-bottom: 6px;
}
.auth-form {
  margin: 26px 0 20px;
  gap: 18px;
}
.auth-form .primary {
  height: 48px;
  font-size: 16px;
  margin-top: 4px;
}
.quick-demo {
  display: grid;
  gap: 6px;
  margin-top: 18px;
  text-align: center;
}
.quick-demo .btn {
  background: var(--soft);
  color: var(--brand);
  border: 1px solid #c4e2d8;
}
.passfield {
  position: relative;
  display: block;
}
.passfield .soc-field {
  padding-right: 46px;
}
.passfield button {
  position: absolute;
  top: 1px;
  right: 2px;
  color: var(--muted);
}
.switch {
  text-align: center;
  color: var(--muted);
  font-size: 14px;
}
.switch a {
  color: var(--brand);
  font-weight: 650;
  text-decoration: none;
}
</style>
