import test from 'node:test'
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import assert from 'node:assert/strict'
import { client, until } from './client.mjs'
import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { actions } from '../actions.mjs'
import { isLocalPath, pathKey, python } from '../platform.mjs'
import { JSDOM, VirtualConsole } from 'jsdom'

const formats = ['xlsx', 'docx', 'pptx', 'hwpx']
const data = [
  { 장비: '서버', 수량: 3 },
  { 장비: '랙', 수량: 1 },
]
const title = '서버실 장비 현황'
async function setup(t, t3 = false) {
  const dir = await mkdtemp(join(tmpdir(), 'oxx-docs-test-'))
  const { c, call } = await client(t3)
  t.after(async () => {
    await c.close()
    await rm(dir, { recursive: true, force: true })
  })
  return {
    dir,
    c,
    call,
    file: (n) => join(dir, n),
    run: async (name, args) => (await call(name, args)).structuredContent,
  }
}
test('records and source ranges to 4 editable outputs with atomic revision checks', async (t) => {
  const { file, run, c } = await setup(t)
  const contract = JSON.parse(
    execFileSync(python, ['-X', 'utf8', '-B', fileURLToPath(new URL('./contract.py', import.meta.url))], {
      encoding: 'utf8',
    }),
  )
  assert.deepEqual(Object.fromEntries(actions.map((t) => [t.name, t.annotations.readOnlyHint])), contract)
  const { tools } = await c.listTools()
  for (const { name } of actions)
    assert(
      tools.some((t) => t.name === name),
      name,
    )
  assert.equal(new Set(tools.map((t) => t.name)).size, tools.length)
  for (const name of ['inspect_slides', 'edit_slides', 'read_pdf_layout', 'get_preview_selection', 'stream_document_text'])
    assert(tools.some((t) => t.name === name))
  assert(isLocalPath('C:/받은 양식/보고서.docx', true))
  assert.equal(pathKey('C:/Docs/폼.docx', true), pathKey('c:\\docs\\폼.docx', true))
  for (const p of ['C:form.docx', '\\\\host\\x.docx', 'C:/file:stream.docx', '/temp/a.docx'])
    assert(!isLocalPath(p, true))
  await writeFile(file('raw.json'), JSON.stringify(data))
  for (const ext of formats) {
    const output = file('장비.' + ext)
    const source =
      ext === 'xlsx' ? { path: file('raw.json') } : { path: file('장비.xlsx'), range: 'A1:B3' }
    const r = await run('create_document', {
      title,
      output,
      sections: [{ heading: '장비 현황', paragraphs: [], data: source }],
    })
    const { items } = await run('inspect_document', { path: output, query: '서버' })
    const id = items.find((i) => i.text === '서버').id
    const args = {
      path: output,
      output: file('수정.' + ext),
      source_sha256: r.sha256,
      changes: [{ id, before: '서버', value: '스토리지' }],
    }
    if (ext === 'docx') {
      const inserted = await run('insert_word_paragraphs', {
        path: output,
        output: file('추가.docx'),
        source_sha256: r.sha256,
        id,
        position: 'after',
        paragraphs: ['추가 내역', '재검토'],
      })
      assert.equal(inserted.inserted, 2)
      assert.equal((await run('inspect_document', { path: inserted.path, query: '재검토' })).total, 1)
    }
    const original = await readFile(output)
    const edit = await run('edit_document', args)
    assert.deepEqual(original, await readFile(output))
    assert.equal((await run('inspect_document', { path: args.output, query: '스토리지' })).total, 1)
    assert((await c.callTool({ name: 'edit_document', arguments: args })).isError)
    const wrong = {
      path: args.output,
      output: args.output,
      expected_sha256: edit.sha256,
      changes: [
        { id, value: '손실 방지' },
        { id: 'missing', value: 0 },
      ],
    }
    assert((await c.callTool({ name: 'edit_document', arguments: wrong })).isError)
    assert.equal((await run('inspect_document', { path: args.output })).sha256, edit.sha256)
    const changed = { ...wrong, changes: [{ id, value: '새 서버' }] }
    await run('edit_document', changed)
    assert((await c.callTool({ name: 'edit_document', arguments: changed })).isError)
  }
})
test('T3 first save, re-render and manual selection of a changed slide', async (t) => {
  const { file, run, call, c } = await setup(t, true)
  const files = ['pptx', 'hwpx', 'docx', 'xlsx'].map((ext) => file('작업.' + ext))
  const result = await call('open_document_preview', { files, surface: 't3', editable: true })
  const { target, view_id } = JSON.parse(result.content[0].text)
  const base = 'http://127.0.0.1:' + target.port + target.path
  const close = () => fetch(base + 'close', { method: 'POST', headers: { 'X-Preview': 'stop' } })
  const state = async () => await (await fetch(base + 'state')).json()
  try {
    assert.equal((await fetch('http://127.0.0.1:' + target.port + '/state')).status, 404)
    assert.equal((await state()).files[0].state, 'waiting')
    const inBrowser = (route, data) =>
      fetch(base + route, {
        method: 'POST',
        headers: { 'X-Preview': 'editor', 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
    const pre = { view_id, file: 2, phase: 'draft', id: '목록 확인' }
    assert((await state()).files[2].can_draft)
    const initial = await run('stream_document_text', pre)
    const chunk = { ...pre, ...initial, phase: 'append', id: '제목 작성', text: '# 서버' }
    const cursor = await run('stream_document_text', chunk)
    const rejected = async (args) =>
      assert((await c.callTool({ name: 'stream_document_text', arguments: args })).isError)
    await rejected(chunk)
    await rejected({ ...pre, ...cursor, phase: 'commit' })
    const continued = await run('stream_document_text', { ...chunk, ...cursor, text: '실 장비 현황' })
    const events = (await fetch(base + 'events')).body.getReader()
    const snapshot = new TextDecoder().decode((await events.read()).value)
    await events.cancel()
    assert.deepEqual(JSON.parse(snapshot.slice(6)), { file: 2, id: '제목 작성', text: '# ' + title })
    const proof = await inBrowser('proof', { file: 2 })
    assert.equal(proof.status, 200)
    assert.equal(Buffer.from(await proof.arrayBuffer()).subarray(0, 2).toString(), 'PK')
    await assert.rejects(readFile(files[2]), { code: 'ENOENT' })
    const rows = await Promise.all(
      files.map((output, i) => i === 2
        ? run('stream_document_text', { ...pre, ...continued, phase: 'create' })
        : run('create_document', {
          title,
          output,
          sections: [
            { heading: '개요', paragraphs: ['장비 요약'] },
            { heading: '세부', data },
          ],
        }),
      ),
    )
    await rejected(pre)
    await rejected({ ...chunk, ...continued })
    assert.equal((await state()).files[2].can_draft, false)
    let info = await until(state, (d) => d.files.every((f) => ['ready', 'error'].includes(f.state)))
    assert.deepEqual(
      info.files.map((f) => f.state),
      files.map(() => 'ready'),
      JSON.stringify(info.files.map((f) => f.message)),
    )
    assert.equal(info.files[1].mode, 'native')
    assert.equal(info.files[3].mode, 'direct')
    // Wait for print layout so the subsequent edit crosses the two renderers.
    info = await until(state, (s) => [0, 2, 3].every((i) => s.files[i].mode === 'print'))
    const key = '0/1/' + info.files[0].pages[1][2]
    const select = await fetch(base + 'select', {
      method: 'POST',
      headers: { 'X-Preview': 'select' },
      body: JSON.stringify({ key, box: [0.1, 0.1, 0.8, 0.65] }),
    })
    assert(select.ok)
    const crop = await call('get_preview_selection', { view_id })
    const selection = JSON.parse(crop.content[0].text)
    assert.equal(selection.page, 2)
    assert.equal(selection.source_sha256, rows[0].sha256)
    assert(selection.candidates.some((c) => c.id.startsWith('slide2/')))
    assert(crop.content[1].data.startsWith('iVBOR'))
    const id = (await run('inspect_document', { path: files[0], query: '서버' })).items.find(
      (i) => i.text === '서버',
    ).id
    await run('edit_document', {
      path: files[0],
      output: files[0],
      expected_sha256: rows[0].sha256,
      changes: [{ id, value: '수정본' }],
    })
    const next = await until(
      state,
      (d) => d.files[0].mode === 'direct' && d.files[0].revision > info.files[0].revision,
    )
    assert.deepEqual(next.files[0].changed, [2])
    assert((await c.callTool({ name: 'get_preview_selection', arguments: { view_id } })).isError)
    // Only this session's outputs may be edited. A preview URL alone cannot grant ownership.
    const post = async (data, route = 'edit') =>
      fetch(base + route, {
        method: 'POST',
        headers: { 'X-Preview': 'edit' },
        body: JSON.stringify(data),
      })
    assert.equal((await post({ phase: 'grant', file: 1, sha: rows[1].sha256 }, 'writer')).status, 403)
    const pane = async (data) => (await post(data)).json()
    const working = await until(state, (s) => s.files[1].edit_sha)
    const sha = working.files[1].edit_sha
    assert.equal(sha, rows[1].sha256)
    const found = await pane({ phase: 'fields', file: 1, sha, query: '장비 요약' })
    const paragraph = found.items[0]
    const manual = {
      phase: 'save',
      file: 1,
      sha,
      id: paragraph.id,
      before: paragraph.text,
      value: '장비 수량 검토',
    }
    const changed = await pane(manual)
    assert.ok(changed.sha256, changed.error)
    assert.ok((await pane(manual)).error)
    const updated = await run('inspect_document', { path: files[1], query: '장비 수량 검토' })
    assert.equal(updated.sha256, changed.sha256)
    assert.equal(updated.items[0].text, manual.value)
    const write = { view_id, file: 1 }
    const start = await run('stream_document_text', {
      ...write,
      phase: 'start',
      id: manual.id,
      expected_sha256: updated.sha256,
    })
    const step = { ...write, phase: 'append', ...start, text: '복구' }
    const push = await run('stream_document_text', step)
    assert((await c.callTool({ name: 'stream_document_text', arguments: step })).isError)
    assert.ok((await pane({ ...manual, sha: changed.sha256, before: manual.value })).error)
    const feed = await fetch(base + 'events')
    const reader = feed.body.getReader()
    const draft = new TextDecoder().decode((await reader.read()).value)
    await reader.cancel()
    assert.match(draft, /복구/)
    assert.equal((await run('inspect_document', { path: files[1] })).sha256, changed.sha256)
    const nextChunk = await run('stream_document_text', {
      ...write,
      ...push,
      phase: 'append',
      text: ' 시험',
    })
    const commit = await run('stream_document_text', { ...write, ...nextChunk, phase: 'commit' })
    const final = await run('inspect_document', { path: files[1], query: '복구 시험' })
    assert.equal(final.sha256, commit.sha256)
    assert.equal(final.items[0].id, manual.id)
    const cancel = await run('stream_document_text', {
      ...write,
      phase: 'start',
      id: manual.id,
      expected_sha256: commit.sha256,
    })
    await run('stream_document_text', { ...write, ...cancel, phase: 'cancel' })
    assert.equal((await run('inspect_document', { path: files[1] })).sha256, commit.sha256)
    // Reconcile a manual revision before the next ordinary MCP edit.
    const manualAgain = await pane({
      ...manual,
      sha: commit.sha256,
      before: '복구 시험',
      value: '복원 검증',
    })
    assert.ok(manualAgain.sha256)
    await run('edit_document', {
      path: files[1],
      output: files[1],
      expected_sha256: manualAgain.sha256,
      changes: [{ id: manual.id, before: '복원 검증', value: '복구 검증' }],
    })
    const number = await pane({ phase: 'fields', file: 3, sha: rows[3].sha256, query: '3' })
    const amount = number.items.find((item) => item.text === '3')
    assert.ok(amount)
    const numeric = await pane({
      phase: 'save',
      file: 3,
      sha: rows[3].sha256,
      id: amount.id,
      before: '3',
      value: '12',
    })
    assert.ok(numeric.sha256)
    const workbook = await run('read_data', { path: files[3], sheet: amount.id.split('!')[0] })
    assert(workbook.rows.some((row) => row.includes(12)))
    const wb = { file: 3, sha: numeric.sha256 }
    assert.equal((await inBrowser('mode', { file: 3, enabled: true })).status, 200)
    await until(state, (s) => s.files[3].mode === 'browser' && !s.files[3].pages.length)
    assert.equal((await inBrowser('source', { ...wb, sha: rows[3].sha256 })).status, 409)
    assert.equal((await post(wb, 'source')).status, 403)
    const raw = Buffer.from(await (await inBrowser('source', wb)).arrayBuffer())
    assert.deepEqual(raw, await readFile(files[3]))
    const chosen = { ...wb, id: amount.id, page: 1 }
    assert.equal((await inBrowser('target', chosen)).status, 200)
    assert.equal((await run('get_preview_selection', { view_id })).target.id, amount.id)
    const undo = await pane({ ...wb, phase: 'undo' })
    assert.equal(undo.sha256, rows[3].sha256)
    assert((await pane({ ...wb, phase: 'undo' })).error)
    assert((await c.callTool({ name: 'get_preview_selection', arguments: { view_id } })).isError)
    const redo = await run('document_history', {
      view_id, file: 3, phase: 'redo', expected_sha256: undo.sha256,
    })
    assert.equal(redo.sha256, numeric.sha256)
    const copy = await run('copy_template', { path: files[3], output: file('사본.xlsx') })
    assert.equal(copy.sha256, numeric.sha256)
    await writeFile(files[3], 'external')
    assert((await pane({ ...wb, phase: 'undo' })).error)
    assert.equal(await readFile(files[3], 'utf8'), 'external')
    const readOnly = JSON.parse(
      (await call('open_document_preview', { files: [files[1]], surface: 't3' })).content[0].text,
    )
    const url = 'http://127.0.0.1:' + readOnly.target.port + readOnly.target.path
    try {
      assert.equal(
        (
          await fetch(url + 'edit', {
            method: 'POST',
            headers: { 'X-Preview': 'edit' },
            body: JSON.stringify(manual),
          })
        ).status,
        404,
      )
    } finally {
      await fetch(url + 'close', { method: 'POST', headers: { 'X-Preview': 'stop' } })
    }
  } finally {
    await close()
  }
})
test('MCP Apps host handshake, page resources and session isolation', async (t) => {
  const { file, c, call, run } = await setup(t)
  const output = file('장비.xlsx')
  await run('create_document', { output, title, data })
  const res = await call('open_document_preview', { files: [output], surface: 'app' })
  const session = res._meta.previewSession
  assert(!JSON.stringify(res.content).includes(session))
  const base = 'oxx-preview://' + session + '/'
  let dom
  try {
    const state = async () => JSON.parse((await c.readResource({ uri: base + 'state' })).contents[0].text)
    const ready = await until(state, (s) => s.files[0].state === 'ready')
    const key = 'page/0/0/' + ready.files[0].pages[0][2]
    assert((await c.readResource({ uri: base + key })).contents[0].blob.startsWith('iVBOR'))
    assert(
      (await c.callTool({ name: 'preview_data', arguments: { session: '0'.repeat(48), key } })).isError,
    )
    assert((await c.callTool({ name: 'preview_data', arguments: { session, key: '../state' } })).isError)
    const ui = (await c.readResource({ uri: 'ui://oxxultus-docs/preview-v1.html' })).contents[0]
    assert.equal(ui.mimeType, 'text/html;profile=mcp-app')
    const methods = []
    dom = new JSDOM(ui.text, {
      virtualConsole: new VirtualConsole(),
      runScripts: 'dangerously',
      pretendToBeVisual: true,
      url: 'https://preview.invalid',
      beforeParse(w) {
        w.ResizeObserver = class {
          observe() {}
          disconnect() {}
        }
        Object.assign(w, { TextEncoder, TextDecoder, structuredClone, MessageChannel })
        w.HTMLElement.prototype.scrollTo = () => {}
        const reply = (msg) =>
          setTimeout(
            () =>
              w.dispatchEvent(
                new w.MessageEvent('message', {
                  data: { jsonrpc: '2.0', ...msg },
                  source: w.parent,
                  origin: 'https://host.invalid',
                }),
              ),
            0,
          )
        const host = {
          async postMessage(msg) {
            methods.push(msg.method)
            if (msg.method === 'ui/initialize')
              reply({
                id: msg.id,
                result: {
                  protocolVersion: msg.params.protocolVersion,
                  hostInfo: { name: 'simulated-host', version: '1' },
                  hostCapabilities: { serverTools: {}, serverResources: {} },
                  hostContext: {},
                },
              })
            if (msg.method === 'ui/notifications/initialized')
              reply({ method: 'ui/notifications/tool-result', params: res })
            if (msg.method === 'resources/read')
              reply({ id: msg.id, result: await c.readResource(msg.params) })
            if (msg.method === 'tools/call') reply({ id: msg.id, result: await c.callTool(msg.params) })
          },
        }
        Object.defineProperty(w, 'parent', { value: host })
      },
    })
    const d = dom.window.document
    for (let n = 0; n < 30 && !d.querySelector('#paper img[src]'); n++)
      await new Promise((r) => setTimeout(r, 100))
    assert(
      d.querySelector('#paper img')?.src?.startsWith('data:image/png'),
      JSON.stringify(methods.slice(0, 8)) + ' ' + d.querySelector('#empty')?.textContent,
    )
    // jsdom does not decode images. Signal the first fully loaded frame.
    assert(d.getElementById('pick').disabled)
    d.querySelector('#paper img').dispatchEvent(new dom.window.Event('load'))
    assert(!d.getElementById('pick').disabled)
    const paper = d.getElementById('paper')
    paper.getBoundingClientRect = () => ({ left: 0, top: 0, width: 400, height: 580 })
    paper.setPointerCapture = () => {}
    d.getElementById('pick').click()
    paper.onpointerdown({
      isPrimary: true,
      button: 0,
      preventDefault() {},
      clientX: 25,
      clientY: 25,
      pointerId: 3,
    })
    await paper.onpointerup({ clientX: 200, clientY: 125 })
    const selection = await call('get_preview_selection', { view_id: res.structuredContent.view_id })
    assert.equal(selection.content[1].mimeType, 'image/png')
    assert.equal(JSON.parse(selection.content[0].text).page, 1)
  } finally {
    dom?.window.close()
    await call('preview_data', { session, key: 'close' })
  }
})
