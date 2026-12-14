import { XlsxWorkbook } from '@silurus/ooxml/xlsx'
import { office } from '../../core/browser-office.mjs'

// Split sparse sheets without allocating a grid up to the last used cell.
function regions(sheet) {
  const tiles = new Map()
  for (const row of sheet.rows) {
    if (row.hidden) continue
    for (const cell of row.cells) {
      if (sheet.colHidden?.[cell.col]) continue
      const top = 1 + 28 * Math.floor((row.index - 1) / 28)
      const left = 1 + 10 * Math.floor((cell.col - 1) / 10)
      const key = top + ':' + left
      if (!tiles.has(key)) tiles.set(key, { row: top, col: left, rows: 28, cols: 10 })
    }
  }
  if (!tiles.size) return [{ row: 1, col: 1, rows: 28, cols: 10 }]
  return [...tiles.values()].sort((a, b) => a.row - b.row || a.col - b.col)
}

function size(sheet, region) {
  let width = 80,
    height = 40
  for (let c = region.col; c < region.col + region.cols; c++) {
    const chars =
      sheet.colWidths[c] ?? sheet.colWidthRanges?.find((r) => r.min <= c && c <= r.max)?.width
    width += Math.ceil((chars ?? sheet.defaultColWidth) * 9 + 6)
  }
  for (let r = region.row; r < region.row + region.rows; r++)
    height += Math.ceil(((sheet.rowHeights[r] ?? sheet.defaultRowHeight) * 4) / 3)
  return { width: Math.min(4096, Math.max(800, width)), height: Math.min(4096, Math.max(600, height)) }
}

export async function open(bytes, kind) {
  return office(XlsxWorkbook, bytes, kind, async (book) => {
    const pages = []
    for (let i = 0; i < book.sheetCount; i++) {
      if (book.isHidden(i)) continue
      const sheet = await book.getWorksheet(i)
      if (sheet.isChartSheet || sheet.isDialogSheet) continue
      for (const region of regions(sheet))
        pages.push({ sheet, region, name: book.sheetNames[i].normalize('NFC'), i })
    }
    if (!pages.length) throw Error('No visible worksheet')
    return {
      count: pages.length,
      async render(index, canvas, records, hit) {
        const { sheet, region, name, i } = pages[index]
        const rows = new Map(
          sheet.rows
            .filter((r) => r.index >= region.row && r.index < region.row + region.rows)
            .map((r) => [r.index, r]),
        )
        await book.renderViewport(canvas, i, region, {
          ...size(sheet, region),
          dpr: 1,
          freezeRows: 0,
          freezeCols: 0,
          onTextRun(run) {
            const id = name + '!' + run.cellRef
            const cell = rows.get(run.row)?.cells.find((c) => c.col === run.col)
            // Check both model and original inspection value. Shared formulas
            // can have empty formula bodies even when cached values are present.
            if (!cell || cell.formula != null || records.get(id)?.startsWith('=')) return
            hit(id, run.text, run.x, run.y, run.width, run.height)
          },
        })
      },
    }
  })
}
