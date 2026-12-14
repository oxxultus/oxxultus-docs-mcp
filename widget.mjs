import { App } from '@modelcontextprotocol/ext-apps'

const app = new App({ name: 'Oxxultus Docs', version: '1.0.0' }, {}, { autoResize: true })
const empty = document.getElementById('empty')
const status = document.getElementById('status')
let session,
  closed = false
function fail(message) {
  empty.hidden = false
  empty.textContent = message
  status.textContent = '연결 대기'
}
function resize(ctx) {
  const box = ctx?.containerDimensions
  const height = box?.height ?? Math.min(box?.maxHeight ?? 720, 720)
  document.body.style.height = Math.max(210, height) + 'px'
}
app.onhostcontextchanged = resize
app.onteardown = async () => {
  closed = true
  return {}
}
app.ontoolresult = async (result) => {
  if (!result._meta?.previewSession) {
    if (!session) fail('대화에서 미리 볼 문서를 지정해 주세요.')
    return
  }
  if (session === result._meta.previewSession) return
  session = result._meta.previewSession
  globalThis.oxxDocumentBridge = async (key, selection) => {
    if (closed) throw Error('Closed')
    if (key !== 'close' && key !== 'select' && app.getHostCapabilities()?.serverResources) {
      const {
        contents: [entry],
      } = await app.readServerResource(
        { uri: 'oxx-preview://' + session + '/' + key },
        { timeout: 12000 },
      )
      return { mime: entry.mimeType, data: entry.text ?? entry.blob }
    }
    const result = await app.callServerTool(
      { name: 'preview_data', arguments: { session, key, selection } },
      { timeout: 12000 },
    )
    if (result.isError || !result._meta?.data) throw Error('Preview unavailable')
    return result._meta
  }
  await import('./preview/app.js')
}
fail('대화에서 미리 볼 문서를 지정해 주세요.')
app
  .connect()
  .then(() => resize(app.getHostContext()))
  .catch(() => fail('이 앱에서 미리보기를 연결할 수 없습니다.'))
