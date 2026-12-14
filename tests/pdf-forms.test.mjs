import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { python } from '../platform.mjs'
import { client } from './client.mjs'

test('local form overlays, signature consent, required values and CSV copies', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'pdf-forms-'))
  t.after(() => rm(dir, { recursive: true, force: true }))
  const file = (name) => join(dir, name)
  const runPython = (script) =>
    execFileSync(python, ['-I', '-B', '-c', 'import sys, os\nos.chdir(sys.argv[1])\n' + script, dir])
  runPython(`
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from pypdf import PdfWriter
c = Canvas('input.pdf', pagesize=(400,500))
c.drawString(30,460,'Signature')
c.rect(100,450,120,25)
c.acroForm.textfield(name='city', x=20, y=200, width=120, height=25, fieldFlags='required')
c.acroForm.textfield(name='formula', x=20, y=150, width=120, height=25, value='=1+2')
c.showPage()
c.save()
w = PdfWriter(clone_from='input.pdf')
w.pages[0].rotate(90)
w.write('rotated.pdf')
from pypdf.generic import ArrayObject, NameObject, NumberObject
w.root_object[NameObject('/ByteRange')] = ArrayObject([NumberObject(0), NumberObject(1)])
w.write('signature-marker.pdf')
Image.new('RGBA', (60,20), 'navy').save('mark.png')
`)
  const { c, call } = await client()
  t.after(() => c.close())
  const run = async (name, args) => (await call(name, args)).structuredContent
  const path = file('input.pdf')
  const original = await readFile(path)
  const position = { page: 1, box: [0.2, 0.25, 0.6, 0.35] }
  assert.deepEqual((await run('validate_required_fields', { path })).missing, ['city'])
  assert.ok((await run('detect_signature_zones', { path })).boxes.some((b) => b.source === 'rectangle'))
  const blocked = { path: file('signature-marker.pdf'), output: file('blocked.pdf'), ...position }
  assert.equal((await c.callTool({ name: 'apply_checkmark', arguments: blocked })).isError, true)
  await assert.rejects(readFile(blocked.output), { code: 'ENOENT' })
  const flat = { path: file('rotated.pdf'), output: file('flat.pdf') }
  await run('fill_flat_form', {
    ...flat,
    entries: [
      { ...position, text: '서울 Seoul' },
      { page: 1, box: [0.6, 0.5, 0.65, 0.55], checkmark: true },
    ],
  })
  const signature = { path, output: file('visual.pdf'), ...position, signature_path: file('mark.png') }
  assert.equal((await c.callTool({ name: 'apply_signature', arguments: signature })).isError, true)
  await run('apply_signature', { ...signature, confirmed: true })
  await run('prepare_signing_packet', {
    path: flat.output,
    output: file('packet.pdf'),
    fields: [{ ...position, name: 'Signer' }],
  })
  const zones = await run('detect_form_boxes', { path: file('packet.pdf') })
  assert.deepEqual(zones.boxes.find((b) => b.name === 'Signer').box, position.box)
  await run('extract_to_csv', { path, output: file('export.csv') })
  assert.match(await readFile(file('export.csv'), 'utf8'), /'=1\+2/)
  await writeFile(file('rows.csv'), 'city\nSeoul\nBusan\n')
  await run('bulk_fill_from_csv', { path, csv_path: file('rows.csv'), output: file('copies.zip') })
  runPython(`
from io import BytesIO
from zipfile import ZipFile
import pypdfium2 as pdf
from pypdf import PdfReader
with pdf.PdfDocument('flat.pdf') as doc:
    page = doc[0]
    assert '서울 Seoul' in page.get_textpage().get_text_range()
    assert page.render(scale=1).to_pil().crop((100,100,300,140)).convert('L').getextrema()[0] < 80
field = PdfReader('packet.pdf').get_fields()['Signer']
assert field['/FT'] == '/Sig' and '/V' not in field
with ZipFile('copies.zip') as archive:
    assert [PdfReader(BytesIO(archive.read(n))).get_fields()['city']['/V'] for n in archive.namelist()] == ['Seoul','Busan']
`)
  assert.deepEqual(await readFile(path), original)
})
