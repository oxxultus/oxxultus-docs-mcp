'use strict'
const $ = (id) => document.getElementById(id)
const stage = document.querySelector('main')
const bridge = globalThis.oxxDocumentBridge
const positions = [],
  seen = [],
  lastModes = []
const labels = {
  ready: '실시간',
  waiting: '저장 대기',
  working: '갱신 중',
  error: '확인 필요',
  offline: '연결 끊김',
  end: '종료',
}
let files = [],
  active = 0,
  fit = bridge ? 'width' : 'page',
  factor = 1,
  current = '',
  painted = '',
  stopped = false,
  failures = 0,
  lastState = ''
const selected = () => files[active]
const editor=bridge ? null : window.documentEditor?.($)
const workspace = bridge ? null : window.documentWorkspace?.($, editor, () => {
  lastState = ''
  display()
})
function scale() {
  if (workspace?.visible()) return workspace.scale(fit, factor)
  const item = selected()?.pages[positions[active]]
  if (!item || !$('paper').firstChild) return
  const gap = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--gap'))
  const [w, h] = item
  const base = Math.max(80, stage.clientWidth - 2 * gap) / w
  const ratio = fit === 'page' ? Math.min(base, (stage.clientHeight - 2 * gap) / h) : base * factor
  const width = Math.round(w * ratio),
    height = Math.round(h * ratio)
  const obj = $('paper').firstChild
  Object.assign($('paper').style, { width: width + 'px', height: height + 'px' })
  Object.assign(obj.style, { width: '100%', height: '100%' })
  $('fit').textContent = fit === 'page' ? '한 쪽' : factor === 1 ? '폭 맞춤' : Math.round(factor * 100) + '%'
  $('minus').disabled = fit === 'page' || factor <= 0.5
  $('plus').disabled = factor >= 3
}
function display(reset = false) {
  const f = selected()
  if (!f || stopped) return
  editor?.sync(active, f)
  const wanted = positions[active] ?? 0
  const n = f.pages.length,
    i = (positions[active] = Math.max(0, Math.min(positions[active] || 0, n - 1)))
  const time = f.updated
    ? new Date(f.updated).toLocaleTimeString('ko-KR', {
        hour12: false,
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      })
    : ''
  if ($('file').selectedIndex !== active) $('file').value = active
  if ($('name').textContent !== f.name) {
    $('name').textContent = f.name
    $('name').parentElement.title = f.name
    document.title = f.name + ' · 미리보기'
  }
  $('stamp').textContent = f.kind.toUpperCase() + (time ? '  ·  ' + time + ' 반영' : '')
  const mode =
    f.mode === 'direct'
      ? f.kind === 'xlsx'
        ? '셀 미리보기'
        : '빠른 보기'
      : f.mode === 'print'
        ? '인쇄 배치'
        : ''
  if (mode) $('stamp').textContent += ' · ' + mode
  $('status').textContent = labels[f.state]
  $('status').dataset.state = f.state
  if (workspace?.sync(active, f, wanted, fit, factor)) {
    current = painted = ''
    positions[active] = wanted
    return
  }
  $('prev').disabled = i === 0
  $('next').disabled = i >= n - 1
  if (document.activeElement !== $('page')) $('page').value = n ? i + 1 : '–'
  $('total').textContent = n || '–'
  $('page').disabled = !n
  const old = n && ['error', 'waiting'].includes(f.state)
  const warning = f.state === 'ready' && f.message
  $('message').hidden = !old && !warning
  if (warning) $('message').textContent = f.message
  if (old)
    $('message').textContent = '최근 정상본을 표시 중입니다. ' + (f.message || '다음 저장을 기다립니다.')
  $('pick').disabled = !n || painted !== current || f.state !== 'ready'
  $('paper').hidden = !n
  $('empty').hidden = !!n
  if (!n) {
    clearPick()
    current = painted = ''
    $('paper').replaceChildren()
    if (editor?.renderWaiting()) return
    $('empty').textContent =
      f.state === 'error'
        ? f.message
        : f.state === 'waiting'
          ? '파일이 저장되면 여기에 표시합니다.'
          : '문서를 불러오고 있습니다.'
    return
  }
  const key = [active, i, f.pages[i][2]].join('/')
  if (key !== current) {
    clearPick()
    const el = document.createElement('img')
    el.title = f.name + ' ' + (i + 1) + (f.kind === 'pptx' ? '번 슬라이드' : '쪽')
    el.alt = el.title
    el.tabIndex = -1
    el.onerror = () => {
      if (current === key && !stopped) {
        current = ''
        lastState = ''
        $('message').textContent = '쪽을 표시할 수 없어 다시 불러옵니다.'
        $('message').hidden = false
      }
    }
    // Keep the last good frame visible until its replacement is decoded.
    el.onload = () => {
      if (current !== key || stopped) return
      painted = key
      $('pick').disabled = selected().state !== 'ready'
      $('paper').replaceChildren(el)
      scale()
    }
    current = key
    $('pick').disabled = true
    if (!$('paper').firstChild) $('paper').append(el)
    if (bridge)
      bridge('page/' + key)
        .then(({ mime, data }) => {
          if (current === key && !stopped) el.src = 'data:' + mime + ';base64,' + data
        })
        .catch(el.onerror)
    else el.src = 'page/' + key
  }
  scale()
  if (reset) stage.scrollTo(0, 0)
}
const paper = $('paper'),
  pick = $('pick'),
  hint = $('hint')
