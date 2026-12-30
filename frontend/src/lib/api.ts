import { demoRequest } from './demo'

export const DEMO = import.meta.env.VITE_DEMO === '1'
export type Params = Record<string, string | undefined>

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

export function query(params: Params = {}): string {
  const entries = Object.entries(params).filter((e): e is [string, string] => Boolean(e[1]))
  return entries.length ? `?${new URLSearchParams(entries)}` : ''
}

async function request<T>(method: string, path: string, params?: Params, body?: unknown): Promise<T> {
  if (DEMO) return demoRequest<T>(method, path, params, body)
  let response: Response
  try {
    response = await fetch(`/api/${path}${query(params)}`, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError('The server does not answer. Start it with: python -m weatheriq serve', 0)
  }
  const data = await response.json().catch(() => null)
  if (!response.ok)
    throw new ApiError(
      typeof data?.detail === 'string' ? data.detail : `The request failed (${response.status}).`,
      response.status,
    )
  return data as T
}
export const get = <T>(path: string, params?: Params) => request<T>('GET', path, params)
export const post = <T>(path: string, body: unknown) => request<T>('POST', path, undefined, body)
export const patch = <T>(path: string, body: unknown) => request<T>('PATCH', path, undefined, body)

/** Downloads a file from the server and reports a readable error instead of opening a broken page. */
export async function download(path: string, params?: Params): Promise<void> {
  const url = DEMO ? path : `/api/${path}${query(params)}`
  const response = await fetch(url)
  if (!response.ok) throw new ApiError(`The file could not be created (${response.status}).`, response.status)
  const name = /filename="(.+?)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? path.split('/').pop()!
  save(await response.blob(), name)
}
export function save(blob: Blob, name: string): void {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}
