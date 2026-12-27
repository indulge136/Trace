import {
  computed,
  reactive,
  ref,
  inject,
  onMounted,
  onUnmounted,
  watch,
  nextTick,
  type InjectionKey,
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError, requestKey } from '@/api/client'
import { useApp } from '@/store'
import { localInput } from '@/time'
import { useExpiry, hasExpired } from '../records/expiry'
import type { components } from '../../../../contracts/schema'

type S = components['schemas']
export type Book = S['AtlasBook']
export type Plan = S['AtlasPlan']
export type Stop = S['AtlasStop']
export type Spot = S['AtlasPlace']
export type Entry = S['AtlasEntry']
export type Member = S['Membership']
export type Duet = S['AtlasDuet']
export const photos = (t: Book) => t.stops.flatMap((s) => s.entries.flatMap((e) => e.photos))
export const front = (s: Stop) => s.entries.find((e) => e.pick)?.pick || s.entries.flatMap((e) => e.photos)[0]
export const short = (day: string) => day.slice(5).replace('-', '.')
export const status = (t: Book) => (t.finished ? '已成册' : t.stops.length ? '进行中' : '筹备中')
export const stamp = (s: Stop) => localInput(s.at, s.timezone).slice(11)
export const dateLabel = (t: Book) =>
  t.start.replaceAll('-', '.') + (t.start === t.end ? '' : ' – ' + t.end.replaceAll('-', '.'))
export const groupDays = <T extends { day: string }>(items: T[]) =>
  [...new Set(items.map((p) => p.day))]
    .sort()
    .map((day) => ({ day, items: items.filter((p) => p.day === day) }))
export type Dialog =
  | 'manage'
  | 'place'
  | 'trip'
  | 'edit'
  | 'plan'
  | 'revise'
  | 'visit'
  | 'photos'
  | 'finish'
  | 'lightbox'
  | 'placeInfo'
  | 'archive'
