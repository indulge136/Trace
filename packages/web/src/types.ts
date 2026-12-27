import type { components } from '../../contracts/schema'

export type RelayBadge = Pick<
  components['schemas']['RelayAlbum'],
  'id' | 'source_id' | 'prompt' | 'photos' | 'contributors' | 'expires_at'
>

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
  has_visits?: boolean
}
export interface Place {
  amap_linked?: boolean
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
export type ShareDuration = '30m' | '2h' | 'tonight' | '24h' | null
export interface Engagement {
  liked: boolean
  favorited: boolean
  like_count: number
  favorite_count: number
  comment_count: number
}
export interface FeedRecord extends Engagement {
  relay?: RelayBadge
  id: string
  author: User
  kind: 'note' | 'review'
  body: string
  media_ids: string[]
  occurred_at: string
  created_at: string
  timezone?: string
  place: Place | null
  distance_m?: number | null
  topics: Topic[]
  visibility: Audience
  share_duration?: ShareDuration
  expires_at?: string | null
  published_at?: string | null
  expired?: boolean
  duration_minutes?: number | null
  voice_ms?: number | null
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
export interface QuestionPreview {
  id: string
  kind: 'question'
  body: string
  media_ids: string[]
  author: User
  place: Place
  created_at: string
  distance_m: number | null
}
export type DiscoveryPost = FeedRecord | QuestionPreview
export interface Group {
  id: string
  name: string
  member_ids: string[]
}
export interface Page<T> {
  items: T[]
  next_cursor: string | null
}
