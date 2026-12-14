import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync, existsSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { python } from '../platform.mjs'
import { client } from './client.mjs'

test('HWPX fields, protection, memo, stamp, style and Korean review', async (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'hangul-'))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  const file = (name) => join(dir, name)
  const script = (body) =>
    execFileSync(
      python,
      [
        '-B',
        '-c',
        `
import sys
from pathlib import Path
sys.path.insert(0, 'python')
from hwpx import HwpxDocument
from PIL import Image
root = Path(sys.argv[1])
${body}`,
        dir,
      ],
      { cwd: fileURLToPath(new URL('../', import.meta.url)) },
    )
  script(`
d = HwpxDocument.new()
d.add_paragraph('검토  문구 {{항목}} 몇일')
d.add_paragraph('서식').runs[-1].bold = True
d.fields.add('이름', prompt='이름 입력')
d.fields.add('잠금', editable=False)
d.fields.add('중복')
d.fields.add('중복')
table = d.add_table(1, 2)
table.cell(0, 0).field_name = '지역'
cell = table.cell(0, 1)
cell.field_name = '보호'
cell.protected = True
d.save(root / 'source.hwpx')
Image.new('RGBA', (20, 10), 'red').save(root / 'mark.png')
`)
  const { c, call } = await client()
  t.after(() => c.close())
  const run = async (name, args) => (await call(name, args)).structuredContent
  const reject = async (name, args) => {
    const output = file('blocked.hwpx')
    assert.ok((await c.callTool({ name, arguments: { ...args, output } })).isError)
    assert.equal(existsSync(output), false)
  }
  const path = file('source.hwpx')
  const phrase = '검토'
  const filled = file('filled.hwpx')
  const image = file('mark.png')
  assert.ok((await run('lint_hwpx', { path })).issues.some((i) => i.rule === 'spelling'))
  for (const key of ['보호', '잠금', '중복', '없음']) {
    await reject('fill_hwpx_fields', { path, fields: { 이름: '값', [key]: '거부' } })
  }
  await run('fill_hwpx_fields', { path, output: filled, fields: { 이름: '예시', 지역: '서울' } })
  const { fields } = await run('inspect_hwpx_fields', { path: filled })
  assert.deepEqual(
    fields.filter((f) => f.value).map((f) => f.value),
    ['예시', '서울'],
  )
  await reject('fill_hwpx_fields', { path: filled, fields: { 이름: '변경' } })
  const styled = file('styled.hwpx')
  await run('apply_hwpx_style', { path: filled, output: styled, phrase, reference: path, sample: '서식' })
  assert.equal((await run('inspect_hwpx_style', { path: styled, phrase })).character.bold, true)
  const pack = file('test.agency.json')
  await run('build_agency_pack', {
    agency: '예제기관',
    examples: [
      { path, styles: [{ role: '제목', phrase: '서식' }] },
      { path: styled, styles: [{ role: '강조', phrase }] },
    ],
    rules: ['접수일 표기'],
    output: pack,
  })
  const info = await run('agency_pack_info', { path: pack })
  assert.equal(info.documents, 2)
  assert(!JSON.stringify(info).includes('서울'))
  assert(!JSON.stringify(info).includes(dir))
  const guide = await run('writing_guide', { path: pack, role: '제목', document: filled })
  assert(guide.common_fields.includes('이름'))
  assert(!guide.empty_fields.includes('지역'))
  assert.equal(guide.styles[0].character.bold, true)
  const noted = file('noted.hwpx')
  await run('add_hwpx_memo', { path: styled, output: noted, phrase, text: '의견' })
  const stamp = { path: noted, phrase, image, width_mm: 12, x_mm: 10 }
  await reject('stamp_hwpx', stamp)
  await run('stamp_hwpx', { ...stamp, confirmed: true, output: file('stamped.hwpx') })
  script(`
d = HwpxDocument.open(root / 'stamped.hwpx')
assert d.notes.memos[0].paragraph is not None
pic = d.text.find('검토')[0].paragraph.pictures[0].element
assert pic.get('textWrap') == 'IN_FRONT_OF_TEXT'
pos = pic.find('{*}pos')
assert pos.get('treatAsChar') == '0' and pos.get('horzOffset') == '2835'
assert not HwpxDocument.open(root / 'source.hwpx').fields.all[0].filled
`)
})
