import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

/** Keep the map and the first visible result in sync on the discovery tabs. */
export function useSpotList(followScroll = true) {
  const container = ref<HTMLElement>()
  const selected = ref('')
  const expanded = ref(false)
  const listeners = new AbortController()
  let destination: { top: number; smooth: boolean } | undefined

  function resume() {
    destination = undefined
  }

  function onScroll() {
    const list = container.value
    if (!list) return
    // A map click can select a card too close to the end to ever reach the top.
    if (destination) {
      const arrived = Math.abs(list.scrollTop - destination.top) < 1
      if (!arrived && destination.smooth) return
      resume()
      if (arrived) return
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
    // A far-away card would otherwise spend nearly a second catching up with the map.
    const far = Math.abs(target - list.scrollTop) > 2 * list.clientHeight
    smooth = smooth && !far && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
    destination = target === list.scrollTop ? undefined : { top: target, smooth }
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
      card.scrollIntoView({ block: 'nearest', behavior: 'instant' })
      // A scroll queued before the click can still fire even if the card was already visible.
      destination = { top: list.scrollTop, smooth: false }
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
