import { api } from '@/api/client'
import type { FeedRecord, Place, Topic, User } from '@/types'

export type { Page } from '@/types'

export interface PlaceCard extends Place {
  distance_m: number | null
  waiting_count: number
  record_count: number
  recent_author_count: number
  cover: FeedRecord | null
  question: { id: string; body: string; created_at: string } | null
}

export interface PlaceDetails extends Place {
  children: Place[]
  version: number
}

export interface Answer {
  id: string
  body: string
  author: User
  source: string | null
  observed_date: string | null
  helpful: boolean
  media_ids: string[]
  created_at: string
  updated_at: string
  version: number
}

export interface Question {
  id: string
  body: string
  author: User
  place: Place
  topics: Topic[]
  status: 'open' | 'closed' | 'expired'
  answers: Answer[]
  answer_count: number
  can_edit_body?: boolean
  media_ids: string[]
  due_at: string | null
  created_at: string
  notes: { id: string; body: string; created_at: string }[]
  matched_answer_ids?: string[]
  version: number
}

export function timeText(date: string) {
  return new Date(date).toLocaleString('zh-CN', {
    year: 'numeric',
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

export function localInput(value: string | null) {
  if (!value) return ''
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

export const questionState = { open: '回答中', expired: '已到期', closed: '已结束' }
export const placeKind: Record<string, string> = { city: '城市', area: '区域', place: '地点' }

export function parentNames(place: Place) {
  return (
    place.path
      ?.slice(0, -1)
      .map((p) => p.name)
      .join(' · ') || ''
  )
}

export function update<T>(path: string, method: string, version: number, body?: object) {
  return api<T>(path, {
    method,
    headers: { 'If-Match': String(version) },
    body: body && JSON.stringify(body),
  })
}

export function topicRefs(topics: Topic[]) {
  return topics.map((t) => (t.id ? { id: t.id } : { name: t.name }))
}
