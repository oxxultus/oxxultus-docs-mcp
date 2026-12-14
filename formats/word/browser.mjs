import { DocxDocument } from '@silurus/ooxml/docx'
import { addRun, office } from '../../core/browser-office.mjs'

// Story paths use zero-based block, row and cell indices. Inspection counts
// paragraphs separately in each cell and numbers tables in document order.
function bodyIds(body) {
  const ids = new Map()
  let tables = 0
  function visit(blocks, path, prefix) {
    let paragraphs = 0
    blocks.forEach((block, i) => {
      const key = [...path, i]
      if (block.type === 'paragraph') ids.set(key.join('/'), prefix + '/p' + ++paragraphs)
      if (block.type !== 'table') return
      const table = 'document/table' + ++tables
      block.rows.forEach((row, r) =>
        row.cells.forEach((cell, c) =>
          visit(cell.content, [...key, r, c], table + '/R' + (r + 1) + 'C' + (c + 1)),
        ),
      )
    })
  }
  visit(body, [], 'document')
  return ids
}

export async function open(bytes, kind) {
  return office(DocxDocument, bytes, kind, (doc) => {
    const ids = bodyIds(doc.document.body)
    return {
      count: doc.pageCount,
      async render(index, canvas, records, hit) {
        const groups = new Map()
        const { widthPt } = doc.pageSize(index)
        await doc.renderPage(canvas, index, {
          width: Math.round((widthPt * 4) / 3),
          dpr: 1,
          onTextRun(run) {
            if (run.source?.story !== 'body') return
            const id = ids.get(run.source.path.join('/'))
            if (records.has(id)) addRun(groups, id, run, run.x, run.y)
          },
        })
        for (const [id, b] of groups) hit(id, b.text, b.x, b.y, b.right - b.x, b.bottom - b.y)
      },
    }
  })
}
