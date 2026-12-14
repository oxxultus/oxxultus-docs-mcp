import init, { HwpDocument } from '@rhwp/core'
import { readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'
import { Resvg } from '@resvg/resvg-js'
await init({
  module_or_path: readFileSync(new URL('../../node_modules/@rhwp/core/rhwp_bg.wasm', import.meta.url)),
})
const [src, action, out] = process.argv.slice(2)
const doc = new HwpDocument(new Uint8Array(readFileSync(src)))
try {
  const n = doc.pageCount()
  if (n < 1 || n > 150) throw Error('한글 문서 최대 150쪽')
  if (action === 'convert') writeFileSync(out, doc.exportHwpx())
  else if (action === 'binary') writeFileSync(out, doc.exportHwp())
  else if (action === 'text')
    console.log(
      JSON.stringify(
        Array.from({ length: n }, (_, i) => {
          const v = doc.getPageText(i)
          try {
            return JSON.parse(v)
          } catch {
            return v
          }
        }),
      ),
    )
  else if (action === 'render') {
    const direct = await import('./canvas.mjs').catch(() => null)
    for (let i = 0; i < n; i++) {
      const file = join(out, 'page-' + String(i + 1).padStart(3, '0') + '.png')
      if (direct) {
        try {
          writeFileSync(file, await direct.drawPage(doc, i))
          continue
        } catch {
          // Fall back for unsupported drawing primitives or missing native bindings.
        }
      }
      const svg = doc.renderPageSvg(i)
      const image = new Resvg(svg, {
        fitTo: { mode: 'width', value: 1320 },
        background: 'white',
        font: {
          fontFiles: [
            fileURLToPath(new URL('../../runtime/fonts/NotoSansCJKkr-Regular.otf', import.meta.url)),
          ],
          defaultFontFamily: process.platform === 'win32' ? 'Noto Sans CJK KR' : 'Apple SD Gothic Neo',
          sansSerifFamily: process.platform === 'win32' ? 'Noto Sans CJK KR' : 'Apple SD Gothic Neo',
          serifFamily: process.platform === 'win32' ? 'Noto Sans CJK KR' : 'AppleMyungjo',
        },
      }).render()
      writeFileSync(file, image.asPng())
    }
  } else throw Error('Invalid operation')
} finally {
  doc.free()
}
