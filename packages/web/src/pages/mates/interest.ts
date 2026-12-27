import type { FeedRecord, Place } from '@/types'

// Prefer a specific cuisine or menu item over broad tags such as 烤肉 and 自助餐.
const cuisines =
  /江西菜|川菜|湘菜|粤菜|鄂菜|湖北菜|江浙菜|本帮菜|东北菜|新疆菜|云南菜|潮汕菜|客家菜|日料|韩餐|泰国菜|西餐|家常菜/
const dishes =
  /火锅|烧烤|烤肉|烤鱼|小龙虾|串串|麻辣烫|冒菜|鸡爪|羊排|牛排|海鲜|汤包|小笼包|饺子|馄饨|米粉|炒粉|炒饭|盖饭|煲仔饭|披萨|汉堡|炸鸡|寿司|轻食|沙拉|面食|甜品|面包|咖啡|奶茶|果茶|果汁|精酿/
const categories: [string, RegExp][] = [
  ['面食', /汤面|热干面|牛肉面|拉面|拌面|面馆/],
  ['烤肉', /烧肉|烤排骨/],
  ['咖啡', /拿铁|手冲|卡布奇诺|奶咖/],
  ['甜品', /甜点|甜铺|甜食|蛋糕|冰淇淋|双皮奶/],
  ['烘焙', /烘焙|点心/],
  ['自助餐', /自助餐/],
  ['小吃', /小吃|小食摊/],
]

function recognize(text: string) {
  if (/羊排自助|自助羊排/.test(text)) return '羊排自助'
  if (/赣菜|赣味|江西小炒/.test(text)) return '江西菜'
  return (
    text.match(cuisines)?.[0] ||
    text.match(dishes)?.[0] ||
    categories.find(([, pattern]) => pattern.test(text))?.[0]
  )
}

function venueInterest(place?: Place | null) {
  if (place?.scope !== 'public' || place.kind !== 'place') return
  return recognize([place.name, ...(place.aliases || []), place.description].join(' '))
}

function postInterest(record: FeedRecord) {
  if (record.visibility !== 'public' || record.expired) return
  const { place, body, topics, experience } = record
  const text = [...topics.map((t) => t.name), body, experience?.highlights, experience?.tips].join(' ')
  const topic = recognize(text)
  if (topic) return topic
  // A casual note about e.g. a cat outside a café need not lead to a meal search.
  if (record.kind === 'note' && text.trim() && !/好吃|好喝|味道|点菜|口味/.test(text)) return
  if (record.display_location_id === place?.id) return venueInterest(place)
}

export function suggestedInterest(record?: FeedRecord, place?: Place, records: FeedRecord[] = []) {
  if (record) return postInterest(record) || ''
  if (place?.scope !== 'public' || place.kind !== 'place') return ''
  const counts = new Map<string, number>()
  for (const item of records) {
    const topic = postInterest(item)
    if (topic) counts.set(topic, (counts.get(topic) || 0) + (item.kind === 'review' ? 2 : 1))
  }
  const top = [...counts].sort((a, b) => b[1] - a[1])[0]
  return top?.[0] || venueInterest(place) || ''
}
