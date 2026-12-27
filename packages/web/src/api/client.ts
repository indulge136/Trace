const origin = '/api/v1'
let accountRevision = 0
let serverOffset = 0

export function serverNow() {
  return Date.now() + serverOffset
}

export function invalidateAccount() {
  accountRevision++
}
export const requestKey = (): string =>
  crypto.randomUUID?.() || Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code: string,
    public field?: string,
  ) {
    super(message)
  }
}

export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  const revision = accountRevision
  if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  if (options.method === 'POST' && !headers.has('Idempotency-Key'))
    headers.set('Idempotency-Key', requestKey())
  const response = await fetch(origin + path, { ...options, headers, credentials: 'same-origin' }).catch(
    () => {
      throw new ApiError('网络未连接，请检查连接后重试', 0, 'OFFLINE')
    },
  )
  // HTTP Date is rounded down to whole seconds. Anchor it at receipt as a lower
  // bound so a fast device won't repeatedly reload a share just before expiry.
  const serverDate = Date.parse(response.headers.get('Date') || '')
  if (Number.isFinite(serverDate)) serverOffset = serverDate - Date.now()
  const body = response.status === 204 ? null : await response.json().catch(() => null)
  if (revision !== accountRevision) throw new ApiError('当前账号已变更，请重试', 401, 'ACCOUNT_CHANGED')
  if (!response.ok)
    throw new ApiError(
      body?.message || (response.status === 413 ? '图片过大，请换一张' : '操作失败，请稍后重试'),
      response.status,
      body?.code,
      body?.field,
    )
  return body as T
}
export function post<T = any>(path: string, body?: any, method = 'POST'): Promise<T> {
  return api<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
}
export async function upload(file: File, key = requestKey()): Promise<string> {
  const data = new FormData()
  data.append('file', file)
  return (
    await api<{ id: string }>('/media', { method: 'POST', headers: { 'Idempotency-Key': key }, body: data })
  ).id
}
export const mediaUrl = (id: string, thumb = false) =>
  origin + '/media/' + encodeURIComponent(id) + (thumb ? '?variant=thumb' : '')