let anchor = null,
  rect = null,
  mark = null
function clearPick() {
  if (mark && !anchor)
    setRegion(null).catch(() => {
      hint.textContent = '영역을 지우지 못했습니다.'
    })
  anchor = rect = null
  mark?.remove()
  mark = null
  paper.classList.remove('picking')
  pick.setAttribute('aria-pressed', 'false')
  hint.textContent = '수정할 부분을 표시할 수 있습니다.'
  pick.lastChild.nodeValue = '영역 지정'
}
async function setRegion(value) {
  if (bridge) return bridge('select', value)
  const r = await fetch('select', {
    method: 'POST',
    headers: { 'X-Preview': 'select' },
    body: JSON.stringify(value),
  })
  if (!r.ok) throw Error()
}
pick.onclick = () => {
  if (mark || paper.classList.contains('picking')) {
    clearPick()
    return
  }
  paper.classList.add('picking')
  pick.setAttribute('aria-pressed', 'true')
  pick.lastChild.nodeValue = '지정 취소'
  hint.textContent = '개체를 클릭하거나 수정할 영역을 드래그하세요.'
}
function point(e) {
  const r = paper.getBoundingClientRect()
  return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height].map((n) =>
    Math.min(1, Math.max(0, n)),
  )
}
paper.onpointerdown = (e) => {
  if (!paper.classList.contains('picking') || !e.isPrimary || e.button !== 0) return
  e.preventDefault()
  paper.setPointerCapture(e.pointerId)
  anchor = point(e)
  rect = null
  mark?.remove()
  mark = document.createElement('div')
  mark.className = 'selection'
  paper.append(mark)
  paper.onpointermove(e)
}
paper.onpointermove = (e) => {
  if (!anchor) return
  const [x, y] = point(e),
    [u, v] = anchor
  const a = Math.min(x, u),
    b = Math.min(y, v),
    w = Math.abs(x - u),
    h = Math.abs(y - v)
  rect = [a, b, Math.max(x, u), Math.max(y, v)]
  Object.assign(mark.style, {
    left: a * 100 + '%',
    top: b * 100 + '%',
    width: w * 100 + '%',
    height: h * 100 + '%',
  })
}
paper.onpointercancel = clearPick
paper.onpointerup = async (e) => {
  if (!anchor) return
  paper.onpointermove(e)
  anchor = null
  if (rect[2] - rect[0] < 0.006 || rect[3] - rect[1] < 0.006) {
    const [x,y]=point(e)
    rect=[Math.max(0,x-0.015),Math.max(0,y-0.015),Math.min(1,x+0.015),Math.min(1,y+0.015)]
    Object.assign(mark.style,{left:rect[0]*100+'%',top:rect[1]*100+'%',width:(rect[2]-rect[0])*100+'%',height:(rect[3]-rect[1])*100+'%'})
  }
  const key = current
  paper.classList.remove('picking')
  try {
    await setRegion({ key, box: rect })
    if (key === current && mark) {
      hint.textContent = '채팅에서 “이 부분을 수정해 줘”라고 요청하세요.'
      pick.lastChild.nodeValue = '선택 해제'
    }
  } catch {
    clearPick()
    hint.textContent = '영역을 다시 지정해 주세요.'
  }
}
function go(i) {
  if (workspace?.visible()) return workspace.go(i)
  positions[active] = i
  display(true)
}
function zoom(by) {
  if (fit === 'page' && by > 0) factor = 1
  else factor = Math.min(3, Math.max(0.5, factor + by))
  fit = 'width'
  scale()
}
window.addEventListener('doc-stream', ({ detail }) => {
  const i = detail?.file
  if (!files[i] || i === active || !$('follow').checked || workspace?.busy() || editor?.busy(false)) return
  active = i
  display(true)
})
$('file').onchange = (e) => {
  if(workspace?.busy() || editor?.busy()){ e.target.value=active;return }
  active = Number(e.target.value)
  display(true)
}
const position = () => workspace?.visible() ? workspace.position() : positions[active]
$('prev').onclick = () => go(position() - 1)
$('next').onclick = () => go(position() + 1)
$('plus').onclick = () => zoom(0.25)
$('minus').onclick = () => zoom(-0.25)
$('fit').onclick = () => {
  fit = fit === 'width' && factor === 1 ? 'page' : 'width'
  factor = 1
  scale()
  stage.scrollTo(0, 0)
}
$('page').onfocus = (e) => e.target.select()
$('page').onkeydown = (e) => {
  if (e.key === 'Enter') e.target.blur()
  if (e.key === 'Escape') {
    e.target.value = position() + 1
    e.target.blur()
  }
}
$('page').onblur = (e) => {
  const n = (parseInt(e.target.value, 10) || 1) - 1
  go(n)
}
document.addEventListener('keydown', (e) => {
  if (
    stopped ||
    !selected() ||
    $('confirm').open ||
    e.metaKey ||
    e.ctrlKey ||
    e.altKey ||
    ['SELECT', 'INPUT','TEXTAREA','BUTTON'].includes(e.target.tagName)
  )
    return
  const action = {
    ArrowLeft: 'prev',
    ArrowRight: 'next',
    '+': 'plus',
    '=': 'plus',
    '-': 'minus',
    0: 'fit',
  }[e.key]
  if (action) {
    e.preventDefault()
    $(action).click()
  }
})
new ResizeObserver(scale).observe(stage)
$('stop').onclick = () => {
  if(workspace?.busy() || editor?.busy())return
  $('confirm').returnValue = ''
  $('confirm').showModal()
}
$('confirm').onclose = async () => {
  if ($('confirm').returnValue !== 'stop') return
  stopped = true
  workspace?.close()
  editor?.close()
  try {
    await (bridge ? bridge('close') : fetch('close', { method: 'POST', headers: { 'X-Preview': 'stop' } }))
  } catch {}
  $('paper').replaceChildren()
  $('paper').hidden = true
  $('message').hidden = true
  $('empty').textContent = '미리보기를 종료했습니다.'
  $('empty').hidden = false
  $('status').textContent = labels.end
  $('status').dataset.state = 'end'
  document.querySelectorAll('button,input,select').forEach((el) => (el.disabled = true))
}
async function poll() {
  if (stopped) return
  try {
    let state
    if (bridge) state = (await bridge('state')).data
    else {
      const response = await fetch('state', { cache: 'no-store', signal: AbortSignal.timeout(5000) })
      if (!response.ok) throw Error()
      state = await response.text()
    }
    if (stopped || (!failures && state === lastState)) return
    const data = JSON.parse(state)
    const first = !files.length
    let focus = -1,
      latest = 0
    files = data.files
    failures = 0
    if (first) workspace?.init(files,data.initial)
    if (first) {
      files.forEach((f, i) => $('file').add(new Option(f.name, i)))
      if (files.length === 1) {
        $('file').disabled = true
        document.querySelector('.chev').hidden = true
      }
    }
    files.forEach((f, i) => {
      if ((!f.pages.length && f.mode !== 'browser') || f.revision === seen[i]) return
      if (!seen[i]) positions[i] = i === 0 ? data.initial - 1 : 0
      const settled = f.mode === 'print' && lastModes[i] === 'direct'
      lastModes[i] = f.mode
      if (!settled && (seen[i] || (!first && f.newFile)) && $('follow').checked && f.revision > latest) {
        latest = f.revision
        focus = i
        if (f.changed.length > 0 && f.changed.length < f.pages.length) positions[i] = f.changed.at(-1) - 1
      }
      seen[i] = f.revision
    })
    if(workspace?.busy() || editor?.busy(false))focus=-1
    if (focus >= 0) active = focus
    display(focus >= 0)
    lastState = state
  } catch {
    if (!stopped && ++failures >= 2) {
      $('status').textContent = labels.offline
      $('status').dataset.state = 'error'
      $('message').hidden = false
      $('message').textContent = '연결이 끊겼습니다. 미리보기를 다시 열어 주세요.'
    }
  } finally {
    if (!stopped) setTimeout(poll, failures > 2 ? 6000 : document.hidden ? 5000 : bridge ? 2000 : 250)
  }
}
poll()
