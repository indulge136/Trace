import { defineStore } from 'pinia'
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import type { POI } from './api/maps'
import type { User } from './types'
import { api, ApiError, invalidateAccount, post } from './api/client'

export const useApp = defineStore('app', () => {
  const router = useRouter()
  const me = ref<User | null>(null)
  const ready = ref(false)
  const unread = ref(0)
  const message = ref('')
  const warning = ref(false)
  const config = ref({
    sample: false,
    demo_enabled: false,
    nearby_demo: null as { label: string; name: string; lat: number; lon: number } | null,
    tile_url: '',
    visits_enabled: false,
    amap_key: '',
    amap_services: false,
    visit_example: null as [POI, POI] | null,
  })
  const promptText = ref('')
  let timer = 0
  let confirmCallback: ((value: boolean) => void) | undefined
  function toast(text: string, kind?: 'error' | 'success') {
    message.value = text
    warning.value = kind === 'error'
    clearTimeout(timer)
    timer = window.setTimeout(() => (message.value = ''), 3200)
  }
  function confirm(text: string) {
    confirmCallback?.(false)
    promptText.value = text
    return new Promise<boolean>((resolve) => (confirmCallback = resolve))
  }
  function decide(result: boolean) {
    promptText.value = ''
    confirmCallback?.(result)
    confirmCallback = undefined
  }
  function requireLogin() {
    if (me.value) return true
    router.push({ path: '/login', query: { redirect: router.currentRoute.value.fullPath } })
    return false
  }
  async function refresh() {
    let next: User | null = null
    try {
      next = await api<User>('/me')
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401 && error.code !== 'ACCOUNT_CHANGED')) return
    }
    if (me.value?.id !== next?.id) {
      invalidateAccount()
      decide(false)
    } else if (me.value && next && (next.version ?? 0) < (me.value.version ?? 0)) {
      // A background refresh can arrive after the user saves new sharing defaults.
      unread.value = next.unread_count || 0
      return
    }
    me.value = next
    unread.value = next?.unread_count || 0
  }
  async function loginDemo() {
    const account = await post<User>('/auth/demo')
    await refresh()
    if (me.value?.id !== account.id) throw new Error('展示账号登录未完成，请重试')
    toast(`已登录展示账号「${account.display_name}」，由访客共用`)
  }
  async function init() {
    try {
      config.value = await api('/config')
      if (document.cookie.includes('trace_logged_in=1')) await refresh()
    } catch {
      toast('服务暂时未连接，请刷新页面重试', 'error')
    } finally {
      ready.value = true
    }
  }
  return {
    me,
    ready,
    unread,
    message,
    warning,
    promptText,
    toast,
    confirm,
    decide,
    requireLogin,
    loginDemo,
    refresh,
    init,
    config,
  }
})
