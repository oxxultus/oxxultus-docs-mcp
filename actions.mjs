import { execFile } from 'node:child_process'
import { python, workerEnv, pathKey } from './platform.mjs'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import { z } from 'zod'
import { baseTools, documentTools, analysisTools } from './core/tools.mjs'
import { koreanTools } from './formats/hangul/tools.mjs'
import { excelTools } from './formats/excel/tools.mjs'
import { powerpointTools } from './formats/powerpoint/tools.mjs'
import { pdfTools } from './formats/pdf/tools.mjs'
import { pdfFormsTools } from './formats/pdf/forms-tools.mjs'
import { tableTools } from './templates/tools.mjs'

import { common } from './core/schemas.mjs'
import { wordTools } from './formats/word/tools.mjs'
import { extractionTools } from './formats/pdf/extraction-tools.mjs'
const script = fileURLToPath(new URL('./document.py', import.meta.url))
const exec = promisify(execFile)
const definitions = Object.create(null)

for (const group of [
  baseTools,
  wordTools,
  extractionTools,
  documentTools,
  analysisTools,
  tableTools,
  koreanTools,
  excelTools,
  powerpointTools,
  pdfTools,
  pdfFormsTools,
]) {
  for (const [name, definition] of Object.entries(group(common))) {
    if (Object.hasOwn(definitions, name)) throw Error('Duplicate tool: ' + name)
    definitions[name] = definition
  }
}
const working = new Map()
export const actions = Object.entries(definitions).map(
  ([name, [description, schema, readOnly = false]]) => ({
    name,
    description,
    inputSchema: z.toJSONSchema(schema, { target: 'draft-7', io: 'input' }),
    annotations: { readOnlyHint: readOnly, destructiveHint: false, openWorldHint: false },
  }),
)
export async function invoke(name, args, signal) {
  if (!definitions[name]) throw Error('Unknown tool')
  const input = definitions[name][1].parse(args)
  if (name === 'create_document' && !!input.sections === !!input.data)
    throw Error('data 또는 sections 중 하나가 필요합니다.')
  if (input.expected_sha256 && working.get(pathKey(input.output)) !== input.expected_sha256)
    throw Error('이 세션의 최신 작업본만 덮어쓸 수 있습니다. 새 출력 경로를 사용하세요.')
  const proc = exec(python, ['-X', 'utf8', '-B', script, name], {
    timeout: 180000,
    signal,
    maxBuffer: 16 * 1024 * 1024,
    env: workerEnv(),
    windowsHide: true,
  })
  proc.child.stdin.on('error', () => {})
  proc.child.stdin.end(JSON.stringify(input))
  let r
  try {
    r = await proc
  } catch (e) {
    throw Error(e.stderr?.trim() || e.message)
  }
  const response = JSON.parse(r.stdout)
  if (response.png) {
    const { png, ...meta } = response
    return {
      content: [
        { type: 'text', text: JSON.stringify(meta) },
        { type: 'image', mimeType: 'image/png', data: png },
      ],
      structuredContent: meta,
    }
  }
  if (input.output) {
    working.set(pathKey(input.output), response.sha256)
    working.set(pathKey(response.path), response.sha256)
  }
  return { content: [{ type: 'text', text: JSON.stringify(response) }], structuredContent: response }
}
