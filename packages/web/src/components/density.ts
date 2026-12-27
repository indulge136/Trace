import * as L from 'leaflet'

export interface WeightedPoint {
  lat: number
  lon: number
  weight: number
}

// One canvas on the same projected pane as the Trace pins, including on the GCJ basemap.
export class Density extends L.Layer {
  private canvas = L.DomUtil.create('canvas', 'leaflet-zoom-hide')
  private max = 1

  constructor(private points: WeightedPoint[]) {
    super()
    for (const p of points) this.max = Math.max(this.max, p.weight)
    this.canvas.style.pointerEvents = 'none'
    this.canvas.setAttribute('aria-hidden', 'true')
  }

  onAdd(map: L.Map) {
    map.getPane('overlayPane')!.append(this.canvas)
    map.on('moveend resize', this.paint, this)
    this.paint()
    return this
  }

  onRemove(map: L.Map) {
    map.off('moveend resize', this.paint, this)
    this.canvas.remove()
    return this
  }

  private paint() {
    const map = this._map
    const { x: width, y: height } = map.getSize()
    if (!width || !height) return
    const canvas = this.canvas
    L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]))
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    if (!ctx) return
    const radius = Math.min(70, Math.max(32, Math.min(width, height) * 0.16))
    const dot = ctx.createRadialGradient(0, 0, 0, 0, 0, radius)
    dot.addColorStop(0, '#000')
    dot.addColorStop(1, 'transparent')
    ctx.fillStyle = dot
    for (const point of this.points) {
      const { x, y } = map.latLngToContainerPoint([point.lat, point.lon])
      if (x < -radius || y < -radius || x > width + radius || y > height + radius) continue
      ctx.setTransform(1, 0, 0, 1, x, y)
      ctx.globalAlpha = 0.23 + 0.73 * Math.sqrt(point.weight / this.max)
      ctx.fillRect(-radius, -radius, 2 * radius, 2 * radius)
    }
    // Overlapping kernels add intensity before color is assigned, independent of draw order.
    const image = ctx.getImageData(0, 0, width, height)
    const color = image.data
    const ramp = [
      [27, 144, 198],
      [42, 202, 149],
      [255, 223, 73],
      [255, 129, 46],
      [217, 53, 79],
    ]
    for (let i = 0; i < color.length; i += 4) {
      const alpha = color[i + 3]
      if (!alpha) continue
      const value = (alpha / 255) * (ramp.length - 1)
      const level = Math.min(Math.floor(value), ramp.length - 2)
      for (let c = 0; c < 3; c++) {
        color[i + c] = ramp[level][c] + (ramp[level + 1][c] - ramp[level][c]) * (value - level)
      }
      color[i + 3] = Math.min(188, alpha * 1.45)
    }
    ctx.putImageData(image, 0, 0)
  }
}
