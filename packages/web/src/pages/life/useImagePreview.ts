import { computed, onBeforeUnmount, ref, watch } from 'vue'

// Keep the previous preview on screen during edits. Only enable saving after
// the new image matches the current caption, theme and photos.
export function useImagePreview<T>(source: () => T | undefined, draw: (value: T) => Promise<Blob>) {
  const url = ref('')
  const error = ref('')
  const retry = ref(0)
  const pending = ref(false)
  function replace(blob?: Blob) {
    if (url.value) URL.revokeObjectURL(url.value)
    url.value = blob ? URL.createObjectURL(blob) : ''
    pending.value = false
  }
  watch(
    [source, retry],
    ([data], _, cleanup) => {
      error.value = ''
      if (data === undefined) return replace()
      pending.value = true
      let outdated = false
      const timeout = window.setTimeout(async () => {
        try {
          const blob = await draw(data)
          if (!outdated) replace(blob)
        } catch {
          if (outdated) return
          replace()
          error.value = '图片暂时无法生成，可重新选择照片或重试。'
        }
      }, 100)
      cleanup(() => {
        outdated = true
        clearTimeout(timeout)
      })
    },
    { immediate: true },
  )
  onBeforeUnmount(() => replace())
  const download = computed(() => (pending.value ? '' : url.value))
  return { url, download, error, retry }
}
