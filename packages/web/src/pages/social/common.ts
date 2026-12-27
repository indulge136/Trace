import { ref } from 'vue'
import { api } from '@/api/client'
import { useApp } from '@/store'
import type { User } from '@/types'
import type { components } from '../../../../contracts/schema'

export type Page<T> = { items: T[]; next_cursor?: string | null }
export type Group = { id: string; name: string; member_ids: string[]; version: number }
export type Message = { id: string; sender_id: string; body: string; created_at: string; read_at?: string }
export type MealPlan = components['schemas']['MealDetails']
export type MealDecision = components['schemas']['MealDecision']['status']
export type Chat = {
  id: string
  user: User
  created_at: string
  unread_count: number
  status: string
  version: number
  latest?: Message
}
export const notificationKinds: Record<string, string> = {
  visit: '互助进度',
  visit_admin: '互助争议',
  friend: '好友申请',
  contact: '联系申请',
  record: '好友分享',
  atlas: '双人地图册',
  duet: '同题一拍',
  capsule: '地点来信',
  relay: '街角接力',
  record_like: '帖子获赞',
  record_comment: '帖子评论',
  reaction: '足迹回应',
  question: '地点问答',
  answer: '回答反馈',
  mate: '邀约更新',
  reply: '讨论回应',
  message: '私信',
}
export const targetLabels: Record<string, string> = {
  place: '地点',
  record: '足迹',
  record_comment: '帖子评论',
  question: '问题',
  answer: '回答',
  mate: '约饭帖',
  mate_reply: '帖子回应',
  message: '私信',
  user: '个人资料',
}
export function dateTime(iso: string) {
  const d = new Date(iso)
  const today = d.toDateString() === new Date().toDateString()
  const day = today ? '' : d.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' }) + ' '
  return day + d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
}
export function useAction() {
  const app = useApp()
  const busy = ref(false)
  const error = ref('')
  async function run(fn: () => Promise<void>) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      await fn()
    } catch (e) {
      error.value = e instanceof Error ? e.message : '请求未成功，请稍后重试'
      app.toast(error.value, 'error')
    } finally {
      busy.value = false
    }
  }
  return { busy, error, run }
}
export function change(path: string, body: unknown, version?: number, method = 'PUT') {
  return api(path, {
    method,
    headers: version ? { 'If-Match': String(version) } : {},
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}
export async function allRows<T>(path: string): Promise<T[]> {
  const data: T[] = []
  let cursor: string | null | undefined
  do {
    const batch: Page<T> = await api(
      path + '?limit=100' + (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''),
    )
    data.push(...batch.items)
    cursor = batch.next_cursor
  } while (cursor)
  return data
}