type Target = {
  place?: Spot
  trip?: Book
  plan?: Plan
  stop?: Stop
  source?: Plan
  photo?: string
  visit?: boolean
}
export function createAtlas() {
  const app = useApp(),
    route = useRoute(),
    router = useRouter()
  const uid = app.me!.id
  const members = ref<Member[]>([]),
    member = computed(
      () =>
        members.value.find((m) => m.status === 'active' && m.id === route.query.space) ??
        members.value.find((m) => m.status === 'active'),
    )
  const root = computed(() => '/atlases/' + member.value?.id)
  const state = ref<S['AtlasMap']>({ places: [], trips: [] })
  const moments = computed(() => state.value.moments ?? [])
  const crossings = computed(() => state.value.crossings ?? [])
  let loadedSpace: string | undefined
  const spots = computed(() => Object.fromEntries(state.value.places.map((p) => [p.id, p])))
  const trips = computed(() => state.value.trips)
  const trip = computed(() => trips.value.find((t) => t.id === route.query.trip))
  const reading = computed(() => !!trip.value && route.query.view === 'read')
  const stopList = computed(() => trips.value.flatMap((t) => t.stops.map((s) => ({ s, t }))))
  const planList = computed(() => trips.value.flatMap((t) => t.plans.map((p) => ({ p, t }))))
  const kept = computed(() => {
    const cities = new Set(
      [...(trip.value?.plans ?? []), ...(trip.value?.stops ?? [])]
        .map((x) => spots.value[x.place_id]?.city)
        .filter(Boolean),
    )
    const rank = (p: Plan) =>
      Number(cities.has(spots.value[p.place_id]?.city)) * 2 +
      Number(spots.value[p.place_id]?.wishes.length === 2)
    return planList.value
      .filter(({ p }) => p.status === 'missed' && p.decision === 'keep' && !p.next_plan_id)
      .sort((x, y) => rank(y.p) - rank(x.p))
  })
  const my = (s: Stop) => s.entries.find((e) => e.author_id === uid)
  const dialog = ref<Dialog>(),
    target = ref<Target>({}),
    error = ref(''),
    busy = ref(false),
    loaded = ref(false)
  const selected = ref(''),
    frame = ref(0),
    center = ref<[number, number]>(),
    filter = ref('全部')
  let seq = 0,
    timer = 0
  function resetMap() {
    selected.value = ''
    center.value = undefined
    frame.value++
    filter.value = '全部'
  }
  function focus(p: Spot, entry?: Plan | Stop) {
    selected.value = entry?.id ?? p.id
    center.value = p.lat != null && p.lon != null ? [p.lat, p.lon] : undefined
    frame.value++
  }
  function close() {
    dialog.value = undefined
    target.value = {}
    error.value = ''
  }
  function open(d: Dialog, t: Target = {}) {
    target.value = t
    error.value = ''
    dialog.value = d
  }
  async function refresh(silent = false) {
    if (!silent) error.value = ''
    const id = ++seq
    try {
      const items = await api<Member[]>('/atlases')
      if (id !== seq) return
      const old = member.value?.id
      members.value = items
      if (old !== member.value?.id) {
        state.value = { places: [], trips: [] }
        resetMap()
        if (old) close()
      }
      if (member.value) {
        const space = member.value.id
        const result = await api<S['AtlasMap']>(root.value + '/map')
        if (id !== seq) return
        loadedSpace = space
        if (JSON.stringify(result) !== JSON.stringify(state.value)) state.value = result
      }
      loaded.value = true
    } catch (e) {
      if (id !== seq) return
      if (e instanceof ApiError && [401, 404].includes(e.status)) {
        members.value = []
        state.value = { places: [], trips: [] }
        close()
      }
      if (!silent) error.value = (e as Error).message
    }
  }
  function go(t?: Book, read = false, stop?: string, space = member.value?.id) {
    close()
    resetMap()
    return router.push({
      path: '/me/atlas',
      query: { space, trip: t?.id, view: read ? 'read' : undefined, stop },
    })
  }
  function showPage(id: string, animate = true) {
    const page = document.getElementById('page-' + id)
    if (!page) return
    selected.value = id
    const smooth = animate && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
    page.scrollIntoView({ block: 'start', behavior: smooth ? 'smooth' : 'auto' })
  }
  async function jump() {
    await nextTick()
    if (route.query.stop) showPage(String(route.query.stop), false)
    const { view, spot, space } = route.query
    if (view === 'map' && typeof spot === 'string' && space === member.value?.id) {
      const target = state.value.places.find((p) => p.id === spot)
      if (target) focus(target)
    }
  }
  watch(
    () => route.fullPath,
    async (v) => {
      if (!v.startsWith('/me/atlas')) return
      close()
      resetMap()
      if (loadedSpace !== member.value?.id) {
        state.value = { places: [], trips: [] }
        await refresh()
      }
      requestAnimationFrame(jump)
    },
  )
  let retry: { data: string; key: string } | undefined
  async function send(
    path: string,
    body?: unknown,
    method = 'POST',
    version?: number,
    after?: (id: string) => void,
  ) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    const submittedTarget = target.value
    const payload = JSON.stringify(body),
      fingerprint = JSON.stringify([path, payload, method, version])
    const key = retry?.data === fingerprint ? retry.key : requestKey()
    try {
      const headers: Record<string, string> = { 'Idempotency-Key': key }
      if (version != null) headers['If-Match'] = String(version)
      const response = await api<{ id: string }>(path, {
        method,
        headers,
        body: payload,
      })
      retry = undefined
      // The next dialog takes a snapshot of the current trip, including its photos.
      await refresh()
      // A background action (e.g. a wish) must not dismiss a newer dialog.
      if (dialog.value && target.value !== submittedTarget) return
      const refreshError = error.value
      close()
      if (refreshError) {
        error.value = '已保存，刷新失败，请重新加载地图册。' + refreshError
        return
      }
      after?.(response.id)
    } catch (e) {
      if (e instanceof ApiError && !e.status) retry = { data: fingerprint, key }
      error.value = (e as Error).message
      if (e instanceof ApiError && [404, 412].includes(e.status)) await refresh(true)
    } finally {
      busy.value = false
    }
  }
  function poll() {
    if (!document.hidden && !busy.value) void refresh(true)
  }
  useExpiry(
    () => [...moments.value, ...crossings.value.flat()],
    () => {
      state.value.moments = moments.value.filter((item) => !hasExpired(item))
      state.value.crossings = crossings.value.filter((pair) => !pair.some(hasExpired))
      if (filter.value === '都来过') resetMap()
      poll()
    },
  )
  onMounted(async () => {
    timer = window.setInterval(poll, 15000)
    window.addEventListener('focus', poll)
    await refresh()
    if (route.query.invite && member.value) open('manage')
    await jump()
  })
  onUnmounted(() => {
    seq++
    clearInterval(timer)
    window.removeEventListener('focus', poll)
  })
  return reactive({
    app,
    uid,
    members,
    member,
    root,
    state,
    moments,
    crossings,
    spots,
    trips,
    trip,
    reading,
    stopList,
    planList,
    kept,
    my,
    dialog,
    target,
    error,
    busy,
    loaded,
    selected,
    frame,
    center,
    filter,
    resetMap,
    focus,
    close,
    open,
    refresh,
    go,
    showPage,
    send,
  })
}
export const atlasKey: InjectionKey<ReturnType<typeof createAtlas>> = Symbol('atlas')
export const useAtlas = () => inject(atlasKey)!
