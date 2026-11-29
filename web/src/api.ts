// Thin fetch wrapper: bearer token, JSON in and out, the API's own plain error sentences.

export class ApiError extends Error {
  status: number
  constructor(status: number, detail: string) {
    super(detail)
    this.status = status
  }
}

const TOKEN_KEY = 'copo.token'

export function getToken(): string | null {
  try { return localStorage.getItem(TOKEN_KEY) } catch { return null }
}
export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch { /* storage unavailable: the session lasts until reload */ }
}

let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(fn: () => void) { onUnauthorized = fn }

function detailOf(data: unknown, fallback: string): string {
  if (data && typeof data === 'object' && 'detail' in data) {
    const d = (data as { detail: unknown }).detail
    if (typeof d === 'string') return d
    if (Array.isArray(d)) return d.map((x: { msg?: string }) => x.msg ?? String(x)).join('; ')
  }
  if (typeof data === 'string' && data && data.length < 300) return data
  return fallback
}

const FALLBACK: Record<number, string> = {
  0: 'Could not reach the server. Check your connection and try again.',
  403: 'You do not have access to this.',
  404: 'This was not found. It may have been removed.',
  500: 'Something went wrong on the server. Please try again.',
}

export async function api<T>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.body) }
  let res: Response
  try {
    res = await fetch(path, { method: opts.method ?? (body ? 'POST' : 'GET'), headers, body })
  } catch {
    throw new ApiError(0, FALLBACK[0])
  }
  if (res.status === 401 && path !== '/api/login') onUnauthorized()
  if (res.status === 204) return undefined as T
  const type = res.headers.get('content-type') ?? ''
  const data = type.includes('json') ? await res.json().catch(() => null) : await res.text()
  if (!res.ok) throw new ApiError(res.status, detailOf(data, FALLBACK[res.status] ?? FALLBACK[500]))
  return data as T
}

/** Fetch a file with the session token and hand it to the browser as a download. */
export async function download(path: string, filename: string) {
  let res: Response
  try {
    res = await fetch(path, { headers: { Authorization: `Bearer ${getToken() ?? ''}` } })
  } catch {
    throw new ApiError(0, FALLBACK[0])
  }
  if (!res.ok) {
    const type = res.headers.get('content-type') ?? ''
    const data = type.includes('json') ? await res.json().catch(() => null) : null
    throw new ApiError(res.status, detailOf(data, 'The file could not be prepared. Please try again.'))
  }
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong. Please try again.')
