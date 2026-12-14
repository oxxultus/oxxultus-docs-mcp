import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { client } from './client.mjs'

test('form discovery, protected fills and reusable edge styles across four formats', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'docs-forms-'))
  const { c, call } = await client()
  t.after(async () => {
    await c.close()
    await rm(dir, { recursive: true, force: true })
  })
  const run = async (name, args) => (await call(name, args)).structuredContent
  const reject = async (args) =>
    assert.equal((await c.callTool({ name: 'fill_template', arguments: args })).isError, true)
  for (const ext of ['xlsx', 'docx', 'pptx', 'hwpx']) {
    const path = join(dir, 'template.' + ext)
    const output = join(dir, 'result.' + ext)
    const data = [
      ['성명：', ''],
      ['{{소속}}', ''],
      ['비고', ''],
      ['비고', ''],
    ]
    await run('create_document', { title: '양식', output: path, data })
    const original = await readFile(path)
    const { items, sha256 } = await run('parse_form', { path })
    const label = items.find((v) => v.key === '성명')
    assert(label.writable)
    assert.equal(items.filter((v) => v.key === '비고' && !v.unique).length, 2)
    assert.equal(items.find((v) => v.kind === 'placeholder').key, '소속')
    const anchor = label.id.replace('B1', 'B4').replace('R1C2', 'R4C2')
    const table = {
      anchor,
      data: [
        [1, 2],
        [3, 4],
      ],
      grow: true,
    }
    const args = {
      path,
      output,
      source_sha256: sha256,
      fields: { 소속: '서울' },
      labels: { 성명: '예시' },
      table,
    }
    await reject({ ...args, source_sha256: '0'.repeat(64) })
    await reject({ ...args, labels: { 비고: '중복' } })
    if (ext !== 'xlsx') await reject({ ...args, table: { ...table, grow: false } })
    await run('fill_template', args)
    const result = (await run('inspect_document', { path: output })).items
    assert.equal(result.find((v) => v.id === label.id).text, '예시')
    assert.equal(result.find((v) => v.id.endsWith(ext === 'xlsx' ? '!C5' : 'R5C3/p1')).text, '4')
    assert(result.some((v) => v.text === '서울'))
    const blank = join(dir, 'blank.' + ext)
    await reject({ path: output, output: blank, labels: { 성명: '보존' } })
    await run('expand_table', { path, output: blank, anchor, rows: 2, columns: 2 })
    const empty = (await run('inspect_document', { path: blank })).items
    assert.equal(empty.find((v) => v.id.endsWith(ext === 'xlsx' ? '!C5' : 'R5C3/p1')).text, '')
    assert.deepEqual(await readFile(path), original)
  }
})
