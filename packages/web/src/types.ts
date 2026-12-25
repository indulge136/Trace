export interface User {
  id: string
  handle: string
  display_name: string
  avatar_id: string | null
  bio: string
  role?: string
  settings?: Record<string, any>
  interests?: string[]
  timezone?: string
  version?: number
  unread_count?: number
}
export interface Place {
  id: string
  name: string
  kind: string
  parent_id: string | null
  description: string
  scope: string
  lat: number | null
  lon: number | null
  aliases: string[]
  path?: Place[]
  version?: number
}
export interface Topic {
  id?: string
  name: string
}
export type Audience = 'private' | 'public' | 'selected'
export interface FeedRecord {
  id: string
  author: User
  kind: 'note' | 'review'
  body: string
  media_ids: string[]
  occurred_at: string
  created_at: string
  timezone?: string
  place: Place | null
  topics: Topic[]
  visibility: Audience
  location_id?: string | null
  display_location_id?: string | null
  experience: {
    cost_minor?: number
    currency?: string
    wait_min?: number
    highlights?: string
    tips?: string
  }
  recipients?: (User & { reaction?: string })[]
  recipient_ids?: string[]
  my_reaction?: string | null
  version: number
}
export interface Group {
  id: string
  name: string
  member_ids: string[]
}
export interface Page<T> {
  items: T[]
  next_cursor: string | null
}
