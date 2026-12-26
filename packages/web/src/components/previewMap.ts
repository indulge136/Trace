import * as L from 'leaflet'
import mapUrl from '../assets/wuhan.json?url'
const [campusUrl] = Object.values(
  import.meta.glob<string>('../assets/campus-map.local.json', {
    eager: true,
    import: 'default',
    query: '?url',
  }),
)

interface BaseData {
  water: L.LatLngTuple[][]
  parks: L.LatLngTuple[][]
  rail: L.LatLngTuple[][]
  main: L.LatLngTuple[][]
  minor: L.LatLngTuple[][]
  labels: [string, number, number][]
}

interface CampusData {
  bounds: [L.LatLngTuple, L.LatLngTuple]
  water: L.LatLngTuple[][]
  courts: L.LatLngTuple[][]
  buildings: L.LatLngTuple[][]
  paths: L.LatLngTuple[][]
}

// The demonstration has a small local vector layer beneath the network tiles.
export async function previewMap(map: L.Map, signal: AbortSignal) {
  const response = await fetch(mapUrl, { signal })
  if (!response.ok) throw new Error('示意底图不可用')
  const data: BaseData = await response.json()
  if (signal.aborted) return
  const pane = map.createPane('preview')
  pane.style.zIndex = '150'
  pane.style.pointerEvents = 'none'
  const renderer = L.canvas({ pane: 'preview', padding: 0.25 }).addTo(map)
  const options = { renderer, pane: 'preview', interactive: false }
  function fillAreas(areas: L.LatLngTuple[][], color: string, style?: L.PolylineOptions) {
    return L.polygon(
      areas.map((ring) => [ring]),
      { ...options, stroke: false, fillColor: color, fillOpacity: 1, ...style },
    )
  }
  fillAreas(data.parks, '#bce7b4').addTo(map)
  fillAreas(data.water, '#a4dce9').addTo(map)
  L.polyline(data.rail, { ...options, color: '#c6d3c9', weight: 1.2, dashArray: '3,4' }).addTo(map)
  L.polyline(data.minor, { ...options, color: '#ffffff', weight: 2.5 }).addTo(map)
  L.polyline(data.main, { ...options, color: '#edce91', weight: 4.6 }).addTo(map)
  L.polyline(data.main, { ...options, color: '#fff3c7', weight: 2.8 }).addTo(map)

  // Keep the campus beneath the online tiles and load it only at street level.
  const campus = L.layerGroup()
  let loading = false
  let bounds: L.LatLngBounds | undefined
  async function campusDetail() {
    if (!campusUrl) return
    if (map.getZoom() < 14 || (bounds && !bounds.intersects(map.getBounds()))) {
      campus.remove()
      return
    }
    campus.addTo(map)
    if (loading || campus.getLayers().length) return
    loading = true
    try {
      const response = await fetch(campusUrl, { signal })
      if (!response.ok) return
      const detail: CampusData = await response.json()
      if (signal.aborted) return
      bounds = L.latLngBounds(detail.bounds)
      if (!bounds.intersects(map.getBounds())) campus.remove()
      const style: L.PolylineOptions = { fillRule: 'nonzero', smoothFactor: 0.3 }
      fillAreas(detail.water, '#a4dce9', style).addTo(campus)
      fillAreas(detail.courts, '#addfb4', style).addTo(campus)
      fillAreas(detail.buildings, '#d5dfdc', style).addTo(campus)
      L.polyline(detail.paths, { ...options, color: '#ffffff', weight: 1.8 }).addTo(campus)
    } catch {
      // The city layer can still render if the optional campus asset is unavailable.
    } finally {
      loading = false
    }
  }
  campusDetail()
  map.on('moveend', campusDetail)

  const captions = L.layerGroup()
  for (const [name, lat, lon] of data.labels) {
    const label = document.createElement('span')
    label.textContent = name
    L.marker([lat, lon], {
      pane: 'preview',
      zIndexOffset: 2000,
      keyboard: false,
      interactive: false,
      icon: L.divIcon({ html: label, className: 'area-name', iconSize: [74, 24] }),
    }).addTo(captions)
  }
  function labels() {
    // The offline vector layer only covers Wuhan. Keep the orientation grid at regional scale.
    map.getContainer().classList.toggle('regional', map.getZoom() < 10)
    if (map.getZoom() >= 11.5) captions.addTo(map)
    else captions.remove()
  }
  labels()
  map.on('zoomend', labels)
}
