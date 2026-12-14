import { readFileSync, writeFileSync } from 'node:fs'
import { extname, join } from 'node:path'
const [input, output] = process.argv.slice(2)
const formats = { '.docx': 'word', '.pptx': 'powerpoint', '.xlsx': 'excel' }
const suffix = extname(input).toLowerCase()
if (!Object.hasOwn(formats, suffix)) throw Error('Unsupported document')
const format = formats[suffix]
const { render } = await import('../formats/' + format + '/preview.mjs')
let index = 0,
  bytes = 0
for await (const page of render(readFileSync(input), 150)) {
  const png = page.toBuffer('image/png')
  bytes += png.length
  if (bytes > 200 * 1024 * 1024) throw Error('Preview size limit')
  writeFileSync(join(output, 'page-' + String(++index).padStart(3, '0') + '.png'), png)
}
if (!index) throw Error('No printable content')
