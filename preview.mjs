import { randomBytes } from 'node:crypto'
import { isLocalPath } from './platform.mjs'
import { basename } from 'node:path'
import { editKey,registerView } from './preview/live.mjs'
import { open } from './preview/preview.mjs'

export const widget = 'ui://oxxultus-docs/preview-v1.html'
export const mime = 'text/html;profile=mcp-app'
export const skillUri = 'docs://oxxultus/skills/t3-document-preview/SKILL.md'
const sessions = new Map()
const ttl = 20 * 60_000
const text = (message) => ({ content: [{ type: 'text', text: message }] })
const invalid = () => {
  throw Error('미리보기 세션이 없거나 만료되었습니다. 문서를 다시 열어 주세요.')
}
const readonly = { readOnlyHint: true, destructiveHint: false, openWorldHint: false }
export function previewTools(t3) {
  return [
    {
      name: 'open_document_preview',
      title: 'Oxxultus 문서 미리보기',
      description:
        (t3
          ? 'In T3 open immediately unless opted out. For new DOCX/PPTX/XLSX/HWPX use editable=true, then stream_document_text phase=draft before composing and append as you write. '
          : 'Start a requested preview before the first write. ') +
        'Follow saved DOCX, XLSX, PPTX, HWPX, HWP or PDF working files. For T3 call preview_status first, use surface=t3 and pass target privately to preview_open. For MCP Apps (ChatGPT Desktop or Claude) use surface=app.',
      annotations: readonly,
      inputSchema: {
        type: 'object',
        additionalProperties: false,
        required: ['files'],
        properties: {
          files: {
            type: 'array',
            items: { type: 'string' },
            minItems: 1,
            maxItems: 8,
            description: 'Absolute local document paths. The parent folder must exist.',
          },
          page: { type: 'integer', minimum: 1 },
          surface: { type: 'string', enum: ['app', 't3'] },
          editable: {type:'boolean',description:'Allow pre-save drafts for new outputs and sidebar editing of this MCP session’s own copies. Existing originals stay read-only.'},
        },
      },
      ...(!t3 && {
        _meta: {
          ui: { resourceUri: widget, visibility: ['model'] },
          'openai/outputTemplate': widget,
          'openai/ui': { entrypoints: [{ type: 'thread' }] },
        },
      }),
    },
    {
      name: 'preview_data',
      title: '열린 미리보기 갱신',
      description:
        'Read the state or a rendered page of this viewer, or end its ephemeral session. Never accepts paths or URLs.',
      inputSchema: {
        type: 'object',
        additionalProperties: false,
        required: ['session', 'key'],
        properties: {
          session: { type: 'string', pattern: '^[0-9a-f]{48}$' },
          selection: { type: ['object', 'null'] },
          key: { type: 'string', pattern: '^(state|select|close|page/[0-7]/[0-9]{1,3}/[0-9a-f]{20})$' },
        },
      },
      annotations: { destructiveHint: false, openWorldHint: false },
      _meta: { ui: { visibility: ['app'] }, 'openai/widgetAccessible': true },
    },
  ]
}
export async function startPreview(args, t3) {
  const { files, page = 1, surface = t3 ? 't3' : 'app' } = args
  if (
    !['app', 't3'].includes(surface) ||
    !Number.isSafeInteger(page) ||
    page < 1 ||
    !Array.isArray(files) ||
    !files.length ||
    files.length > 8 ||
    !files.every((p) => isLocalPath(p))
  )
    throw Error('문서 경로와 시작 쪽을 확인하세요.')
  const secret=editKey(files, surface==='t3' && args.editable===true)
  const target = await open({ files, page, live: surface === 't3', secret })
  const session = randomBytes(24).toString('hex')
  const view_id = randomBytes(8).toString('hex')
  sessions.set(session, {
    view_id,
    files,
    url: 'http://127.0.0.1:' + target.port + target.path,
    last: Date.now(),
  })
  await registerView(sessions.get(session),secret)
  if (surface === 't3') return text(JSON.stringify({ target, view_id }))
  const names = files.map((p) => basename(p))
  return {
    ...text(names.join(', ') + ' — 저장 후 갱신되는 미리보기가 준비됐습니다.'),
    structuredContent: { files: names, page, view_id },
    _meta: { previewSession: session },
  }
}
setInterval(() => {
  for (const [id, s] of sessions) if (Date.now() - s.last > ttl) sessions.delete(id)
}, 60000).unref()
export async function readPreview({ session, key, selection }) {
  const s = sessions.get(session)
  if (!s || Date.now() - s.last > ttl) invalid()
  if (typeof key !== 'string' || !/^(?:state|select|close|page\/[0-7]\/\d{1,3}\/[0-9a-f]{20})$/.test(key))
    throw Error('잘못된 미리보기 요청입니다.')
  const r = await fetch(s.url + key, {
    signal: AbortSignal.timeout(9000),
    redirect: 'error',
    ...(key === 'select'
      ? { method: 'POST', headers: { 'X-Preview': 'select' }, body: JSON.stringify(selection ?? null) }
      : key === 'close'
        ? { method: 'POST', headers: { 'X-Preview': 'stop' } }
        : {}),
  })
  if (!r.ok) throw Error('해당 페이지를 다시 불러와야 합니다.')
  if (key === 'state') s.last = Date.now()
  if (key === 'close') sessions.delete(session)
  if (key === 'state' || key === 'close' || key === 'select')
    return { content: [], _meta: { data: await r.text() } }
  const mime = r.headers.get('content-type')?.split(';')[0]
  if (mime !== 'image/png') throw Error('지원하지 않는 형식입니다.')
  const data = Buffer.from(await r.arrayBuffer()).toString('base64')
  return { content: [], _meta: { mime, data } }
}

export async function getSelection({ view_id }) {
  const matching = [...sessions.values()].filter((s) => !view_id || s.view_id === view_id)
  if (matching.length !== 1) throw Error('미리보기를 하나 지정하세요. view_id가 필요합니다.')
  const s = matching[0]
  const r = await fetch(s.url + 'selection', { signal: AbortSignal.timeout(6000), redirect: 'error' })
  if (!r.ok) invalid()
  const { file, page, box, image, candidates, source_sha256, target } = await r.json()
  if (target) {
    const selected = { path: s.files[file], page, source_sha256, target }
    return { ...text(JSON.stringify(selected)), structuredContent: selected }
  }
  if (!image) throw Error('선택 영역이 없거나 문서가 변경됐습니다. 새 영역을 선택하세요.')
  return {
    content: [
      {
        type: 'text',
        text: JSON.stringify({ path: s.files[file], page, box, source_sha256, candidates }),
      },
      { type: 'image', mimeType: 'image/png', data: image },
    ],
  }
}
