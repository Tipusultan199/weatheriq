import type { Params } from './api'

/** Static demo: answers recorded from the real API. Edits stay in this browser tab. Filters work one at a time, for the last 12 months. */
type Row = Record<string, unknown>
const memory = new Map<string, unknown>()

async function load<T>(name: string): Promise<T> {
  if (!memory.has(name)) {
    const response = await fetch(`./demo/${name}.json`)
    if (!response.ok)
      throw new Error(
        'This combination of filters is not part of the online demo. Clear the filters and choose one, or run the full version from the repository.',
      )
    memory.set(name, await response.json())
  }
  return structuredClone(memory.get(name)) as T
}
const slug = (s: string) =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')

export async function demoRequest<T>(method: string, path: string, params: Params = {}, body?: unknown): Promise<T> {
  if (method === 'GET') {
    const [head, id] = path.split('/')
    if (id) {
      const all = await load<Record<string, T>>(head === 'products' ? 'product' : 'customer')
      if (!all[id]) throw new Error('This detail view is not part of the online demo.')
      return all[id]
    }
    const parts = [head]
    if (params.start) parts.push(params.start, params.end!)
    for (const k of ['family', 'region', 'channel']) if (params[k]) parts.push(slug(params[k]!))
    return load<T>(parts.join('_'))
  }
  if (method === 'PATCH') {
    const [head, id] = path.split('/')
    const name = head === 'launch' ? 'commercialization' : 'product-data'
    const data = await load<{ tasks?: Row[]; issues?: Row[]; systems?: Row[] }>(name)
    const row = (data.tasks ?? data.issues ?? []).find((r) => String(r.task_id ?? r.issue_id) === id)!
    Object.assign(row, body)
    memory.set(name, data)
    return { task: row, issue: row, systems: data.systems } as T
  }
  if (path === 'assistant/sql')
    throw new Error('The SQL console needs the full version with PostgreSQL. See the repository.')
  const answers = await load<Record<string, T>>('answers')
  const question = (body as { question: string }).question.trim().toLowerCase()
  const found = Object.entries(answers).find(([q]) => q.toLowerCase() === question)
  return found
    ? found[1]
    : ({
        question,
        answered: false,
        message:
          'The online demo holds recorded answers to the suggested questions. The full version answers free questions from the database.',
      } as T)
}
