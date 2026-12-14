import { openDocxDocument } from '@silurus/ooxml/node'
import { factory } from '../../core/canvas.mjs'

export async function* render(data, limit) {
  const doc = await openDocxDocument(data, { factory })
  try {
    if (doc.pageCount > limit) throw Error('Too many pages')
    for (let i = 0; i < doc.pageCount; i++) {
      const { widthPt, heightPt } = doc.pageSize(i)
      const width = Math.round(Math.min(1280, (1760 * widthPt) / heightPt))
      if (!Number.isFinite(width) || width < 1) throw Error('Invalid page geometry')
      yield await doc.renderPage(i, { width, dpr: 1 })
    }
  } finally {
    await doc.close()
  }
}
