import { openXlsxWorkbook } from '@silurus/ooxml/node'
import { canvas } from '../../core/canvas.mjs'

// A worksheet is not a print page. Tile the populated cells while print layout runs.
function valueOf(cell, strings) {
  const v = cell.value
  switch (v.type) {
    case 'number':
      return String(v.number)
    case 'bool':
      return v.bool ? 'TRUE' : 'FALSE'
    case 'error':
      return v.error
    case 'text':
      return v.text
    case 'shared': {
      const item = strings[v.si]
      return typeof item === 'string' ? item : (item?.text ?? item?.runs?.map((r) => r.text).join('') ?? '')
    }
    default:
      return cell.formula ? '=' + cell.formula : ''
  }
}

function label(column) {
  let s = ''
  while (column > 0) {
    column--
    s = String.fromCharCode(65 + (column % 26)) + s
    column = Math.floor(column / 26)
  }
  return s
}

function drawSheet(sheet, rows, cols, { styles, sharedStrings }) {
  const cellsByRow = rows.map((row) => new Map(row.cells.map((c) => [c.col, c])))
  const measure = canvas(1, 1).getContext('2d')
  measure.font = '14px "Malgun Gothic", "Noto Sans CJK KR", sans-serif'
  const widths = cols.map((no) => {
    let width = (sheet.colWidths[no] ?? sheet.defaultColWidth ?? 9) * 8 + 12
    for (const cells of cellsByRow) {
      const c = cells.get(no)
      if (!c) continue
      const text = valueOf(c, sharedStrings).slice(0, 64)
      width = Math.max(width, Math.min(320, measure.measureText(text).width + 20))
    }
    return Math.max(60, Math.min(400, Math.ceil(width)))
  })
  const heights = rows.map((row) =>
    Math.max(25, Math.min(94, Math.round(((row.height ?? sheet.defaultRowHeight ?? 15) * 4) / 3))),
  )
  const width = 48 + widths.reduce((a, b) => a + b, 0)
  const height = 58 + heights.reduce((a, b) => a + b, 0)
  const scale = Math.min(2, 1800 / Math.max(width, height))
  const page = canvas(width * scale, height * scale)
  const ctx = page.getContext('2d')
  ctx.scale(scale, scale)
  ctx.textBaseline = 'middle'
  const cell = (x, y, w, h, text, bg, fg, align = 'left', font = {}) => {
    ctx.fillStyle = bg
    ctx.fillRect(x, y, w, h)
    ctx.strokeStyle = '#d9e1e4'
    ctx.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1)
    if (!text) return
    ctx.save()
    ctx.beginPath()
    ctx.rect(x + 4, y, w - 8, h)
    ctx.clip()
    ctx.font =
      (font.bold ? 'bold ' : '') +
      Math.min(26, Math.max(11, ((font.size ?? 10) * 4) / 3)) +
      'px "Malgun Gothic", "Noto Sans CJK KR", sans-serif'
    ctx.fillStyle = fg
    ctx.textAlign = align
    let label = text.slice(0, 512).replace(/[\r\n]+/g, ' ')
    if (ctx.measureText(label).width > w - 14) {
      const chars = [...label]
      let low = 0,
        high = chars.length
      while (low < high) {
        const mid = Math.ceil((low + high) / 2)
        if (ctx.measureText(chars.slice(0, mid).join('') + '…').width <= w - 14) low = mid
        else high = mid - 1
      }
      label = chars.slice(0, low).join('') + '…'
    }
    ctx.fillText(label, x + (align === 'right' ? w - 7 : align === 'center' ? w / 2 : 7), y + h / 2)
    ctx.restore()
  }
  const head = (x, y, w, h, t) => cell(x, y, w, h, t, '#eef4f5', '#405668', 'center')
  cell(0, 0, width, 32, sheet.name, '#164d48', '#ffffff', 'left', { bold: true })
  head(0, 32, 48, 26, '')
  let x = 48,
    y = 58
  cols.forEach((no, i) => {
    head(x, 32, widths[i], 26, label(no))
    x += widths[i]
  })
  rows.forEach((row, j) => {
    const cells = cellsByRow[j]
    const h = heights[j]
    head(0, y, 48, h, String(row.index))
    x = 48
    cols.forEach((no, i) => {
      const c = cells.get(no),
        xf = styles.cellXfs[c?.styleIndex ?? 0] ?? {}
      const fill = styles.fills[xf.fillId],
        font = styles.fonts[xf.fontId] ?? {}
      const align = ['right', 'left', 'center'].includes(xf.alignH)
        ? xf.alignH
        : c?.value.type === 'number'
          ? 'right'
          : 'left'
      cell(
        x,
        y,
        widths[i],
        h,
        c ? valueOf(c, sharedStrings) : '',
        fill?.fgColor ?? '#ffffff',
        font.color ?? '#1b2e3e',
        align,
        font,
      )
      x += widths[i]
    })
    y += h
  })
  return page
}

export async function* render(data, limit) {
  const book = await openXlsxWorkbook(data, {
    xlsxWorksheetLimits: { maxRows: 200000, maxCells: 200000 },
  })
  try {
    let remaining = limit
    for (let index = 0; index < book.sheetCount; index++) {
      if (book.workbookIndex.workbook.sheets[index].visibility) continue
      const rows = []
      const used = new Set()
      let sheet
      for await (const part of book.worksheetRows(index)) {
        if (part.kind === 'finished') sheet = part.worksheet
        else
          for (const row of part.rows) {
            if (row.hidden || !row.cells.length) continue
            rows.push(row)
            for (const c of row.cells) used.add(c.col)
          }
      }
      if (!sheet || sheet.isChartSheet || sheet.isDialogSheet) throw Error('Requires print layout')
      const cols = [...used].sort((a, b) => a - b).filter((i) => !sheet.colHidden?.[i])
      if (!rows.length || !cols.length) continue
      for (let r = 0; r < rows.length; r += 28)
        for (let c = 0; c < cols.length; c += 9) {
          if (--remaining < 0) throw Error('Too many sheet regions')
          yield drawSheet(sheet, rows.slice(r, r + 28), cols.slice(c, c + 9), book.workbookIndex)
        }
    }
  } finally {
    await book.close()
  }
}
