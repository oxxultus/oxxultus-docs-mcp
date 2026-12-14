import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { createWorker } from 'tesseract.js'
const [, , image, width, height] = process.argv
const langPath = fileURLToPath(new URL('../runtime/ocr', import.meta.url))
const worker = await createWorker(['kor', 'eng'], 1, { langPath, cacheMethod: 'none' })
try {
  const { data } = await worker.recognize(readFileSync(image), {}, { blocks: true })
  const lines = (data.blocks || []).flatMap((b) => b.paragraphs.flatMap((p) => p.lines))
  const result = lines.map(({ text, confidence, bbox: { x0, y0, x1, y1 } }) => ({
    text: text.trim(),
    confidence: confidence / 100,
    box: [x0 / width, y0 / height, x1 / width, y1 / height],
  }))
  process.stdout.write(JSON.stringify(result))
} finally {
  await worker.terminate()
}
