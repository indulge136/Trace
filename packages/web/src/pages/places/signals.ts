import { Armchair, Footprints, GlassWater, Guitar, PlugZap, UsersRound } from 'lucide-vue-next'
import type { components } from '../../../../contracts/schema'

type Schemas = components['schemas']
export type Board = Schemas['SignalBoard']
export type Signal = Schemas['SignalStatus']
export type Topic = Signal['topic']
export type Site = Schemas['SignalSite']

export const topics = {
  seat: { name: '座位', icon: Armchair, sign: '座', yes: '还有空座', no: '暂时满座' },
  queue: { name: '排队', icon: UsersRound, sign: '排', yes: '不用排队', no: '正在排队' },
  power: { name: '插座', icon: PlugZap, sign: '电', yes: '有空插座', no: '插座占满' },
  water: { name: '饮水', icon: GlassWater, sign: '水', yes: '可以接水', no: '暂停供水' },
  event: { name: '活动', icon: Guitar, sign: '演', yes: '活动进行中', no: '已经散场' },
  passage: { name: '通行', icon: Footprints, sign: '路', yes: '可以通行', no: '需要绕行' },
} satisfies Record<Topic, { name: string; icon: typeof Armchair; sign: string; yes: string; no: string }>

export function observed(row: Signal, state = row.state) {
  const topic = topics[row.topic]
  return state ? topic.yes : topic.no
}
export function signalId(row: Signal) {
  return row.place.id + ':' + row.topic
}
