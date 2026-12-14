'use strict'

// The page never supplies a filesystem path. The viewer binds file indexes to working copies.
window.documentEditor = function ($) {
  const toggle = $('editToggle'),
    panel = $('editor'),
    search = $('findItem'),
    item = $('item')
  const input = $('value'),
    note = $('editNote'),
    save = $('applyEdit'),
    discard = $('discard')
  let file = -1,
    sha,
    revision,
    entries = [],
    entry,
    offset = 0,
    total = 0,
    request = 0,
    timer,
    stream
  let saving = false,
    loading = false,
    streaming = null,
    pendingId = null
  const dirty = () => !!entry && input.value !== entry.text
  const busy = (explain = true) => {
    if (!saving && !dirty()) return false
    if (explain) note.textContent = '수정 내용을 먼저 저장하거나 되돌리세요.'
    return true
  }
  const status = (s, error = false) => {
    note.textContent = s
    note.classList.toggle('edit-error', error)
  }
  async function send(params) {
    const r = await fetch('edit', {
      method: 'POST',
      cache: 'no-store',
      headers: { 'X-Preview': 'edit', 'Content-Type': 'application/json' },
      body: JSON.stringify({ file, sha, ...params }),
    })
    if (!r.ok) throw Error('편집 연결을 확인하세요.')
    const response = await r.json()
    if (response.error) throw Error(response.error)
    return response
  }
  function controls() {
    const locked = busy(false) || loading
    const stale = !sha || revision !== sha
    search.disabled = busy(false) || !sha
    item.disabled = locked || !entries.length || stale
    input.readOnly = !!(loading || saving || !entry || stale)
    $('itemsPrev').disabled = locked || !offset || stale
    $('itemsNext').disabled = locked || offset + entries.length >= total || stale
    discard.disabled = !dirty() || saving
    save.disabled = !dirty() || saving || stale || streaming?.file === file
    toggle.setAttribute('aria-expanded', String(!panel.hidden))
  }
  function choose() {
    entry = entries[item.selectedIndex]
    input.value = entry?.text ?? ''
    status(entry ? entry.id : '일치하는 항목이 없습니다.')
    controls()
  }
  async function load(from = 0, keepId = null) {
    if (panel.hidden || !sha || busy(false)) return
    const token = ++request
    loading = true
    controls()
    status('문서에서 찾는 중…')
    try {
      const data = await send({ phase: 'fields', query: search.value, offset: from })
      if (token !== request || panel.hidden || data.sha256 !== sha) return
      revision = sha
      offset = data.offset
      total = data.total
      entries = data.items
      item.replaceChildren(
        ...entries.map(
          (e) => new Option((e.text.trim() || '빈 항목').slice(0, 100) + '  ·  ' + e.id, e.id),
        ),
      )
      if (keepId && entries.some((e) => e.id === keepId)) item.value = keepId
      $('itemCount').textContent = total
        ? String(offset + 1) + '–' + (offset + entries.length) + ' / ' + total
        : '0'
      choose()
    } catch (e) {
      if (token === request) status(e.message, true)
    } finally {
      if (token === request) {
        loading = false
        controls()
      }
    }
  }
  let waiting = false,
    lastDraft
  function renderWaiting() {
    if (!waiting) return false
    if (streaming?.saved === file && lastDraft?.file === file) {
      $('status').textContent = '변환 중'
      $('stamp').textContent = '저장 완료 · 페이지 준비 중'
      return true
    }
    const d = streaming?.file === file ? streaming : null
    const root = $('empty')
    $('status').textContent = d ? '작성 중' : '작성 준비'
    $('stamp').textContent = d?.id || '저장 전 초안'
    if (root.firstElementChild && lastDraft === d) return true
    lastDraft = d
    const page = document.createElement('article')
    page.className = 'draft-page'
    page.setAttribute('aria-label', '저장 전 초안')
    let table
    for (const line of (d?.text || '').split(/\r?\n/)) {
      if (line.includes('\t')) {
        if (!table) {
          table = document.createElement('table')
          page.append(table)
        }
        const tag = table.rows.length ? 'td' : 'th'
        const row = table.insertRow()
        for (const value of line.split('\t')) {
          const cell = document.createElement(tag)
          cell.textContent = value
          row.append(cell)
        }
      } else {
        table = null
        if (!line) continue
        const p = document.createElement(
          line.startsWith('# ') ? 'h1' : line.startsWith('## ') ? 'h2' : 'p',
        )
        p.textContent = line.replace(/^#{1,2} /, '')
        page.append(p)
      }
    }
    root.replaceChildren(page)
    window.dispatchEvent(new CustomEvent('doc-proof', { detail: { file, draft: d, page } }))
    if ($('follow').checked) root.parentElement.scrollTop = root.parentElement.scrollHeight
    return true
  }
  function renderDraft() {
    const visible = !renderWaiting() && streaming?.file === file
    $('draft').hidden = !visible
    $('draftLocation').textContent = visible ? streaming.id : ''
    const body = $('draftValue')
    body.textContent = visible ? streaming.text : ''
    body.scrollTop = body.scrollHeight
    controls()
  }
  function sync(index, f) {
    const converting = lastDraft?.file === index && ['waiting', 'working'].includes(f.state)
    waiting = !f.pages.length && ((f.can_draft && f.state === 'waiting') || converting)
    if (lastDraft && (!waiting || lastDraft.file !== index)) {
      lastDraft = null
      $('empty').replaceChildren()
    }
    if (!stream && (f.edit_sha || waiting)) {
      stream = new EventSource('events')
      stream.onmessage = (e) => {
        streaming = JSON.parse(e.data)
        window.dispatchEvent(new CustomEvent('doc-stream', { detail: streaming }))
        renderDraft()
      }
      stream.onerror = () => {
        streaming = null
        renderDraft()
      }
    }
    if (file === index && sha === f.edit_sha) return
    if (file !== index) {
      clearTimeout(timer)
      pendingId = null
      file = index
      entry = null
      revision = null
      entries = []
      offset = 0
      search.value = ''
      panel.hidden = true
      renderDraft()
    }
    sha = f.edit_sha
    toggle.hidden = !sha && panel.hidden
    request++
    loading = false
    if (!panel.hidden && !saving) {
      if (dirty())
        status('작업본이 바뀌었습니다. 입력한 내용을 복사하고 되돌린 뒤 다시 확인하세요.', true)
      else if (sha) {
        const id = pendingId || entry?.id
        pendingId = null
        load(offset, id)
      } else status('작업본을 다시 읽는 중…')
    }
    controls()
  }
  toggle.onclick = () => {
    if (busy() || window.inlineActive?.()) return
    panel.hidden = !panel.hidden
    if (!panel.hidden) {
      load(offset, entry?.id)
      search.focus()
    } else {
      request++
      loading = false
      clearTimeout(timer)
    }
    controls()
  }
  search.oninput = () => {
    if (busy(false)) return
    clearTimeout(timer)
    request++
    loading = true
    controls()
    timer = setTimeout(() => load(), 180)
  }
  search.oncompositionend = search.oninput
  item.onchange = choose
  $('itemsPrev').onclick = () => load(Math.max(0, offset - 60))
  $('itemsNext').onclick = () => load(offset + entries.length)
  input.oninput = () => {
    status(dirty() ? '저장 전 · Ctrl/⌘ + Enter' : entry?.id || '')
    controls()
  }
  input.onkeydown = (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) {
      e.preventDefault()
      save.click()
    }
  }
  discard.onclick = () => {
    input.value = entry.text
    if (revision !== sha) {
      search.value = ''
      load(0, entry.id)
    } else choose()
  }
  save.onclick = async () => {
    if (save.disabled || !entry) return
    saving = true
    controls()
    status('저장 중…')
    try {
      const saved = await send({ phase: 'save', id: entry.id, before: entry.text, value: input.value })
      entry.text = input.value
      pendingId = entry.id
      revision = saved.sha256
      search.value = entry.id
      offset = 0
      status('작업본을 저장했습니다.')
    } catch (e) {
      status(e.message, true)
    } finally {
      saving = false
      controls()
    }
  }
  window.addEventListener('beforeunload', (e) => {
    if (busy(false)) {
      e.preventDefault()
      e.returnValue = ''
    }
  })
  return {
    sync,
    renderWaiting,
    writing: () => streaming?.file === file,
    busy,
    close() {
      stream?.close()
      clearTimeout(timer)
    },
  }
}
