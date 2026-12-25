import type { FeedRecord, Place } from '@/types'

// Free-form topics are supported too. These words help when posts have no tags
// or a venue only identifies its activity in the name or description.
const activities: [string, RegExp][] = [
  ['江西菜', /江西菜|赣菜|江西小炒/],
  ['咖啡', /咖啡|拿铁|手冲|卡布奇诺/],
  ['桌游', /桌游|桌面游戏/],
  ['读书', /读书|书店|阅读|图书馆|旧书/],
  ['猫', /猫|哈吉[米咪]/],
  ['狗', /狗|遛犬|汪星人/],
  ['甜品', /甜品|甜点|蛋糕|冰淇淋/],
  ['烘焙', /烘焙|面包/],
  ['早饭', /早饭|早餐|过早/],
  ['面食', /面食|汤面|热干面|面馆/],
  ['夜跑', /夜跑/],
  ['看展', /看展|展览|美术馆|画展|摄影展/],
  ['摄影', /摄影|拍照|街拍|扫街/],
  ['散步', /散步|遛弯|city\s*walk/i],
  ['音乐', /音乐|演唱会|听歌|livehouse/i],
  ['游戏', /游戏|开黑/],
]
const interests =
  /火锅|烧烤|自助餐|披萨|川菜|湘菜|粤菜|日料|小龙虾|奶茶|精酿|羽毛球|乒乓球|篮球|足球|游泳|跑步|健身|骑行|徒步|露营|爬山|攀岩|滑板|手作|木工|电影|剧本杀|旅行/
const generic =
  /^(日常|生活|记录|足迹|探店|打卡|美食|好吃|安静|新手友好|亲子友好|周末|户外|午餐|晚餐|一个人吃饭)$/

function recognize(text: string) {
  return activities.find(([, pattern]) => pattern.test(text))?.[0] || text.match(interests)?.[0]
}

function venueInterest(place?: Place | null) {
  if (place?.scope !== 'public' || place.kind !== 'place') return
  return recognize(place.name) || recognize(place.description || '')
}

function postInterest(record: FeedRecord) {
  const { place, body, topics, experience } = record
  const text = [body, experience?.highlights, experience?.tips].join(' ')
  const names = [place?.name, ...(place?.aliases || []), ...(place?.path || []).map((p) => p.name)]
  const tags = [
    ...topics.map((t) => t.name),
    ...Array.from(text.matchAll(/[#＃]([\p{L}\p{N}_-]+)/gu), (m) => m[1]),
  ].filter((tag) => tag && !generic.test(tag) && !names.includes(tag))
  const explicit = tags.find((tag) => text.includes(tag)) || tags[0]
  if (explicit) return recognize(explicit) || explicit
  const visiblePlace = record.display_location_id === place?.id ? place : null
  return recognize(text) || venueInterest(visiblePlace)
}

export function suggestedInterest(record?: FeedRecord, place?: Place, records: FeedRecord[] = []) {
  if (record) return postInterest(record) || (record.kind === 'review' ? '探店' : '')
  if (place?.scope !== 'public') return ''
  const category = venueInterest(place)
  if (category) return category
  const counts = new Map<string, number>()
  for (const item of records) {
    const topic = postInterest(item)
    if (topic) counts.set(topic, (counts.get(topic) || 0) + (item.kind === 'review' ? 2 : 1))
  }
  const top = [...counts].sort((a, b) => b[1] - a[1])[0]
  return top?.[0] || (place.kind === 'place' ? '探店' : '旅行')
}
