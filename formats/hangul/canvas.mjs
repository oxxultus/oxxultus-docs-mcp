import { Image } from '@napi-rs/canvas'
import { canvas } from '../../core/canvas.mjs'

// rhwp uses a scratch canvas to measure Korean glyphs.
globalThis.document = {
  createElement(tag) {
    if (tag !== 'canvas') throw Error('Unsupported rendering element')
    return canvas(1, 1)
  },
}

// rhwp starts image decoding synchronously but paints cached images on the next pass.
const embedded = []
globalThis.Image = class extends Image {
  set src(uri) {
    if (!uri.startsWith('data:image/')) throw Error('Only embedded images can be rendered')
    super.src = uri
    embedded.push(this)
  }
  get src() {
    return super.src
  }
}

export async function drawPage(doc, index) {
  const { width, height } = JSON.parse(doc.getPageInfo(index))
  const scale = Math.min(1320 / width, 2100 / height)
  const page = canvas(width * scale, height * scale)
  embedded.length = 0
  doc.renderPageToCanvas(index, page, scale)
  if (embedded.length) {
    await Promise.all(embedded.splice(0).map((image) => image.decode()))
    page.getContext('2d').clearRect(0, 0, page.width, page.height)
    doc.renderPageToCanvas(index, page, scale)
    if (embedded.length) throw Error('Unresolved embedded image')
  }
  return page.toBuffer('image/png')
}
