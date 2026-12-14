import { readFile, writeFile } from 'node:fs/promises'
import { build } from 'esbuild'
import { fileURLToPath } from 'node:url'
const read = (p) => readFile(new URL(p, import.meta.url), 'utf8')
const html = await read('./preview/index.html')
const css = await read('./preview/style.css')
const bundle = await build({
  entryPoints: [fileURLToPath(new URL('./widget.mjs', import.meta.url))],
  bundle: true,
  minify: true,
  target: 'es2022',
  format: 'iife',
  platform: 'browser',
  write: false,
  legalComments: 'inline',
})
const script = bundle.outputFiles[0].text.replace(/<\/script/gi, '<\\/script')
const page = html
  .replace(
    '<link rel="stylesheet" href="style.css">',
    () => '<style>' + css + '\nbody{height:640px}</style>',
  )
  .replace('<script defer src="workspace.js"></script>', '')
  .replace('<script defer src="editor.js"></script>', '')
  .replace('<script defer src="app.js"></script>', '')
  .replace('</body>', () => '<script>' + script + '</script></body>')
if (
  !page.includes('oxxDocumentBridge') ||
  page.includes('src="app.js"') ||
  page.includes('href="style.css"')
)
  throw Error('Invalid widget')
await writeFile(new URL('./widget.html', import.meta.url), page)

for (const format of ['hangul', 'word', 'powerpoint', 'excel']) {
  await build({
    entryPoints: [fileURLToPath(new URL('./formats/' + format + '/browser.mjs', import.meta.url))],
    outfile: fileURLToPath(new URL('./preview/dist/' + format + '.js', import.meta.url)),
    format: 'esm',
    platform: 'browser',
    target: 'es2022',
    bundle: true,
    minify: true,
    legalComments: 'inline',
  })
}
