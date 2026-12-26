import * as L from 'leaflet'
import mapUrl from '../assets/wuhan.json?url'

interface BaseData {
  water: L.LatLngTuple[][]
  parks: L.LatLngTuple[][]
  rail: L.LatLngTuple[][]
  main: L.LatLngTuple[][]
  minor: L.LatLngTuple[][]
  labels: [string, number, number][]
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
  for (const [areas, color] of [
    [data.parks, '#bce7b4'],
    [data.water, '#a4dce9'],
  ] as const) {
    L.polygon(
      areas.map((ring) => [ring]),
      { ...options, stroke: false, fillColor: color, fillOpacity: 1 },
    ).addTo(map)
  }
  L.polyline(data.rail, { ...options, color: '#c6d3c9', weight: 1.2, dashArray: '3,4' }).addTo(map)
  L.polyline(data.minor, { ...options, color: '#ffffff', weight: 2.5 }).addTo(map)
  L.polyline(data.main, { ...options, color: '#edce91', weight: 4.6 }).addTo(map)
  L.polyline(data.main, { ...options, color: '#fff3c7', weight: 2.8 }).addTo(map)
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
    if (map.getZoom() >= 11.5) captions.addTo(map)
    else captions.remove()
  }
  labels()
  map.on('zoomend', labels)
}
