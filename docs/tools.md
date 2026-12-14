# 작업별 도구 안내

[설치](installation.md) · [구현 범위](compatibility.md) · [모듈 구조](architecture.md)

2.3은 문서 도구 73개와 미리보기·편집 도구 5개를 등록한다. 아래 예시는 각 도구에 보내는 `arguments`다. `/work`는 기존 작업 폴더의 절대 경로로 바꾼다. Windows에서는 `C:/Docs/`와 같은 경로를 사용할 수 있다. 페이지·행·열 번호는 1부터, `offset`은 0부터 시작한다.

## 데이터로 문서 만들기

`read_data`로 Excel, CSV, TSV, JSON의 열과 값을 읽는다. Excel 범위는 A1 형식이다. 계산된 값이 파일에 남아 있지 않으면 빈 값으로 보일 수 있다. 필요하면 `formulas: true`로 수식 자체를 확인한다.

`create_document`는 `title`과 `data` 또는 `title`과 `sections`를 받는다. 아래 예시는 외부 파일 없이 바로 만든다.

```json
{
  "output": "/work/납품현황.pptx",
  "title": "납품 현황",
  "sections": [
    {
      "heading": "품목별 수량",
      "paragraphs": ["총 5대 중 서버 2대와 스위치 3대를 납품했습니다."],
      "data": [["품목", "수량"], ["서버", 2], ["스위치", 3]]
    }
  ]
}
```

실제 값을 가져올 때 `data`에 `{"path":"/work/목록.xlsx","sheet":"장비","range":"A1:B3"}`를 넣는다. 출력 확장자로 DOCX·XLSX·PPTX·HWPX를 선택한다. Excel은 절마다 워크시트를 만든다.

| 작업 | 도구 |
|---|---|
| 헤더로 형식 판정, 파일 속성, 구조별 본문 | `detect_format` · `parse_metadata` · `parse_chunks` |
| 표 값 추출, Markdown 사본 | `extract_tables` · `export_markdown` |
| 눈에 보이는 개인정보·지정 문자열 치환 | `mask_text` |
| 로컬 이미지 삽입, Excel·PPT 차트 추가 | `add_image` · `add_chart` |
| PDF 사본 만들기 | `export_pdf` |

`mask_text`는 일부 패턴과 입력한 문자열을 처리한다. 메타데이터·이미지·주석·숨은 내용에 원문이 남을 수 있다. 차트는 첫 행을 계열 이름, 첫 열을 범주로 사용한다. 나머지는 실제 숫자여야 한다.

## 양식 수정

`copy_template`은 DOCX·PPTX·XLSX·HWPX를 같은 형식의 새 경로에 그대로 복사한다. `{"path":"/work/양식.docx","output":"/work/작성본.docx"}`에 원본 검사 결과의 `source_sha256`을 추가하면 버전도 검증한다. 기존 출력은 덮어쓰지 않는다.

