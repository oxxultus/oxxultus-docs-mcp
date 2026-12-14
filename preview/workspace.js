'use strict'

// Keep the file format logic in the four engines. The host owns versions,
// the editable overlay, and the binding between a visual hit and an MCP ID.
window.documentWorkspace = function ($, editor, refresh) {
  const formats = { docx: 'word', pptx: 'powerpoint', xlsx: 'excel', hwpx: 'hangul' }
  const sheets = $('sheets'),
    rail = $('thumbs')
  const modes = new Map(),
    positions = new Map()
  let file = -1,
    state,
    engine,
    key,
    version = 0,
    observer,
    editing,
    pending = false
  let fit = 'width',
    zoom = 1,
    pages = [],
    idle,
    focus = 0,
    proofTimer,
    proofSerial = 0
  const visible = () => !$('workspace').hidden
  const busy = () => !!editing || pending
  window.inlineActive = busy

  async function post(action, params, binary = false) {
    const response = await fetch(action, {
      method: 'POST',
      cache: 'no-store',
      headers: {
        'Content-Type': 'application/json',
        'X-Preview': action === 'edit' ? 'edit' : 'editor',
      },
      body: JSON.stringify(params),
    })
    if (!response.ok) throw Error('문서가 변경되었습니다. 최신 버전을 확인하세요.')
    if (binary) return new Uint8Array(await response.arrayBuffer())
    const data = await response.json()
    if (data.error) throw Error(data.error)
    return data
  }
  async function mode(i, enabled) {
    modes.set(i, enabled)
    try {
      await post('mode', { file: i, enabled })
    } catch {
      modes.delete(i)
    }
  }
  function init(files, firstPage) {
    positions.set(0, firstPage - 1)
    $('tabs').hidden = files.length < 2
    files.forEach((f, i) => {
      if (files.length > 1) {
        const tab = document.createElement('button')
        tab.textContent = f.name
        tab.title = f.name
        tab.onclick = () => {
          if (busy() || editor.busy()) return
          $('file').value = String(i)
          $('file').dispatchEvent(new Event('change'))
        }
        $('tabs').append(tab)
      }
      if (formats[f.kind] && (f.can_draft || f.edit_sha)) mode(i, true)
    })
  }
  function notify(msg) {
    $('hint').textContent = msg
    $('hint').title = msg
  }
  function controls() {
    const locked = busy() || !state?.edit_sha || editor.writing() || editor.busy(false)
    for (const phase of ['undo', 'redo']) $(phase).disabled = locked || !state?.history?.['can_' + phase]
    $('switchMode').disabled = busy() || editor.busy(false)
    $('saveInline').disabled = !editing || pending || editing.sha !== state?.edit_sha || editor.writing()
    $('cancelInline').disabled = pending
    $('editToggle').disabled = busy()
  }
  async function history(phase) {
    if ($(phase).disabled || busy() || editor.busy() || editor.writing()) return
    pending = true
    controls()
    try {
      await post('edit', { file, sha: state.edit_sha, phase })
      notify(phase === 'undo' ? '이전 버전으로 되돌렸습니다.' : '다시 실행했습니다.')
    } catch (e) {
      notify(e.message)
    } finally {
      pending = false
      controls()
    }
  }
  for (const action of ['undo', 'redo']) $(action).onclick = () => history(action)
  document.addEventListener('keydown', (e) => {
    if (
      !visible() ||
      !(e.ctrlKey || e.metaKey) ||
      e.isComposing ||
      ['INPUT', 'TEXTAREA'].includes(e.target.tagName)
    )
      return
    const k = e.key.toLowerCase()
    if (!['z', 'y'].includes(k)) return
    e.preventDefault()
    history(k === 'y' || e.shiftKey ? 'redo' : 'undo')
  })
  window.addEventListener('beforeunload', (e) => {
    if (busy()) {
      e.preventDefault()
      e.returnValue = ''
    }
  })
  function finish() {
    editing?.field.remove()
    editing = null
    $('inlineBar').hidden = true
    controls()
  }
  $('cancelInline').onclick = () => {
    if (pending) return
    post('target', { file, sha: editing.sha, id: null }).catch(() => {})
    finish()
    refresh()
  }
  $('saveInline').onclick = async () => {
    if (!editing || pending || editor.writing()) return
    const { field, item, sha } = editing
    if (field.value === item.text) return $('cancelInline').click()
    pending = true
    $('inlineNote').textContent = '저장 중…'
    field.readOnly = true
    controls()
    try {
      await post('edit', {
        file,
        sha,
        phase: 'save',
        id: item.id,
        before: item.text,
        value: field.value,
      })
      finish()
      notify('저장했습니다.')
    } catch (e) {
      field.readOnly = false
      $('inlineNote').textContent = e.message
    } finally {
      pending = false
      controls()
      refresh()
    }
  }
  function select(page, slot, item, button) {
    if (editing && !pending && editing.field.value === editing.item.text) finish()
    if (busy() || editor.busy() || !state?.edit_sha || editor.writing()) return
    $('editor').hidden = true
    $('editToggle').setAttribute('aria-expanded', 'false')
    const field = document.createElement('textarea')
    field.className = 'inline-input'
    field.setAttribute('aria-label', '선택 문구 편집')
    field.maxLength = 32767
    field.value = item.text
    const width = Math.min(slot.clientWidth, Math.max(172, button.offsetWidth + 24))
    const height = Math.min(slot.clientHeight, Math.max(54, button.offsetHeight + 22))
    Object.assign(field.style, {
      width: width + 'px',
      height: height + 'px',
      left: Math.min(slot.clientWidth - width, button.offsetLeft) + 'px',
      top: Math.min(slot.clientHeight - height, button.offsetTop) + 'px',
    })
    field.onkeydown = (e) => {
      if (e.isComposing) return
      if (e.key === 'Escape') $('cancelInline').click()
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
        e.preventDefault()
        $('saveInline').click()
      }
    }
    const session = (editing = { field, item, sha: state.edit_sha, slot })
    slot.append(field)
    $('inlineBar').hidden = false
    $('inlineNote').textContent = item.id
    field.focus()
    field.select()
    controls()
    post('target', { file, sha: session.sha, id: item.id, page: page + 1 })
      .then(() => {
        if (editing === session && field.value === item.text)
          $('inlineNote').textContent = item.id + ' · AI에 선택 전달'
      })
      .catch(() => {
        if (editing === session) $('inlineNote').textContent = '선택을 전달하지 못했습니다.'
      })
    field.oninput = () => {
      $('inlineNote').textContent = '저장 전 · Ctrl/⌘ + Enter'
    }
  }
  function nav(i) {
    if (!pages.length) return
    focus = Math.max(0, Math.min(pages.length - 1, i))
    positions.set(file, focus)
    $('prev').disabled = focus === 0
    $('next').disabled = focus === pages.length - 1
    $('page').disabled = false
    if (document.activeElement !== $('page')) $('page').value = focus + 1
    $('total').textContent = pages.length
    for (const [j, entry] of pages.entries())
      entry.thumb.setAttribute('aria-current', String(j === focus))
    const thumb = pages[focus].thumb
    if (
      !rail.hidden &&
      (thumb.offsetTop < rail.scrollTop ||
        thumb.offsetTop + thumb.offsetHeight > rail.scrollTop + rail.clientHeight)
    )
      rail.scrollTop = thumb.offsetTop - 8
  }
  function go(i) {
    nav(i)
    if (pages.length) sheets.scrollTo(0, Math.max(0, pages[focus].slot.offsetTop - 12))
  }
  sheets.onscroll = () => {
    cancelAnimationFrame(idle)
    idle = requestAnimationFrame(() => {
      if (!visible() || !pages.length) return
      let i = 0
      while (
        i + 1 < pages.length &&
        pages[i + 1].slot.offsetTop < sheets.scrollTop + sheets.clientHeight * 0.45
      )
        i++
      nav(i)
    })
  }
  function size(entry) {
    const w = Math.max(100, sheets.clientWidth - 24),
      h = Math.max(100, sheets.clientHeight - 24)
    entry.slot.style.width = Math.round(fit === 'page' ? Math.min(w, h * entry.aspect) : w * zoom) + 'px'
    entry.slot.style.aspectRatio = entry.aspect
  }
  function scale(mode = fit, factor = zoom) {
    fit = mode
    zoom = factor
    for (const p of pages) size(p)
    $('fit').textContent =
      fit === 'page' ? '한 쪽' : zoom === 1 ? '폭 맞춤' : Math.round(zoom * 100) + '%'
    $('minus').disabled = fit === 'page' || zoom <= 0.5
    $('plus').disabled = zoom >= 3
  }
  new ResizeObserver(() => {
    if (visible()) scale()
  }).observe(sheets)
  $('pagesButton').onclick = () => {
    rail.hidden = !rail.hidden
    $('pagesButton').setAttribute('aria-pressed', String(!rail.hidden))
    scale()
    go(focus)
  }
  function clear() {
    version++
    key = null
    observer?.disconnect()
    engine?.close()
    engine = null
    pages = []
    sheets.replaceChildren()
    rail.replaceChildren()
  }
  function switchMode(enabled) {
    if (busy() || editor.busy()) return
    mode(file, enabled)
    notify(enabled ? '편집기 준비 중…' : '인쇄 화면 준비 중…')
  }
  $('switchMode').onclick = () => switchMode(!modes.get(file))
  function fallback(e) {
    console.warn('브라우저 렌더링 실패', e.message)
    notify('이 문서는 인쇄 보기로 전환합니다.')
    mode(file, false)
  }
  async function paint(i, items, token) {
    const p = pages[i]
    if (!p || p.busy || p.slot.childElementCount) return
    p.busy = true
    try {
      const result = await engine.page(i, items)
      if (token !== version) return
      const { element, width, height, targets } = result
      if (!Number.isFinite(width + height) || width <= 0 || height <= 0) throw Error('페이지 크기 오류')
      p.aspect = width / height
      size(p)
      element.classList.add('live-document')
      p.slot.append(element)
      const thumb = document.createElement('canvas')
      thumb.width = 116
      thumb.height = Math.min(260, Math.round(thumb.width / p.aspect))
      thumb.getContext('2d').drawImage(element, 0, 0, thumb.width, thumb.height)
      p.thumb.replaceChildren(thumb, String(i + 1))
      for (const t of targets) {
        const button = document.createElement('button')
        button.className = 'hotspot'
        button.title = t.text.slice(0, 180)
        button.setAttribute('aria-label', '편집 ' + t.id + ' ' + t.text.slice(0, 50))
        Object.assign(button.style, {
          left: (t.x / width) * 100 + '%',
          top: (t.y / height) * 100 + '%',
          width: (t.w / width) * 100 + '%',
          height: (t.h / height) * 100 + '%',
        })
        button.onclick = () => select(i, p.slot, t, button)
        p.slot.append(button)
      }
      if (i === focus)
        notify(targets.length ? '문구를 클릭해 수정하세요.' : '문구 검색에서 수정할 항목을 찾으세요.')
    } catch (e) {
      if (token === version) fallback(e)
    } finally {
      p.busy = false
    }
  }
  async function load(i, sha, kind, wanted, token) {
    const [mod, raw, fields] = await Promise.all([
      import('./' + formats[kind] + '.js'),
      post('source', { file: i, sha }, true),
      post('fields', { file: i, sha }),
    ])
    if (token !== version) return
    const opened = await mod.open(raw, kind)
    if (token !== version) {
      opened.close()
      return
    }
    engine = opened
    if (!engine.count || engine.count > 150) throw Error('페이지 수 범위 초과')
    const draw = (idx) => paint(idx, fields.items, token)
    observer = new IntersectionObserver(
      (changes) => {
        if (token !== version) return
        for (const change of changes) {
          const idx = Number(change.target.dataset.page)
          if (change.isIntersecting) draw(idx)
          else if (editing?.slot !== change.target && Math.abs(idx - focus) > 2)
            change.target.replaceChildren()
        }
      },
      { root: sheets, rootMargin: '80% 0px' },
    )
    const mult = engine.count > 1
    rail.hidden = !mult || sheets.parentElement.clientWidth < 470
    $('pagesButton').setAttribute('aria-pressed', String(!rail.hidden))
    $('pagesButton').disabled = !mult
    for (let j = 0; j < engine.count; j++) {
      const slot = document.createElement('section'),
        thumb = document.createElement('button')
      const label = j + 1 + (kind === 'pptx' ? '번 슬라이드' : kind === 'xlsx' ? '번 시트 영역' : '쪽')
      slot.dataset.page = j
      slot.setAttribute('aria-label', label)
      slot.className = 'doc-page'
      thumb.setAttribute('aria-label', label + ' 이동')
      thumb.textContent = j + 1
      thumb.onclick = () => go(j)
      pages.push({ slot, thumb, aspect: kind === 'xlsx' ? 1.33 : kind === 'pptx' ? 1.78 : 0.71 })
      sheets.append(slot)
      rail.append(thumb)
    }
    scale()
    nav(positions.get(i) ?? wanted)
    await draw(focus)
    if (token !== version || !pages.length) return
    for (const p of pages) {
      if (!p.slot.firstChild && kind !== 'xlsx') p.aspect = pages[focus].aspect
      size(p)
      observer.observe(p.slot)
    }
    go(focus)
    // Small decks get a complete thumbnail strip. Large files page on demand.
    if (pages.length <= 8) for (let j = 0; j < pages.length && token === version; j++) await draw(j)
  }
  function sync(i, f, wanted, modeName, factor) {
    if (file !== i) {
      if (file >= 0 && state?.edit_sha)
        post('target', { file, sha: state.edit_sha, id: null }).catch(() => {})
      clear()
      file = i
      for (const [j, tab] of [...$('tabs').children].entries()) {
        tab.setAttribute('aria-current', String(i === j))
        if (i === j) tab.scrollIntoView({ block: 'nearest', inline: 'nearest' })
      }
    }
    if (
      editing &&
      !pending &&
      f.edit_sha &&
      editing.sha !== f.edit_sha &&
      editing.field.value === editing.item.text
    )
      finish()
    state = f
    if (f.edit_sha && !modes.has(i)) mode(i, true)
    const on = f.mode === 'browser' && !!f.edit_sha
    const hold = visible() && (busy() || f.state === 'working')
    $('actions').hidden = !f.edit_sha && !hold
    $('switchMode').textContent = modes.get(file) ? '인쇄 보기' : '편집 보기'
    $('pagesButton').hidden = !on
    $('pick').hidden = on || hold
    $('editToggle').textContent = on ? '문구 검색' : '직접 편집'
    controls()
    if (!on && !hold) {
      if (key) clear()
      $('workspace').hidden = true
      return false
    }
    $('workspace').hidden = false
    $('empty').hidden = $('paper').hidden = $('message').hidden = true
    $('stamp').textContent =
      f.kind.toUpperCase() + ' · ' + (f.kind === 'hwpx' ? 'rhwp' : '브라우저') + ' 편집'
    if (editing && state.edit_sha !== editing.sha && !pending) {
      $('inlineNote').textContent = '버전 변경 · 입력을 복사한 뒤 취소하세요.'
    }
    if (on && !busy() && key !== f.edit_sha) {
      if (key && $('follow').checked) {
        const change = Array.from(sheets.querySelectorAll('.live-change')).at(-1)
        if (change) positions.set(i, Number(change.parentElement.dataset.page))
      }
      clear()
      key = f.edit_sha
      notify('문서를 여는 중…')
      const token = version
      load(i, key, f.kind, wanted, token).catch((e) => {
        if (version === token) fallback(e)
      })
    }
    scale(modeName, factor)
    return true
  }
  window.addEventListener('doc-stream', ({ detail: d }) => {
    controls()
    if (!visible()) return
    for (const el of sheets.querySelectorAll('.live-change')) el.remove()
    if (d?.file !== file || !d.id) return
    const button = [...sheets.querySelectorAll('.hotspot')].find((b) =>
      b.getAttribute('aria-label').startsWith('편집 ' + d.id + ' '),
    )
    if (!button) return
    if (editing && editing.item.id === d.id && editing.field.value === editing.item.text && !pending)
      finish()
    const overlay = document.createElement('span')
    overlay.className = 'live-change'
    overlay.textContent = d.text
    Object.assign(overlay.style, {
      top: button.style.top,
      left: button.style.left,
      width: button.style.width,
    })
    button.parentElement.append(overlay)
    if ($('follow').checked && !editing) button.scrollIntoView({ block: 'nearest' })
  })
  window.addEventListener('doc-proof', ({ detail: { file: i, draft, page } }) => {
    clearTimeout(proofTimer)
    const serial = ++proofSerial
    if (!draft?.text?.startsWith('# ')) return
    proofTimer = setTimeout(async () => {
      if (!page.isConnected || file !== i || !formats[state?.kind]) return
      const kind = state.kind
      let proof
      try {
        const [module, raw] = await Promise.all([
          import('./' + formats[kind] + '.js'),
          post('proof', { file: i }, true),
        ])
        if (!page.isConnected || serial !== proofSerial) return
        proof = await module.open(raw, kind)
        const fragment = document.createDocumentFragment()
        for (let j = 0; j < Math.min(8, proof.count); j++) {
          const { element } = await proof.page(j, [])
          if (!page.isConnected || serial !== proofSerial) return
          element.setAttribute('aria-label', '초안 ' + (j + 1) + '쪽')
          fragment.append(element)
        }
        if (proof.count > 8) return
        page.classList.add('proof')
        page.replaceChildren(fragment)
        $('stamp').textContent = draft.id + ' · 저장 전 ' + proof.count + '쪽'
        if ($('follow').checked)
          $('empty').parentElement.scrollTop = $('empty').parentElement.scrollHeight
      } catch {
        /* Keep live text while an incomplete table cannot be composed. */
      } finally {
        proof?.close()
      }
    }, 400)
  })
  return {
    init,
    sync,
    visible,
    busy,
    scale,
    go,
    position: () => focus,
    close() {
      clearTimeout(proofTimer)
      clear()
      $('workspace').hidden = true
    },
  }
}
