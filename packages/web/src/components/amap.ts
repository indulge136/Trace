import * as L from 'leaflet'
import * as transform from 'eviltransform'

// The package's browser build exposes a global with some CommonJS bundlers.
const wgs2gcj = transform.wgs2gcj ?? window.eviltransform?.wgs2gcj

// Leave Leaflet's interaction layer and all application data in WGS84.
// Only the pixel projection and the SDK view cross the GCJ-02 boundary.
export const amapCRS: L.CRS = Object.create(L.CRS.EPSG3857)
amapCRS.latLngToPoint = (p, zoom) => {
  const coord = L.latLng(p)
  const gcj = wgs2gcj(coord.lat, coord.lng)
  return L.CRS.EPSG3857.latLngToPoint(L.latLng(gcj.lat, gcj.lng), zoom)
}
amapCRS.pointToLatLng = (pixel, zoom) => {
  const gcj = L.CRS.EPSG3857.pointToLatLng(pixel, zoom)
  let { lat, lng } = gcj
  for (let i = 0; i < 4; i++) {
    const projected = wgs2gcj(lat, lng)
    lat += gcj.lat - projected.lat
    lng += gcj.lng - projected.lng
  }
  return L.latLng(lat, lng)
}

type SDKMap = {
  setZoomAndCenter(zoom: number, center: [number, number], immediately: boolean): void
  on(event: string, listener: () => void): void
  resize(): void
  destroy(): void
}
type SDK = { Map: new (target: HTMLElement, options: Record<string, unknown>) => SDKMap }
declare global {
  interface Window {
    _AMapSecurityConfig?: { serviceHost: string }
    eviltransform: typeof transform
    AMap?: SDK
  }
}
let loading: Promise<SDK> | undefined
function load(key: string) {
  if (loading) return loading
  window._AMapSecurityConfig = { serviceHost: location.origin + '/api/v1/_AMapService' }
  loading = new Promise<SDK>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = 'https://webapi.amap.com/maps?v=2.0&key=' + encodeURIComponent(key)
    script.onload = () => (window.AMap?.Map ? resolve(window.AMap) : reject())
    script.onerror = () => reject()
    document.head.append(script)
  })
  return loading
}

export function mountAMap(
  target: HTMLElement,
  map: L.Map,
  key: string,
  ready: () => void,
  fallback: () => void,
) {
  let instance: SDKMap | undefined
  let stopped = false
  const center = (): [number, number] => {
    const { lat, lng } = map.getCenter()
    const p = wgs2gcj(lat, lng)
    return [p.lng, p.lat]
  }
  function sync() {
    instance?.setZoomAndCenter(map.getZoom(), center(), true)
  }
  function resize() {
    instance?.resize()
    sync()
  }
  function destroy() {
    stopped = true
    clearTimeout(timeout)
    map.off('move', sync).off('resize', resize)
    instance?.destroy()
    instance = undefined
  }
  function fail() {
    if (stopped) return
    destroy()
    fallback()
  }
  const timeout = window.setTimeout(fail, 12000)
  load(key)
    .then((sdk) => {
      if (stopped) return
      instance = new sdk.Map(target, {
        center: center(),
        zoom: map.getZoom(),
        zooms: [3, 19],
        viewMode: '2D',
        animateEnable: false,
        interactive: false,
        resizeEnable: true,
        dragEnable: false,
        // Leaflet handles gestures. Disabling zoom here also blocks setZoomAndCenter.
        zoomEnable: true,
        keyboardEnable: false,
      })
      map.on('move', sync).on('resize', resize)
      instance.on('complete', () => {
        if (stopped) return
        clearTimeout(timeout)
        ready()
      })
    })
    .catch(fail)
  return destroy
}
