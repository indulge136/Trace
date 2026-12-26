import type { Point } from 'leaflet'

interface MotionPin {
  id: string
  position: Point
  fresh: boolean
}

// Leaflet recreates icons on a resize, clustering change or selection. Keep the
// original start times so drawing an icon again cannot restart its entrance.
export function pinMotion(signal: AbortSignal) {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
  const starts = new Map<string, number>()
  const seen = new Set<string>()
  let batch: string | number | undefined
  let previous: string | undefined
  let focusTime = -Infinity
  let opening = -Infinity
  let camera: Animation[] = []
  let canvas: HTMLElement | undefined

  function settle() {
    for (const animation of camera) animation.cancel()
    camera = []
    canvas?.querySelectorAll('.pin-arrive, .pin-lift, .locating').forEach((el) => {
      el.classList.remove('pin-arrive', 'pin-lift', 'locating')
    })
    starts.clear()
    focusTime = opening = -Infinity
  }
  reduced.addEventListener('change', settle, { signal })
  signal.addEventListener('abort', settle, { once: true })

  function layout(
    entrance: string | number | undefined,
    pins: MotionPin[],
    active: string | undefined,
    origin: Point,
    layers: (HTMLElement | undefined)[],
    chronological: boolean,
  ) {
    const time = performance.now()
    canvas = layers[0]
    if (pins.length && entrance && entrance !== batch) {
      batch = entrance
      seen.clear()
      settle()
      if (!reduced.matches) {
        // A selected post opens first. Other bubbles spread out from the map
        // centre, or from the location dot in nearby mode.
        if (!chronological) {
          pins.sort((left, right) => {
            if (left.id === active) return -1
            if (right.id === active) return 1
            return left.position.distanceTo(origin) - right.position.distanceTo(origin)
          })
        }
        const interval = Math.min(65, 420 / Math.max(1, pins.length - 1))
        opening = time
        pins.forEach((pin, index) => starts.set(pin.id, time + index * interval))
        if (!chronological) {
          for (const layer of layers) {
            if (!layer?.animate) continue
            camera.push(
              layer.animate([{ transform: 'scale(1.022)' }, { transform: 'scale(1)' }], {
                duration: 580,
                easing: 'cubic-bezier(.18,.68,.25,1)',
              }),
            )
          }
        }
      }
    } else if (active && previous && previous !== active && !reduced.matches) {
      starts.delete(active)
      focusTime = time
    } else if (entrance && entrance === batch && !reduced.matches) {
      // After refresh, animate only previously unseen fresh posts.
      for (const pin of pins) {
        if (pin.fresh && !seen.has(pin.id)) starts.set(pin.id, time)
      }
    }
    for (const pin of pins) seen.add(pin.id)
    previous = active
  }

  function decorate(face: HTMLElement | null | undefined, id: string) {
    if (reduced.matches || !face) return
    const start = starts.get(id)
    const now = performance.now()
    if (start !== undefined && now - start < 380) {
      face.classList.add('pin-arrive')
      face.style.animationDelay = Math.round(start - now) + 'ms'
    } else if (id === previous && now - focusTime < 320) {
      face.classList.add('pin-lift')
      face.style.setProperty('--lift-delay', Math.round(focusTime - now) + 'ms')
    }
  }

  function locate(dot: Element | undefined) {
    const elapsed = performance.now() - opening
    if (dot instanceof SVGElement && !reduced.matches && elapsed < 680) {
      dot.classList.add('locating')
      dot.style.animationDelay = -Math.round(elapsed) + 'ms'
    }
  }

  return { layout, decorate, locate, settle, reduced }
}
