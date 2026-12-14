import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtemp, rm, readFile, access } from 'node:fs/promises'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { client } from './client.mjs'
import { execFileSync } from 'node:child_process'
import { python } from '../platform.mjs'

test('inspect, clone, reorder, align, fit, mask and safely delete presentation objects', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'docs-structure-'))
  const file = (name) => join(dir, name)
  const { c, call } = await client()
  t.after(async () => {
    await c.close()
    await rm(dir, { recursive: true, force: true })
  })
  const run = async (name, args) => (await call(name, args)).structuredContent
  const fail = async (name, args) => assert((await c.callTool({ name, arguments: args })).isError)
  const path = file('원본.pptx')
  const r = await run('create_document', {
    output: path,
    title: '양식',
    sections: [
      { heading: '첫째', paragraphs: ['demo@example.org'] },
      {
        heading: '둘째',
        data: [
          ['장비', '개수'],
          ['장비 A', 1],
        ],
      },
    ],
  })
  const initial = await run('inspect_slides', { path })
  assert.equal(initial.count, 2)
  assert.equal(initial.sha256, r.sha256)
  assert.equal((await run('detect_format', { path })).format, 'pptx')
  const annotated = file('발표.pptx')
  execFileSync(python, [
    '-I',
    '-B',
    '-c',
    `
import sys
from pptx import Presentation
deck = Presentation(sys.argv[1])
deck.slides[0].notes_slide.notes_text_frame.text = "발표 메모"
deck.slide_master.shapes[0].text = "공통 제목"
deck.slide_layouts[0].shapes[0].text = "양식 제목"
deck.save(sys.argv[2])
`,
    path,
    annotated,
  ])
  assert.equal((await run('inspect_document', { path: annotated, query: '발표 메모' })).total, 0)
  const shared = (await run('inspect_document', { path: annotated, query: 'ppt/', limit: 500 })).items
  const changes = ['발표 메모', '공통 제목', '양식 제목'].map((before) => ({
    id: shared.find((item) => item.text === before).id,
    before,
    value: '수정 ' + before,
  }))
  const update = { path: annotated, output: file('수정.pptx') }
  await fail('edit_document', { ...update, changes: [{ id: changes[0].id, value: '누락' }] })
  await fail('edit_document', { ...update, changes: [{ ...changes[1], before: '다른 제목' }] })
  await run('edit_document', { ...update, changes })
  for (const { id, value } of changes) {
    const result = await run('inspect_document', { path: update.output, query: id })
    assert.equal(result.items[0].text, value)
  }
  const original = await readFile(path)
  const input = { path, output: file('사본.pptx'), source_sha256: r.sha256 }
  await fail('edit_slides', { ...input, order: [2] })
  await fail('edit_slides', { ...input, order: [1, 2], source_sha256: '0'.repeat(64) })
  await assert.rejects(access(input.output))
  const copy = await run('edit_slides', {
    ...input,
    order: [2, 1, 2],
    changes: [
      { op: 'add', kind: 'text', slide: 2, x: -15, y: 4, width: 44, height: 21, text: '새 상자' },
    ],
  })
  assert.equal(copy.slides, 3)
  const [id] = copy.affected
  const layout = await run('inspect_slides', { path: copy.path, slide: 2 })
  assert(layout.slides[0].issues.some((i) => i.id === id && i.issue === 'outside'))
  const work = {
    path: copy.path,
    output: copy.path,
    expected_sha256: copy.sha256,
    source_sha256: copy.sha256,
  }
  const corrected = await run('edit_slides', {
    ...work,
    changes: [
      { op: 'fit', id },
      { op: 'copy', id, align: 'right', text: '독립 복사본' },
    ],
  })
  assert.notEqual(corrected.affected[0], corrected.affected[1])
  await fail('edit_slides', { ...work, changes: [{ op: 'delete', id }] })
  const removed = await run('edit_slides', {
    path: copy.path,
    output: file('최종.pptx'),
    order: [1, 2],
    allow_delete: true,
    changes: [{ op: 'delete', id }],
  })
  assert.equal(removed.slides, 2)
  assert.equal((await run('inspect_document', { path: removed.path, query: '독립 복사본' })).total, 1)
  const masked = await run('mask_text', { path: removed.path, output: file('표시.pptx') })
  assert.equal(masked.masked, 1)
  assert(
    !(await run('parse_chunks', { path: masked.path })).items.some((it) => it.text.includes('demo@')),
  )
  const md = await run('export_markdown', { path: masked.path, output: file('review.md') })
  assert((await readFile(md.path, 'utf8')).includes('독립 복사본'))
  assert.deepEqual(original, await readFile(path))
  await run('render_page', { path: removed.path, page: 2 })
})
