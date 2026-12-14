export async function office(Engine, bytes, kind, prepare) {
  const source =
    bytes.byteOffset || bytes.byteLength !== bytes.buffer.byteLength ? new Uint8Array(bytes) : bytes
  const engine = await Engine.load(source.buffer, {
    mode: 'main',
    ...(kind === 'xlsx' ? { xlsxWorksheetLimits: { maxRows: 200000, maxCells: 200000 } } : {}),
    wasmUrl: new URL(kind + '_parser_bg.wasm', document.baseURI),
  })
  try {
    await engine.waitUntilLayoutComplete?.()
    const { count, render } = await prepare(engine)
    return {
      count,
      async page(index, items = []) {
        if (!Number.isInteger(index) || index < 0 || index >= count) throw RangeError('Invalid page')
        const element = document.createElement('canvas')
        const records = new Map(items.map(({ id, text }) => [id, text]))
        const targets = []
        function hit(id, text, x, y, w, h) {
          if (!text || records.get(id) !== text) return
          const right = Math.min(element.width, x + w)
          const bottom = Math.min(element.height, y + h)
          x = Math.max(0, x)
          y = Math.max(0, y)
          if (right > x && bottom > y) targets.push({ id, text, x, y, w: right - x, h: bottom - y })
        }
        await render(index, element, records, hit)
        // Scale the bitmap and the hit layer together when the panel resizes.
        element.style.removeProperty('width')
        element.style.removeProperty('height')
        return { element, width: element.width, height: element.height, targets }
      },
      close: () => engine.destroy(),
    }
  } catch (error) {
    engine.destroy()
    throw error
  }
}

// Preserve run order, including spaces split off by the layout engine.
export function addRun(groups, key, { text, w, h }, x, y) {
  if (!key || !text) return
  const box = groups.get(key) ?? { text: '', x, y, right: x, bottom: y }
  box.text += text
  box.x = Math.min(box.x, x)
  box.y = Math.min(box.y, y)
  box.right = Math.max(box.right, x + w)
  box.bottom = Math.max(box.bottom, y + h)
  groups.set(key, box)
}
