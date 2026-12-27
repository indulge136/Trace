import { Camera, Globe2, LockKeyhole, MessagesSquare, NotebookPen, Store, Users } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'
import type { Audience, ShareDuration } from '@/types'

export type QuickRecord = components['schemas']['QuickRecordSettings']
export type RecordField = QuickRecord['shown'][number]

export const fields: Record<RecordField, string> = {
  text: '文字',
  photo: '照片',
  voice: '语音',
  location: '地点',
  time: '时间',
  topics: '主题',
  review: '探店信息',
  audience: '谁可以看',
  shortcuts: '快捷工具',
  drafts: '草稿箱',
}
export const fieldKeys = Object.keys(fields) as RecordField[]
export const contentFields: RecordField[] = ['text', 'photo', 'voice']
export const durations: { value: ShareDuration; label: string }[] = [
  { value: null, label: '长期展示' },
  { value: '30m', label: '30 分钟' },
  { value: '2h', label: '2 小时' },
  { value: 'tonight', label: '今天结束前' },
  { value: '24h', label: '24 小时' },
]
export const choices: { key: Audience; icon: typeof LockKeyhole }[] = [
  { key: 'private', icon: LockKeyhole },
  { key: 'selected', icon: Users },
  { key: 'public', icon: Globe2 },
]

const full: QuickRecord = {
  shown: fieldKeys,
  photo_limit: 9,
  visibility: 'private',
  share_duration: null,
  show_location: true,
  review: false,
  topics: [],
}
export const presets: { name: string; detail: string; icon: typeof Camera; settings: QuickRecord }[] = [
  { name: '完整记录', detail: '显示全部选项', icon: NotebookPen, settings: full },
  {
    name: '一张照片',
    detail: '只拍照，自己看',
    icon: Camera,
    settings: { ...full, shown: ['photo'], photo_limit: 1, show_location: false },
  },
  {
    name: '文字语音',
    detail: '随时写，随时说',
    icon: MessagesSquare,
    settings: { ...full, shown: ['text', 'voice', 'drafts'], show_location: false },
  },
  {
    name: '探店体验',
    detail: '地点、花费和感受',
    icon: Store,
    settings: {
      ...full,
      shown: ['text', 'photo', 'location', 'time', 'topics', 'review', 'audience', 'drafts'],
      review: true,
    },
  },
]

// Snapshot once per editor so a background profile refresh cannot change an in-progress post.
export function quickRecord(saved?: QuickRecord | null): QuickRecord {
  const source = saved || full
  return {
    shown: fieldKeys.filter((key) => source.shown.includes(key)),
    photo_limit: source.photo_limit,
    visibility: source.visibility,
    share_duration: source.share_duration,
    show_location:
      source.show_location && source.shown.includes('location') && source.shown.includes('audience'),
    review: source.review,
    topics: [...source.topics],
  }
}
