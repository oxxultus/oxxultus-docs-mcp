import init, { HwpDocument } from '@rhwp/core'

let ready

// rhwp starts decoding embedded images during synchronous paint. Keep the
// interception confined to that call, then repaint once its cache is ready.
function paint(doc, index, canvas, scale) {
  const NativeImage = globalThis.Image
  const images = []
  globalThis.Image = class extends NativeImage {
    set src(uri) {
      if (!uri.startsWith('data:image/')) throw Error('외부 이미지는 지원하지 않습니다.')
      super.src = uri
      images.push(this)
    }
    get src() {
      return super.src
    }
  }
  try {
    doc.renderPageToCanvas(index, canvas, scale)
  } finally {
    globalThis.Image = NativeImage
  }
  return images
}

function unique(map, key, value) {
  map.set(key, map.has(key) ? null : value)
}

// Inspection numbers XML paragraphs independently of rhwp (e.g. table
// anchors). Use model positions only to assemble runs, never to invent IDs.
function textIndex(doc, count) {
  const paragraphs = new Map()
  for (let page = 0; page < count; page++) {
    const { runs } = JSON.parse(doc.getPageTextLayout(page))
    for (const run of runs) {
      const { secIdx, paraIdx, parentParaIdx, cellPath, charStart, text, x, y, w, h } = run
      if (!text || !Number.isInteger(secIdx) || !Number.isInteger(paraIdx)) continue
      const cell = !!cellPath?.length
      if (cell !== (parentParaIdx != null)) continue
      const position = JSON.stringify([secIdx, parentParaIdx, cellPath, paraIdx])
      if (!paragraphs.has(position)) {
        paragraphs.set(position, { section: secIdx + 1, cell, fragments: [] })
      }
      paragraphs.get(position).fragments.push({
        page,
        charStart,
        text,
        x,
        y,
        w,
        h,
        replaced: run.displayText != null && run.displayText !== text,
      })
    }
  }
  const index = new Map()
  for (const { section, cell, fragments } of paragraphs.values()) {
    fragments.sort((a, b) => a.charStart - b.charStart)
    let text = ''
    let offset = 0
    let valid = true
    const lines = []
    for (const part of fragments) {
      const { page, charStart, x, y, w, h } = part
      if (
        part.replaced ||
        charStart !== offset ||
        ![x, y, w, h].every(Number.isFinite) ||
        w <= 0 ||
        h <= 0
      )
        valid = false
      offset += Array.from(part.text).length
      text += part.text
      const last = lines.at(-1)
      if (
        last &&
        last.page === page &&
        Math.abs(y - last.y) < 1 &&
        x >= last.x &&
        x <= last.x + last.w + h
      ) {
        last.w = Math.max(last.w, x + w - last.x)
        last.h = Math.max(last.h, y + h - last.y)
      } else {
        lines.push({ page, x, y, w, h })
      }
    }
    unique(index, JSON.stringify([section, cell, text]), valid ? lines : null)
  }
  return index
}

function targetsFor(layout, items, index, width, height) {
  const matches = new Map()
  const ids = new Set()
  const repeated = new Set()
  for (const { id, text } of items) {
    if (ids.has(id)) repeated.add(id)
    ids.add(id)
    const match = /^section([1-9]\d*)(\/table[1-9]\d*\/R[1-9]\d*C[1-9]\d*)?\/p[1-9]\d*$/.exec(id)
    if (!match || typeof text !== 'string' || !text.trim()) continue
    unique(matches, JSON.stringify([Number(match[1]), !!match[2], text]), { id, text })
  }
  const targets = []
  for (const [key, item] of matches) {
    if (!item || repeated.has(item.id)) continue
    for (const { page, x, y, w, h } of layout.get(key) || []) {
      if (page === index && x >= 0 && y >= 0 && x + w <= width && y + h <= height) {
        targets.push({ ...item, x, y, w, h })
      }
    }
  }
  return targets
}

export async function open(bytes, kind) {
  if (kind !== 'hwp' && kind !== 'hwpx') throw Error('지원하지 않는 한글 문서입니다.')
  ready ??= init({ module_or_path: new URL('rhwp_bg.wasm', document.baseURI) }).catch((error) => {
    ready = undefined
    throw error
  })
  await ready
  let doc = new HwpDocument(bytes)
  let layout
  let count
  try {
    count = doc.pageCount()
    if (count < 1 || count > 150) throw Error('한글 문서 최대 150쪽')
  } catch (error) {
    doc.free()
    throw error
  }
  return {
    count,
    async page(index, items = []) {
      if (!doc || !Number.isInteger(index) || index < 0 || index >= count) {
        throw RangeError('한글 문서 페이지를 열 수 없습니다.')
      }
      const { width, height } = JSON.parse(doc.getPageInfo(index))
      if (!(width > 0 && height > 0 && Number.isFinite(width + height))) {
        throw Error('잘못된 한글 문서 용지 크기입니다.')
      }
      const element = document.createElement('canvas')
      const scale = Math.min(2, 2400 / width, 3200 / height)
      const images = paint(doc, index, element, scale)
      if (images.length) {
        await Promise.allSettled(images.map((image) => image.decode()))
        if (!doc) throw Error('문서가 닫혔습니다.')
        paint(doc, index, element, scale)
      }
      let targets = []
      if (items.length) {
        try {
          layout ??= textIndex(doc, count)
        } catch {
          // Unsupported text geometry must not prevent read-only viewing.
          layout = new Map()
        }
        targets = targetsFor(layout, items, index, width, height)
      }
      return { element, width, height, targets }
    },
    close() {
      doc?.free()
      doc = null
      layout = null
    },
  }
}
