// Receive an installed app's OS share locally. Never cache a photo or intercept the API.
const deliveries = new Map()
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))
self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'POST' || request.url !== self.location.origin + '/share/photos') return
  const delivery = crypto.randomUUID()
  let finished
  const pending = new Promise((resolve) => {
    finished = resolve
  })
  const cleanup = () => {
    deliveries.delete(delivery)
    finished()
  }
  event.waitUntil(pending)
  event.respondWith(
    (async () => {
      let photos = []
      try {
        const form = await request.formData()
        photos = form
          .getAll('images')
          .filter(
            (file) => file instanceof File && ['image/jpeg', 'image/png', 'image/webp'].includes(file.type),
          )
      } catch {
        // The receiving page offers a regular picker when the system payload is incomplete.
      }
      const timeout = setTimeout(cleanup, 120000)
      deliveries.set(delivery, (port) => {
        clearTimeout(timeout)
        port.postMessage(photos)
        cleanup()
      })
      return Response.redirect(self.location.origin + '/me/journey?mode=photos#receive-' + delivery, 303)
    })(),
  )
})
self.addEventListener('message', (event) => {
  if (event.origin !== self.location.origin || !event.ports[0] || !event.data?.receive) return
  const send = deliveries.get(event.data.receive)
  if (send) send(event.ports[0])
  else event.ports[0].postMessage([])
})
