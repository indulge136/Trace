import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

// One clock drives the map, traveler and slider. Let each moment stay on screen
// for a while before moving, even if two records share the same timestamp.
export function usePlayback(count: () => number, dwell = 760) {
  const cursor = ref(0)
  const max = computed(() => Math.max(0, count() - 1))
  const playing = ref(false)
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
  const reduced = ref(motion.matches)
  const travel = 1540
  const elapsed = ref(0)
  const progress = computed(() => Math.max(0, (elapsed.value - dwell) / travel))
  const playhead = computed(() => cursor.value + progress.value)
  let singleStep = false
  let playback = 0
  let started = 0

  function pause() {
    cancelAnimationFrame(playback)
    playing.value = false
  }
  function seek(position: number) {
    pause()
    const value = Math.min(max.value, Math.max(0, position))
    cursor.value = Math.floor(value)
    const portion = value - cursor.value
    elapsed.value = portion ? dwell + portion * travel : 0
  }
  function tick(now: number) {
    if (!playing.value || document.hidden) return pause()
    const passed = Math.max(0, now - started)
    if (passed >= dwell + travel) {
      elapsed.value = 0
      cursor.value = Math.min(cursor.value + 1, max.value)
      if (singleStep || cursor.value === max.value) return pause()
      started = now
    } else elapsed.value = passed
    playback = requestAnimationFrame(tick)
  }
  function start(step = false) {
    pause()
    if (!max.value) return
    if (cursor.value === max.value) seek(0)
    singleStep = step
    if (step) elapsed.value = Math.max(dwell, elapsed.value)
    started = performance.now() - elapsed.value
    playing.value = true
    playback = requestAnimationFrame(tick)
  }
  function stepBack() {
    seek(progress.value ? cursor.value : cursor.value - 1)
  }
  function motionChanged() {
    reduced.value = motion.matches
  }
  function visibilityChanged() {
    if (document.hidden) pause()
  }
  onMounted(() => {
    motion.addEventListener('change', motionChanged)
    document.addEventListener('visibilitychange', visibilityChanged)
  })
  onBeforeUnmount(() => {
    pause()
    motion.removeEventListener('change', motionChanged)
    document.removeEventListener('visibilitychange', visibilityChanged)
  })
  return { cursor, max, playing, reduced, progress, elapsed, playhead, pause, seek, start, stepBack }
}
