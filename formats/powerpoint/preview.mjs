import { openPptxPresentation } from '@silurus/ooxml/node'
import { canvas, factory } from '../../core/canvas.mjs'

export async function* render(data, limit) {
  const deck = await openPptxPresentation(data)
  try {
    if (deck.slideCount > limit) throw Error('Too many slides')
    const scale = 1600 / Math.max(deck.slideWidth, deck.slideHeight)
    const width = Math.round(deck.slideWidth * scale)
    for await (const slide of deck.slides()) {
      const output = canvas(width, deck.slideHeight * scale)
      await deck.renderSlide(output, slide, { width, dpr: 1, factory })
      yield output
    }
  } finally {
    await deck.close()
  }
}
