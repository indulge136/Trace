import { post } from './client'

export type Point = { lat: number; lon: number }
export type POI = Point & { id: string; name: string; address: string; city: string }
export type Mode = 'walking' | 'bicycling' | 'driving'
export const modes = { walking: '步行', bicycling: '骑行', driving: '驾车' }
export type Leg = { length_m: number; duration_s?: number; path: [number, number][] }
export function routeLeg(start: Point, end: Point, mode: Mode) {
  return post<Leg>('/maps/route', {
    start: { lat: start.lat, lon: start.lon },
    end: { lat: end.lat, lon: end.lon },
    mode,
  })
}
export function minutes(seconds: number) {
  return Math.max(1, Math.round(seconds / 60)) + ' 分钟'
}
