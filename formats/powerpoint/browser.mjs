import { PptxPresentation } from '@silurus/ooxml/pptx'
import { addRun, office } from '../../core/browser-office.mjs'

// Match complete shapes or table cells. An isolated line can equal a different
// paragraph in the same shape, especially with wrapped text and repeated labels.
function paragraphs(records, slide) {
  const containers = new Map()
  for (const [id, text] of records) {
    if (!id.startsWith(slide) || !text) continue
    const match = /^(shape\d+|table\d+(\/R\d+C\d+))\/p(\d+)$/.exec(id.slice(slide.length))
    if (!match) continue
    const [, prefix, cell, number] = match
    if (!containers.has(prefix)) containers.set(prefix, { key: cell ?? prefix, items: [] })
    containers.get(prefix).items.push({ id, text, number: Number(number) })
  }
  const lookup = new Map()
  for (const { key, items } of containers.values()) {
    items.sort((a, b) => a.number - b.number)
    // Table shape IDs are unrelated to inspection table numbers.
    const token = key + ':' + items.map((item) => item.text).join('')
    lookup.set(token, lookup.has(token) ? null : items)
  }
  return lookup
}

export async function open(bytes, kind) {
  return office(PptxPresentation, bytes, kind, (deck) => ({
    count: deck.slideCount,
    async render(index, canvas, records, hit) {
      const lookup = paragraphs(records, 'slide' + (index + 1) + '/')
      const shapes = new Map()
      await deck.renderSlide(canvas, index, {
        width: Math.round(deck.slideWidth / 9525),
        dpr: 1,
        onTextRun(run) {
          if (
            run.origin !== 'slide' ||
            run.rotation ||
            run.textBodyRotation ||
            run.shapeFlipH ||
            run.shapeFlipV
          )
            return
          const cell = run.tableCell
          const key = cell ? '/R' + (cell.row + 1) + 'C' + (cell.column + 1) : 'shape' + run.shapeId
          const group = run.renderElementIndex + ':' + key
          if (!shapes.has(group)) shapes.set(group, { key, runs: [] })
          shapes.get(group).runs.push(run)
        },
      })
      const matches = new Map()
      for (const { key, runs } of shapes.values()) {
        const items = lookup.get(key + ':' + runs.map((run) => run.text).join(''))
        if (items) matches.set(items, matches.has(items) ? null : runs)
      }
      for (const [items, runs] of matches) {
        if (!runs) continue
        let cursor = 0
        const boxes = new Map()
        for (const { id, text } of items) {
          let length = 0
          while (length < text.length && cursor < runs.length) {
            const run = runs[cursor++]
            length += run.text.length
            addRun(boxes, id, run, run.shapeX + run.inShapeX, run.shapeY + run.inShapeY)
          }
          if (length !== text.length) break
          const b = boxes.get(id)
          hit(id, b.text, b.x, b.y, b.right - b.x, b.bottom - b.y)
        }
      }
    },
  }))
}
