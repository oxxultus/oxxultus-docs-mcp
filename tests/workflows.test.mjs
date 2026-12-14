import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { python } from '../platform.mjs'
import { mkdtemp, rm, readFile } from 'node:fs/promises'
import { execFileSync } from 'node:child_process'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import assert from 'node:assert/strict'
import { client } from './client.mjs'

async function setup(t) {
  const dir = await mkdtemp(join(tmpdir(), 'docs-local-check-'))
  const { c, call } = await client()
  t.after(async () => {
    await c.close()
    await rm(dir, { recursive: true, force: true })
  })
  const run = async (name, args) => (await call(name, args)).structuredContent
  const fail = async (name, args) =>
    assert.equal((await c.callTool({ name, arguments: args })).isError, true)
  return { dir, c, call, run, fail, file: (n) => join(dir, n) }
}
test('self-contained template filling, typography and HWP roundtrip', async (t) => {
  const { file, c, run, fail } = await setup(t)
  const names = (await c.listTools()).tools.map((t) => t.name)
  assert.equal(names.length, new Set(names).size)
  for (const ext of ['xlsx', 'pptx', 'docx', 'hwpx']) {
    const title = '서버 목록',
      path = file('template.' + ext),
      output = file('filled.' + ext)
    await run('create_document', {
      title,
      output: path,
      data: [
        ['장비', '현장'],
        ['{{장비}}', '{{현장}} / {{현장}}'],
        ['', ''],
      ],
    })
    const original = await readFile(path)
    const anchor = (await run('inspect_document', { path })).items.find((t) =>
      t.id.endsWith(ext === 'xlsx' ? '!A3' : 'R3C1/p1'),
    ).id
    const args = {
      path,
      output,
      fields: { 장비: '서버', 현장: '대전' },
      table: { anchor, data: [['랙', 3]] },
    }
    await fail('fill_template', { ...args, fields: { 누락: '무효' } })
    const filled = await run('fill_template', args)
    assert.deepEqual(await readFile(path), original)
    assert.equal((await run('validate_document', { path: output })).unfilled_count, 0)
    assert.equal((await run('extract_tables', { path: output })).tables[0].rows[1][1], '대전 / 대전')
    assert.equal((await run('compare_documents', { path, other: output })).total, 4)
    const font = { bold: true, size: 13, color: '123456' }
    if (ext === 'hwpx') font.family = '돋움'
    if (ext === 'docx' || ext === 'hwpx') {
      await fail('format_targets', {
        path: output,
        output: file('invalid-font.' + ext),
        styles: [{ id: anchor, font: { family: ext === 'docx' ? '돋움' : '  ' } }],
      })
    }
    const styled = await run('format_targets', {
      path: output,
      source_sha256: filled.sha256,
      output: file('style.' + ext),
      styles: [{ id: anchor, font }],
    })
    assert.equal((await run('compare_documents', { path: output, other: styled.path })).total, 0)
    assert.equal((await run('validate_document', { path: styled.path })).unfilled_count, 0)
    if (ext === 'hwpx') {
      const readFont = async (phrase) =>
        (await run('inspect_hwpx_style', { path: styled.path, phrase })).character.font
      assert.equal(await readFont('랙'), '돋움')
      assert.notEqual(await readFont('장비'), '돋움')
    }
    assert((await run('render_page', { path: styled.path })).width > 200)
  }
  const old = await run('convert_hangul', { path: file('style.hwpx'), output: file('legacy.hwp') })
  const back = await run('convert_hangul', { path: old.path, output: file('roundtrip.hwpx') })
  assert((await run('inspect_document', { path: back.path, query: '대전' })).total > 0)
})
test('PDF metadata, form fields, rotations, ranges, local OCR and PNG output', async (t) => {
  const { dir, file, run, call, fail } = await setup(t)
  execFileSync(python, [
    '-I',
    '-B',
    '-c',
    `
import sys
from pathlib import Path
from reportlab.pdfgen import canvas
p=Path(sys.argv[1]);c=canvas.Canvas(str(p/'form.pdf'))
c.drawString(50,660,"Form A")
c.acroForm.textfield(name="section",x=40,y=520,width=200,height=35)
c.showPage()
c.drawString(40,680,'Second page')
c.showPage()
c.save()

`,
    dir,
  ])
  const path = file('form.pdf')
  const filled = await run('fill_pdf', { path, output: file('result.pdf'), fields: { section: 'BUSAN' } })
  assert.equal((await run('get_pdf_info', { path: filled.path })).fields[0].value, 'BUSAN')
  const workspace = file('source.extraction.json')
  const source = { path, workspace }
  await run('create_extraction_workspace', { path, output: workspace, fields: ['location', 'label'] })
  assert.equal((await run('inspect_extraction_state', source)).missing.length, 2)
  assert.match((await run('read_extraction_chunk', { ...source, page: 2 })).text, /Second page/)
  const one = { field: 'label', page: 2, quote: 'Second page', value: 'Second' }
  const first = await run('submit_extraction_proposal', {
    ...source,
    output: file('one.extraction.json'),
    proposal: one,
  })
  source.workspace = first.path
  assert.equal((await run('read_extraction_workspace', source)).submitted, 1)
  assert.equal((await run('verify_extraction_proposal', { ...source, field: 'label' })).verified, true)
  await fail('inspect_extraction_state', { ...source, path: filled.path })
  await fail('submit_extraction_proposal', {
    ...source,
    output: file('duplicate.extraction.json'),
    proposal: one,
  })
  const last = await run('submit_extraction_proposal', {
    ...source,
    output: first.path,
    expected_sha256: first.sha256,
    proposal: { ...one, field: 'location', value: 'missing' },
  })
  assert.equal((await run('verify_extraction_batch', source)).verified, false)
  const review = await run('review_extraction_workspace', source)
  assert.match(review.items[1].context, /Second page/)
  assert.notEqual(first.sha256, last.sha256)
  const profile = file('branch.profile.json')
  await run('save_profile', { path: filled.path, output: profile })
  assert.equal((await run('load_profile', { path: profile })).fields.section, 'BUSAN')
  assert.equal((await run('list_profiles', { path: dir })).total, 1)
  const f = await run('fill_with_profile', { path, profile, output: file('from-profile.pdf') })
  assert.equal((await run('read_pdf_fields', { path: f.path })).fields[0].value, 'BUSAN')
  assert.equal((await run('search_pdf_text', { path, query: 'second' })).matches[0].page, 2)
  assert.equal((await run('read_pdf_layout', { path, count: 1 })).pages[0].words[0].text, 'Form')
  assert.equal((await run('split_pdf', { path, interval: 1, output: file('pages.zip') })).files, 2)
  await fail('split_pdf', { path, groups: [[3]], output: file('invalid.zip') })
  assert.equal((await run('get_pdf_identity', { path: f.path })).sha256, f.sha256)
  const tagged = await run('set_pdf_metadata', {
    path,
    output: file('tag.pdf'),
    metadata: { title: '수량 검토' },
  })
  assert.equal((await run('inspect_pdf_accessibility', { path: tagged.path })).title, '수량 검토')
  assert.equal((await run('compare_pdfs', { path, other: tagged.path })).changes.length, 0)
  await fail('fill_pdf', { path, output: file('bad.pdf'), fields: { missing: 'no' } })
  const combined = await run('assemble_pdf', {
    output: file('book.pdf'),
    sources: [
      { path, pages: [2], rotate: 90 },
      { path, pages: [1, 2] },
    ],
    metadata: { title: 'Summary' },
  })
  assert.equal(combined.pages, 3)
  assert.match((await run('read_data', { path: combined.path })).pages[0], /Second page/)
  await fail('assemble_pdf', { output: file('err.pdf'), sources: [{ path, pages: [3] }] })
  const im = await call('render_page', { path: combined.path, page: 1, box: [0, 0, 0.5, 0.5] })
  assert.equal(im.content[1].mimeType, 'image/png')
  assert.match(
    (await run('ocr_page', { path: fileURLToPath(new URL('./ocr.png', import.meta.url)) })).text,
    /12345/,
  )
})
test('editable workbook and presentation charts, non-overwriting calculations and image embedding', async (t) => {
  const { file, run, call, fail } = await setup(t)
  const data = [
    ['지역', '수량'],
    ['서울', 14],
    ['부산', 12],
  ]
  const image = file('image.png')
  execFileSync(python, [
    '-I',
    '-B',
    '-c',
    'import sys;from PIL import Image;Image.new("RGB",(300,150),"#184058").save(sys.argv[1])',
    image,
  ])
  for (const ext of ['xlsx', 'pptx', 'docx', 'hwpx']) {
    const path = file('base.' + ext)
    await run('create_document', { output: path, title: '벤치마크', data })
    const inserted = await run('add_image', { path, output: file('media.' + ext), image, cell: 'D5' })
    await run('validate_document', { path: inserted.path })
    const names = JSON.parse(
      execFileSync(python, [
        '-I',
        '-B',
        '-c',
        'import json,sys,zipfile;print(json.dumps(zipfile.ZipFile(sys.argv[1]).namelist()))',
        inserted.path,
      ]),
    )
    assert(names.some((n) => /^(?:BinData\/|.*\/media\/)/.test(n)))
    if (ext === 'hwpx') {
      const preview = await call('render_page', { path: inserted.path, page: 1 })
      const pixels = execFileSync(
        python,
        [
          '-I',
          '-B',
          '-c',
          'import sys,io;from PIL import Image;im=Image.open(io.BytesIO(sys.stdin.buffer.read()));print(sum(n for n,c in im.convert("RGB").getcolors(im.width*im.height) if c==(24,64,88)))',
        ],
        { input: Buffer.from(preview.content[1].data, 'base64') },
      )
      assert(Number(pixels) > 5000, 'The embedded image must be visible on the first render')
    }
    if (ext === 'xlsx' || ext === 'pptx') {
      const r = await run('add_chart', {
        path,
        output: file('chart.' + ext),
        title: '장비',
        source: data,
        kind: 'column',
      })
      assert.equal(r.categories, 2)
      const members = JSON.parse(
        execFileSync(python, [
          '-I',
          '-B',
          '-c',
          'import json,sys,zipfile;print(json.dumps(zipfile.ZipFile(sys.argv[1]).namelist()))',
          r.path,
        ]),
      )
      assert(members.some((n) => /\/charts\/chart1.xml/.test(n)))
    }
  }
  const f = {
    path: file('base.xlsx'),
    output: file('sum.xlsx'),
    cell: 'B4',
    range: 'B2:B3',
    operation: 'SUM',
  }
  await fail('add_formula', { ...f, cell: 'B2' })
  await run('add_formula', f)
  assert.equal(
    (await run('read_data', { path: f.output, formulas: true, range: 'B4:B4' })).rows[0][0],
    '=SUM(B2:B3)',
  )
})