1. `inspect_document`로 ID·본문·해시를 조회한다. `parse_form`으로 자리표시자와 레이블 후보를 확인한다.
2. `fill_template`에 `fields`·`labels`·`table`을 전달한다. 단순 표는 `expand_table` 또는 `table.grow`로 확장한다. [형식별 제한과 예제](tables.md)를 참고한다.
3. `edit_document`로 정확한 ID를 지정한다. `before`로 종전 값을 확인하고 `find`로 해당 문단 안에서 한 번만 등장하는 문구를 선택할 수 있다. `format_targets`는 글자 크기·굵기·색상을 바꾸고 HWPX에서 [글꼴 이름](hangul.md#서식-재사용과-점검)도 지정한다.

```json
{
  "path": "/work/양식.pptx",
  "output": "/work/작성본.pptx",
  "changes": [
    {"id": "slide1/table1/R2C1/p1", "before": "품목 입력", "value": "서버"},
    {"id": "slide1/table1/R2C2/p1", "before": "", "value": 2}
  ]
}
```

ID는 실제 조회 결과를 사용한다. 원본 검사에는 `source_sha256`을 추가한다. 첫 저장에는 새 파일명이 필요하다. 같은 세션에서 만든 파일을 갱신할 때는 직전 결과의 `sha256`을 `expected_sha256`으로 전달한다. 다른 앱에서 저장했다면 다시 읽은 뒤 새 사본을 만든다.

## Word와 Excel

- `insert_word_paragraphs`는 DOCX 본문·표 문단의 `id`와 `source_sha256`, `position`(`before` 또는 `after`), 문자열 배열 `paragraphs`를 받는다. 문단과 최초 글자 모양을 따라 새 문단을 만든다. 삽입 후 ID를 다시 조회한다.
- `add_formula`는 Excel 빈 셀에 지정 범위의 집계 수식을 넣는다. 예를 들어 `{"path":"/work/장비.xlsx","output":"/work/집계.xlsx","sheet":"장비","cell":"B9","range":"B2:B8","operation":"SUM"}`을 사용한다. 계산은 수식을 지원하는 앱에서 수행한다.
- 글자·셀 단위 편집과 달리 이미지·차트 추가는 라이브러리가 문서 패키지를 다시 저장한다. 특수 개체가 있는 양식은 사본에서 확인한다.

## PowerPoint

`inspect_document`에 `query: "ppt/"`를 주면 발표자 노트와 슬라이드 마스터·레이아웃의 문단 ID를 찾을 수 있다. 각각 `ppt/notesSlides/`, `ppt/slideMasters/`, `ppt/slideLayouts/`로 범위를 좁힌다. 파일 번호는 슬라이드 표시 순서와 다를 수 있다. `edit_document`에 조회한 `id`, 원래 문구 `before`, 수정할 `value`를 함께 넣는다. 마스터나 레이아웃을 수정하면 이를 공유하는 모든 슬라이드에 적용된다.

`inspect_slides`에서 `slide2/shape7`처럼 도형 ID를 얻는다. 글자 넘침과 겹침은 검토 후보이며 배경과 장식의 의도된 겹침도 포함할 수 있다. `edit_slides`의 위치와 크기 단위는 왼쪽 위 기준 mm다.

```json
{
  "path": "/work/두장.pptx",
  "output": "/work/세장.pptx",
  "order": [1, 2, 2],
  "changes": [
    {"op": "add", "slide": 3, "kind": "text", "text": "참고 자료", "x": 15, "y": 12, "width": 70, "height": 14}
  ]
}
```

`order`는 원래 쪽 번호를 사용하고 `changes`는 재배열 후 번호를 사용한다. 생략된 장표는 삭제되므로 `allow_delete`가 필요하다. 복합 개체가 포함된 장표의 복제는 제한된다. `set`·`copy`·`delete`·`fit`은 도형 ID를 사용한다. 글자 서식을 유지할 때는 문단 ID로 `edit_document`를 사용한다.

## 한글

| 작업 | 도구 |
|---|---|
| HWP ↔ HWPX 사본 변환 | `convert_hangul` |
| 누름틀·이름 셀 조회 및 채우기 | `inspect_hwpx_fields` · `fill_hwpx_fields` |
| 메모·인장 이미지, 간단한 공문 점검 | `add_hwpx_memo` · `stamp_hwpx` · `lint_hwpx` |
| 예시 문구의 글자 모양 및 정렬 | `inspect_hwpx_style` · `apply_hwpx_style` |
| 기관 양식 등록과 규칙 확인 | `build_agency_pack` · `agency_pack_info` · `writing_guide` |

[한글 양식과 기관별 규칙](hangul.md)에서 적용 범위를 확인한다.

## PDF

| 작업 | 도구 |
|---|---|
| 폴더 목록, 원본 해시, 쪽 수·필드·크기 | `list_pdfs` · `get_pdf_identity` · `get_pdf_info` |
| 단어 좌표, 문구 검색, 구조 점검, 화면·본문 비교 | `read_pdf_layout` · `search_pdf_text` · `inspect_pdf_accessibility` · `compare_pdfs` |
| 병합·회전·순서 변경, 구간별 ZIP, 속성 편집 | `assemble_pdf` · `split_pdf` · `set_pdf_metadata` |
| AcroForm 조회·입력·필수값 확인 | `read_pdf_fields` · `fill_pdf` · `validate_required_fields` |
| 양식 값 저장·재사용 | `save_profile` · `load_profile` · `list_profiles` · `fill_with_profile` |
| 입력란·서명 위치 후보 | `detect_form_boxes` · `detect_signature_zones` |
| 정적 양식·문구·체크 표시 | `fill_flat_form` · `apply_text` · `apply_checkmark` |
| 빈 서명란, 여러 서명란 준비, 승인된 이미지 배치 | `add_signature_field` · `prepare_signing_packet` · `apply_signature` |
| 양식 값 CSV 저장, 여러 부 작성 | `extract_to_csv` · `bulk_fill_from_csv` |

`.profile.json`에 입력값이 평문으로 저장된다. 이미 전자서명된 PDF의 편집은 거부한다. 정적 텍스트를 그리는 작업과 실제 양식 필드를 바꾸는 작업을 구분한다. [PDF 양식 예제](pdf-forms.md)를 참고한다.

## PDF 원문 대조

`create_extraction_workspace`에 `{"path":"/work/원본.pdf","output":"/work/확인.extraction.json","fields":["품목","수량"]}`을 전달한다. 이후 `path`에는 원본 PDF, `workspace`에는 방금 만든 JSON의 절대 경로를 지정한다. 다른 PDF로 바뀌면 작업을 거부한다.

1. `read_extraction_chunk`로 해당 `page`의 텍스트를 읽는다. 스캔 이미지만 있는 쪽의 OCR 결과는 이 문자 대조에 사용할 수 없다.
2. `submit_extraction_proposal`에 `proposal`과 새 `output`을 넣는다. 예를 들어 `{"field":"수량","page":2,"value":"12","quote":"납품 수량 12대"}`를 제안한다. 이어지는 호출에는 새로 저장한 JSON을 지정한다.
3. `inspect_extraction_state`와 `read_extraction_workspace`로 누락된 필드와 후보를 확인한다. `verify_extraction_proposal`은 한 필드, `verify_extraction_batch`는 여러 필드의 원문 일치를 검사한다.
4. `review_extraction_workspace`의 앞뒤 문맥을 직접 대조한다. `verify_table_proposal`은 원본 해시와 쪽·표·행·열로 해당 셀을 다시 추출한다.

문자열이 들어 있다는 사실만으로 수치의 의미나 단위가 일치하지는 않는다. 예를 들어 ‘12’는 ‘120’ 안에도 있다. 제출 전 문맥과 열 이름까지 확인한다. 파일에는 인용문이 평문으로 남는다.

## 검수와 미리보기

- `compare_documents`로 같은 형식의 본문 차이를 보고 `validate_document`로 패키지와 미입력 항목을 확인한다. `render_page`로 전체 페이지나 지정 영역을 보고 `ocr_page`로 이미지의 글자를 읽는다.
- `open_document_preview`는 저장 예정 파일을 포함해 1~8개의 경로를 받는다. 파일당 100MB·150쪽까지 표시하며 20분간 패널 조회가 없으면 종료된다. 입력 도중의 키 동작은 전송하지 않는다.
- T3는 `preview_status` 확인 → 작업본에 대해 `open_document_preview` 호출(`surface: "t3", editable: true`) → 비공개 `target`을 `preview_open`으로 열기 순서다. 새 작업본은 먼저 초안 전송을 시작한다. 이전 절을 포함해 다시 생성할 때는 최신 `expected_sha256`을 전달한다. 기존 패널이 있으면 재사용한다.
- 편집 보기에서 HWPX는 rhwp, DOCX·PPTX·XLSX는 브라우저용 OOXML 엔진으로 표시한다. Excel은 28행·10열 단위로 나누며 수식을 재계산하지 않는다. 인쇄 보기에서는 페이지 이미지를 사용한다. 글꼴·줄바꿈·병합·차트와 실제 인쇄 쪽 수는 다를 수 있다.
- `get_preview_selection`은 편집 보기에서 클릭한 `target.id`, `target.text`, `page`, `source_sha256`을 반환한다. 인쇄 보기에서는 선택 영역의 이미지·쪽·좌표를 반환한다. PPT는 도형·표 셀 후보와 원본 해시를 함께 확인한다. 파일이 바뀌면 다시 선택한다. 선택만으로 수정이나 서명에 동의한 것으로 판단하지 않는다.
- `preview_data`는 MCP Apps 위젯이 세션 상태와 페이지를 읽고 선택·종료하는 내부 도구다. 클라이언트에서 직접 호출할 필요가 없다.

## T3 직접 편집과 작성 중계

작업본 경로로 `open_document_preview`를 먼저 호출한다. 같은 MCP 세션의 `copy_template`, `create_document`, `convert_hangul` 또는 `edit_document`가 그 경로에 새 파일을 저장하면 편집 권한이 생긴다. 원본이나 다른 세션의 기존 파일은 읽기 전용이다. 경로를 안다고 해서 편집 권한이 생기지 않는다.

페이지의 문단·도형 문구·표 셀을 클릭한다. 위치가 불명확한 중복 문구, Word 머리글·바닥글, 회전한 PPT 문구는 직접 선택이 제한된다. 대상이 2만 개 또는 합계 400만 자를 넘으면 **문구 검색**을 사용한다. 입력한 내용은 **저장** 또는 Ctrl/⌘ + Enter로 반영한다. **되돌리기**는 저장 전 입력만 취소한다. 다른 편집으로 버전이 달라지면 덮어쓰지 않는다. 작업본을 다시 읽어 수정할 부분을 확인한다. Excel 수식 셀과 HWP·PDF 원본은 직접 수정하지 않는다. 한글 원본은 HWPX로 변환하여 편집하고 HWP가 필요하면 새 파일로 변환한다.

저장 이력은 입력칸 밖에서 Ctrl/⌘ + Z로 되돌리고 Ctrl/⌘ + Shift + Z로 복원한다. AI는 `document_history`에 `view_id`, `file`(0부터), `phase`(`undo` 또는 `redo`), 최신 `expected_sha256`을 전달한다. 패널 전체에 최대 40개 버전과 60 MiB를 보관한다. 단일 파일이 한도를 넘으면 해당 이력을 비운다. 세션이 종료되면 이력도 사라진다.

### 저장 전 초안

T3에서 새 DOCX·PPTX·XLSX·HWPX의 출력 경로를 열면 `stream_document_text`로 작업명과 초안을 먼저 표시할 수 있다. `editable: true`가 필요하다. 원본, HWP, PDF, MCP Apps에는 이 모드를 제공하지 않는다. 제목은 `# `, 절 제목은 `## `, 문단과 행은 줄바꿈, 표의 셀은 탭으로 구분한다. 사용자에게 공개할 작업명과 실제 문서 내용만 전송한다.

아래 예제에서 `call`은 도구의 구조화된 결과를 반환한다. `parts`는 클라이언트가 작성 중인 문구를 순서대로 제공하는 비동기 이터레이터다.

```js
const send = args => call('stream_document_text', { view_id, file: 0, ...args })
let draft = await send({ phase: 'draft', id: '장비 목록 확인' })
const title = '장비 검토 보고서'
draft = await send({ ...draft, phase: 'append', id: '제목 작성', text: '# ' + title + '\n' })
for await (const text of parts) {
  if (!text) continue
  draft = await send({ ...draft, phase: 'append', id: '본문 작성', text })
}
await send({ ...draft, phase: 'create' })
```

`draft`와 `append`는 출력 경로를 변경하지 않는다. 제목부터 입력하면 400ms 동안 새 조각이 없을 때 임시 문서로 조판하고 즉시 임시 파일을 삭제한다. 최대 8쪽까지 미리 표시한다. `create`는 같은 규칙으로 초안을 저장한다. 작업명만 바꿀 때는 `id`와 빈 `text`를 보낸다. 문서 생성 또는 양식 작성 도구에 같은 내용을 구조화해 전달하면 첫 저장 후 동일 탭에서 실제 페이지로 전환한다. 저장 전 초안에는 `commit`을 쓸 수 없다. 버리려면 직전 응답과 함께 `phase: "cancel"`을 보낸다. 한 패널에 초안 한 개, 최대 32,767자이며 5분간 입력이 없으면 사라진다. 클라이언트가 문구를 전송하지 않으면 출력이 표시되지 않는다.

### 저장한 작업본 수정

`stream_document_text`는 DOCX·PPTX·XLSX·HWPX의 한 문단이나 셀을 교체한다. T3에서 `editable: true`로 연 작업본의 `view_id`와 `inspect_document`에서 반환된 ID, SHA-256을 사용한다. `file`은 0부터 시작하고 기본값은 0이다. 주소와 비공개 키는 모델에 전달하지 않는다.

아래에서 `call`은 MCP 응답의 `structuredContent`를 반환하며 `pieces`는 작성 중인 텍스트의 비동기 스트림이다. 첫 조각부터 최종 문구 전체를 순서대로 보낸다.

```js
const stream = args => call('stream_document_text', { view_id, file: 0, ...args })
let cursor = await stream({ phase: 'start', id, expected_sha256: sha256 })
try {
  for await (const text of pieces) {
    if (text) cursor = await stream({ ...cursor, phase: 'append', text })
  }
  const saved = await stream({ ...cursor, phase: 'commit' })
  console.log(saved.sha256)
} catch (error) {
  await stream({ ...cursor, phase: 'cancel' }).catch(() => {})
  throw error
}
```

`append`는 매번 직전 응답의 `stream_id`와 `sequence`를 받는다. 순서를 벗어난 조각은 거부한다. 작성 중인 문구는 사이드바에서 바로 보이고 `commit` 때만 파일에 저장된다. 취소하거나 5분간 입력이 없으면 임시 문구가 사라진다. 창마다 동시에 한 항목, 항목당 최대 32,767자를 지원한다. 클라이언트가 완성된 도구 호출만 보낼 경우, 호출 사이에 생성 중인 모델 토큰은 볼 수 없다. 일반 저장은 이전처럼 페이지 단위로 갱신된다.
