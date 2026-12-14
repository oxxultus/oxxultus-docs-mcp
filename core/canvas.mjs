// Each renderer runs in an isolated process. Document bytes never enter a web page.
import {
  createCanvas,
  GlobalFonts,
  Image,
  ImageData,
  loadImage,
  Path2D,
  DOMMatrix,
} from '@napi-rs/canvas'
import { fileURLToPath } from 'node:url'

const sample = createCanvas(1, 1)
const noto = fileURLToPath(new URL('../runtime/fonts/NotoSansCJKkr-Regular.otf', import.meta.url))
GlobalFonts.registerFromPath(noto, 'Noto Sans CJK KR')
if (process.platform !== 'win32') GlobalFonts.registerFromPath(noto, 'Malgun Gothic')

export function canvas(width, height) {
  if (!(width > 0 && height > 0 && width <= 16384 && height <= 16384 && width * height <= 32_000_000))
    throw Error('지원하는 렌더링 크기를 초과했습니다.')
  const page = createCanvas(Math.ceil(width), Math.ceil(height))
  page.style = {}
  return page
}

export const factory = {
  createCanvas: canvas,
  loadImage: (bytes) => loadImage(Buffer.from(bytes)),
}

Object.assign(globalThis, {
  Path2D,
  DOMMatrix,
  ImageData,
  Image,
  HTMLCanvasElement: sample.constructor,
  CanvasRenderingContext2D: sample.getContext('2d').constructor,
})
