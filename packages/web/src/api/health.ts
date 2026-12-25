import type { paths } from '../../../contracts/schema'

const endpoint = '/api/v1/health' satisfies keyof paths
type Health = paths[typeof endpoint]['get']['responses'][200]['content']['application/json']

export async function checkHealth(): Promise<void> {
  const response = await fetch(endpoint, { signal: AbortSignal.timeout(5000), cache: 'no-store' })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  const result: Health = await response.json()
  if (result.status !== 'ok') throw new Error('接口返回异常')
}
