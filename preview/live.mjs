import { randomBytes } from 'node:crypto'
import { realpathSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { z } from 'zod'
import { pathKey } from '../platform.mjs'

// Match Python's resolved parent even before the working file exists (/var → /private/var).
function canonical(file) {
  return pathKey(join(realpathSync.native(dirname(file)), basename(file)))
}

// The loopback URL can be shared with the sidebar. This key never goes to a browser.
const views = new Map()
const working = new Map()
const extension = /\.(?:docx|pptx|xlsx|hwpx)$/i
const digest = z.string().regex(/^[\da-f]{64}$/)
const step = z.strictObject({
  view_id: z.string().regex(/^[\da-f]{16}$/),
  file: z.number().int().min(0).max(7).default(0),
  phase: z.enum(['draft', 'create', 'start', 'append', 'commit', 'cancel']),
  id: z.string().min(1).max(2048).optional(),
  expected_sha256: digest.optional(),
  stream_id: z
    .string()
    .regex(/^[\da-f]{24}$/)
    .optional(),
  sequence: z.number().int().min(0).optional(),
  text: z.string().max(32767).optional(),
})
export const streamTool = {
  name: 'stream_document_text',
  description:
    'For a new T3 output, call draft immediately with a stage label in id and optional first text. Send append with each new chunk and optional updated stage, using returned stream_id and sequence. Use # title, ## heading, tab-separated table rows and newline-separated paragraphs. Only a temporary proof is rendered before saving. Use phase=create with the latest cursor to save a # title draft directly, or use create_document for custom structure. Cancel to discard. For existing working copies, stream replacement text. Start with view_id, target id from inspect_document and expected_sha256. Append incoming text chunks in order using returned stream_id and sequence. Commit once to save or cancel to discard. file is zero-based. Never replay completed text as simulated generation.',
  inputSchema: z.toJSONSchema(step, { target: 'draft-7', io: 'input' }),
  annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: false },
}
export function editKey(files, enabled) {
  return enabled && files.some((p) => extension.test(p)) ? randomBytes(32).toString('hex') : null
}
async function writer(view, data) {
  const r = await fetch(view.url + 'writer', {
    method: 'POST',
    redirect: 'error',
    signal: AbortSignal.timeout(30000),
    headers: { 'X-Doc-Writer': view.secret, 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!r.ok) throw Error('미리보기 연결을 확인하세요.')
  const result = await r.json()
  if (result.error) throw Error(result.error)
  return result
}
function channels(path) {
  const matches = []
  for (const [key, v] of views) {
    if (Date.now() - v.seen > 1200000) {
      views.delete(key)
      continue
    }
    v.paths.forEach((p, file) => {
      if (p === path) matches.push({ v, file })
    })
  }
  return matches
}
export async function registerView(view, secret) {
  if (!secret) return
  const v = { url: view.url, secret, paths: view.files.map((p) => canonical(p)), seen: Date.now() }
  views.set(view.view_id, v)
  for (const [file, p] of v.paths.entries()) {
    if (working.has(p) && extension.test(p))
      await writer(v, { phase: 'grant', file, sha: working.get(p) })
  }
}
export async function remember(path, sha, alias) {
  const p = canonical(path)
  working.set(p, sha)
  if (alias) working.set(canonical(alias), sha)
  if (!extension.test(p)) return
  // An expired pane cannot turn a successful file write into a failed tool call.
  await Promise.allSettled(
    channels(p).map(async ({ v, file }) => {
      await writer(v, { phase: 'grant', file, sha })
      v.seen = Date.now()
    }),
  )
}
export async function owns(path, sha) {
  const p = canonical(path)
  if (!working.has(p)) return false
  if (working.get(p) === sha) return true
  for (const { v, file } of channels(p)) {
    const state = await writer(v, { phase: 'version', file }).catch(() => null)
    if (state?.sha === sha) {
      working.set(p, sha)
      return true
    }
  }
  return false
}
export async function streamText(args) {
  const data = step.parse(args)
  const v = views.get(data.view_id)
  const path = v?.paths[data.file]
  const requiresFile = data.phase === 'start' || data.phase === 'commit'
  if (!path || !extension.test(path) || (requiresFile && !working.has(path)))
    throw Error('이 세션이 만든 편집 가능한 작업본을 먼저 여세요.')
  const result = await writer(v, data)
  v.seen = Date.now()
  if (data.phase === 'commit' || data.phase === 'create') await remember(path, result.sha256)
  return { content: [{ type: 'text', text: JSON.stringify(result) }], structuredContent: result }
}

const historyStep = z.strictObject({
  view_id: z.string().regex(/^[\da-f]{16}$/),
  file: z.number().int().min(0).max(7).default(0),
  phase: z.enum(['undo', 'redo']),
  expected_sha256: digest,
})
export const historyTool = {
  name: 'document_history',
  description:
    'Undo or redo one saved revision of a currently open T3 working copy. Use the latest inspect_document hash and zero-based file index. Never restores an original.',
  inputSchema: z.toJSONSchema(historyStep, { target: 'draft-7', io: 'input' }),
  annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
}
export async function history(args) {
  const { view_id, file, phase, expected_sha256: sha } = historyStep.parse(args)
  const v = views.get(view_id)
  const path = v?.paths[file]
  if (!path || !working.has(path)) throw Error('열린 작업본이 필요합니다.')
  const result = await writer(v, { file, phase, sha })
  working.set(path, result.sha256)
  v.seen = Date.now()
  return { content: [{ type: 'text', text: JSON.stringify(result) }], structuredContent: result }
}
