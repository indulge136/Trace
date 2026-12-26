import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

/** Keep the map and the first visible result in sync on the discovery tabs. */
export function useSpotList(followScroll = true) {
  const container = ref<HTMLElement>()
  const selected = ref('')
  const expanded = ref(false)
  const listeners = new AbortController()
  let destination: number | undefined

  function resume() {
    destination = undefined
  }

  function onScroll() {
    const list = container.value
    if (!list) return
    // A map click can select a card too close to the end to ever reach the top.
    if (destination !== undefined) {
      if (Math.abs(list.scrollTop - destination) < 1) resume()
      return
    }
    const top = list.scrollTop
    for (const card of list.querySelectorAll<HTMLElement>('[data-spot]')) {
      if (card.offsetTop + card.offsetHeight <= top) continue
      if (card.offsetTop < top + list.clientHeight) selected.value = card.dataset.spot!
      break
    }
  }

  function scrollTo(top: number, smooth = false) {
    const list = container.value
    if (!list) return
    const target = Math.max(0, Math.min(top, list.scrollHeight - list.clientHeight))
    destination = target === list.scrollTop ? undefined : target
    list.scrollTo({ top: target, behavior: smooth ? 'smooth' : 'instant' })
  }

  async function reveal(id: string, nearest = false) {
    selected.value = id
    expanded.value = false
    await nextTick()
    const list = container.value
    const card = list?.querySelector<HTMLElement>('[data-spot="' + id + '"]')
    if (!list || !card) return
    if (nearest) {
      const before = list.scrollTop
      card.scrollIntoView({ block: 'nearest' })
      destination = list.scrollTop !== before ? list.scrollTop : undefined
    } else scrollTo(card.offsetTop - 8, true)
  }

  onMounted(() => {
    const list = container.value
    if (!list || !followScroll) return
    const options = { passive: true, signal: listeners.signal }
    list.addEventListener('scroll', onScroll, options)
    // Resume immediately when a gesture interrupts smooth scrolling.
    for (const event of ['wheel', 'touchstart', 'pointerdown', 'keydown', 'scrollend']) {
      list.addEventListener(event, resume, options)
    }
  })
  onBeforeUnmount(() => listeners.abort())

  return { container, selected, expanded, reveal, scrollTo }
}
