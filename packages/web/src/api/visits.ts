import type { components } from '../../../contracts/schema'
import type { Mode, Point } from './maps'
import type { Place } from '@/types'
import { api, mediaUrl, requestKey, ApiError } from './client'
import { ref } from 'vue'
import { localInput } from '@/time'

type Schemas = components['schemas']
export type RoutePage = Omit<Schemas['RoutePage'], 'items'> & { items: Visit[] }
export type Endpoint = Pick<Place, 'id' | 'name'> & { point?: Point }
export type Trip = {
  start: Endpoint
  end: Endpoint
  mode: Mode | 'demo'
  radius: number
}
export type Question = Schemas['Question']
export type Answer = Omit<Schemas['Answer'], 'media_ids'> & { media_ids: string[] }
type Nested = 'place' | 'reward' | 'reports' | 'revision' | 'decision' | 'dispute' | 'timeline' | 'draft'
export type Visit = Omit<Schemas['TaskView'], Nested> & {
  place: Place & { sample_poi?: string }
  reward: { amount: number; status: string }
  draft?: Answer[]
  reports?: { edition: number; answers: Answer[]; submitted_at: string }[]
  revision?: { reason?: string; question_ids?: string[] }
  decision?: { choice?: string; outcome?: string; checks?: Record<string, string> }
  dispute?: { reason: string; explanation?: string }
  timeline?: { action: string; at: string }[]
}
export function visitPin({ id, place, place_photo_id }: Visit) {
  return {
    id,
    name: place.name,
    lat: place.lat,
    lon: place.lon,
    photo: place_photo_id ? mediaUrl(place_photo_id, true) : undefined,
    symbol: '📷',
  }
}
export const statusLabel: Record<string, string> = {
  open: '等待接单',
  claimed: '已接单',
  observing: '观察中',
  submitted: '待验收',
  revision: '待补充',
  disputed: '争议处理中',
  accepted: '已完成',
  rejected: '已退回',
  expired: '已超时',
  cancelled: '已撤销',
}
export const sources = {
  observed: '亲眼观察',
  asked: '现场询问',
  opinion: '个人感受',
  closed: '临时关闭',
  no_photo: '现场禁拍',
  unknown: '无法确认',
}
export const types = {
  text: '现场细节',
  queue: '排队',
  stock: '库存',
  traffic: '客流',
  menu: '菜单',
  facility: '设施',
}
export function format(value?: string | null, zone = 'Asia/Shanghai') {
  return value ? localInput(value, zone).replace('T', ' ') : '—'
}
export function useWrite() {
  const busy = ref(false),
    error = ref('')
  let previous = '',
    key = ''
  async function write(path: string, data: unknown = {}, visit?: { version: number }, method = 'POST') {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      const body = JSON.stringify(data)
      const signature = JSON.stringify([method, path, visit?.version, body])
      if (previous !== signature) {
        key = requestKey()
        previous = signature
      }
      const headers = new Headers({ 'Idempotency-Key': key })
      if (visit) headers.set('If-Match', String(visit.version))
      const result = await api<Visit>(path, { method, headers, body })
      previous = ''
      return result
    } catch (e) {
      error.value = (e as Error).message
      if (e instanceof ApiError && e.status === 412)
        error.value = '委托已更新，请刷新后重新确认。未保存的文字请先复制。'
    } finally {
      busy.value = false
    }
  }
  return { write, busy, error }
}
