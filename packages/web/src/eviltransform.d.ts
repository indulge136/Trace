declare module 'eviltransform' {
  export function wgs2gcj(lat: number, lon: number): { lat: number; lng: number }
}
