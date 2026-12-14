# 모듈 구조와 변경 절차

[첫 화면](../README.md) · [도구 목록](tools.md)

MCP 서버는 하나다. Node.js가 클라이언트 연결과 입력 계약을 관리하고, 각 문서 요청을 별도 Python 프로세스에 전달한다. 미리보기 프로세스는 첫 저장 전부터 패널 세션 동안 유지된다.

```text
server.mjs
├─ actions.mjs → document.py → core/registry.py
│  ├─ core/                  입력·저장·공통 작성·검수
│  ├─ templates/             편집 ID·자리표시자·표
│  └─ formats/
│     ├─ word/               DOCX 문단·머리글·바닥글
│     ├─ excel/              XLSX 범위·셀·수식·차트
│     ├─ powerpoint/         PPTX 슬라이드·도형·좌표·차트
│     ├─ hangul/             HWPX 필드·기관 양식·HWP 변환
│     └─ pdf/                페이지·양식·분석·근거 대조
└─ preview.mjs → preview/    패널·MCP Apps·선택 영역
```

## 수정하려는 동작으로 파일 찾기

| 변경 대상 | 소유 모듈 |
|---|---|
| 도구 인수와 설명 | 각 패키지의 `tools.mjs`, PDF는 작업별 `*-tools.mjs` 포함. 공통 입력 타입은 [core/schemas.mjs](../core/schemas.mjs) |
| 도구 이름과 읽기·쓰기 구분 | 각 패키지 `__init__.py`의 `READERS`·`WRITERS`. [레지스트리](../core/registry.py)가 중복을 검사하고 호출할 때 구현을 불러온다. |
| 신규 작성·이미지 삽입·차트 | [공통 검사](../core/compose.py) 후 형식별 `write.py`가 처리한다. Excel과 PowerPoint만 차트를 지원한다. |
| 문서 내부 대상과 서식 | Word·한글·PPT의 `targets.py`, Excel의 [cells.py](../formats/excel/cells.py), 네 형식 각각의 `style.py` |
| 양식 탐색·값 교체·표 확장 | [patch.py](../templates/patch.py), [forms.py](../templates/forms.py), [tables.py](../templates/tables.py). 공통 XML 연산은 [core/xml.py](../core/xml.py)에 둔다. |
| 특정 형식 전용 기능 | [Word 문단](../formats/word/paragraphs.py), [Excel 범위](../formats/excel/read.py), [PPT 배치](../formats/powerpoint/layout.py), [한글 기관 서식](../formats/hangul/agency.py), [PDF 근거](../formats/pdf/extraction.py) |
| 경로·원본·동시 저장 보호 | [actions.mjs](../actions.mjs)의 세션 기록, [document.py](../document.py)의 원본 해시 검사, [core/files.py](../core/files.py)의 임시 파일·잠금·저장 |
| 렌더링·미리보기 | [core/rendering.py](../core/rendering.py), [native](../native), [preview/viewer.py](../preview/viewer.py), [preview/app.js](../preview/app.js), [widget.mjs](../widget.mjs) |

## 저장에서 화면 갱신까지

T3는 작업본이 생기기 전부터 경로를 감시한다. [뷰어](../preview/viewer.py)는 파일을 임시 디렉터리에 복사해 읽고, 결과를 게시하기 직전 파일의 수정 시각·크기·파일 식별자를 다시 확인한다. 패널은 보이는 동안 250ms 간격으로 상태를 읽으며 편집 보기에서는 작업본 해시가 바뀌면 문서를 다시 연다. 인쇄 보기에서는 이미지 해시가 바뀐 쪽을 교체한다. 이 주기는 전체 렌더링 시간과 다르다.

- [한글](../formats/hangul/render.mjs)은 rhwp Canvas를 사용하고 그릴 수 없는 쪽은 SVG 경로로 재시도한다. PDF는 PDFium으로 그린다.
- [Office 진입점](../preview/office.mjs)은 [Word](../formats/word/preview.mjs)·[PowerPoint](../formats/powerpoint/preview.mjs)·[Excel](../formats/excel/preview.mjs)로 분기한다. 세 모듈은 `@silurus/ooxml`로 파일을 읽고 [공통 Canvas](../core/canvas.mjs)에 그린다. 이 이미지 경로는 읽기 전용 및 인쇄 보기에 사용한다.
- Office 인쇄 엔진이 있으면 빠른 보기 후 1.6초 동안 변경이 없는 파일을 백그라운드에서 하나씩 처리한다. 두 경로의 이미지 차이는 수정으로 세지 않는다. 인쇄 배치가 늦게 끝나도 새 저장본이나 선택 중인 영역을 바꾸지 않는다. 빠른 보기가 실패하면 인쇄 엔진으로 재시도한다.

## T3 브라우저 편집기

[작업 화면](../preview/workspace.js)이 탭·쪽 이동·확대·입력창을 관리한다. [브라우저 요청 처리](../preview/browser.py)는 현재 세션의 작업본 해시를 확인하고 로컬 패널에 문서 바이트와 편집 가능한 ID를 별도로 보낸다. 편집 보기에서는 서버의 페이지 이미지 생성을 건너뛴다. 원본과 MCP Apps는 기존 이미지 경로를 사용한다.

- 각 형식의 `browser.mjs`가 같은 설치본의 WASM을 로드한다. [한글](../formats/hangul/browser.mjs)은 rhwp 좌표, [Word](../formats/word/browser.mjs)·[PPT](../formats/powerpoint/browser.mjs)·[Excel](../formats/excel/browser.mjs)은 [공통 Canvas](../core/browser-office.mjs)와 형식별 위치 정보를 사용한다. 대응이 불확실하면 클릭 대상을 만들지 않는다.
- [초안 파서](../preview/drafts.py)는 임시 조판과 `phase=create`에서 같은 입력을 사용한다. 작성 중에는 텍스트를 먼저 보여 주고, 400ms 동안 입력이 멈추면 임시 파일을 생성해 조판한다. 이전 조판 결과가 늦게 도착하면 폐기한다.
- [이력](../preview/history.py)은 패널 메모리에 작업본별로 보관한다. 복원 직전 현재 파일의 해시를 다시 확인한다. 첫 저장 전 상태로 돌아가 파일을 삭제하는 기능은 제공하지 않는다.

## T3 편집 권한과 이벤트

[세션 관리](../preview/live.mjs)는 현재 MCP가 만든 파일의 정규화된 경로와 해시만 기록한다. 편집 모드에서 뷰어를 열면 전용 키를 자식 프로세스의 표준 입력에 전달한다. 이 키는 브라우저에 노출하지 않는다. 저장 후 해당 해시로 편집 권한을 부여한다. 다른 프로그램이 바꾼 파일은 다시 승인하지 않는다.

[편집 처리](../preview/editing.py)는 문서 번호를 뷰어가 이미 등록한 경로에 매핑한다. [편집 화면](../preview/editor.js)은 임의 경로나 도구 이름을 보낼 수 없다. 새 파일은 작성 도구가 보내는 작업명과 초안을 메모리에 보관하고 서버 전송 이벤트(SSE)로 패널에 전달한다. 패널은 텍스트를 HTML로 실행하지 않고 제목, 문단과 표에 배치한다. 첫 저장에 성공하면 초안의 커서를 무효화하고 실제 페이지를 준비하는 동안 직전 초안을 보여 준다. 이 과정은 기존 파일에 편집 권한을 주지 않는다. 직접 저장과 AI 확정 모두 기존 편집 함수의 원문 비교, 해시 확인, 임시 파일 검증 및 원자적 교체를 거친다. 사용자 입력과 AI 변경이 충돌하면 입력을 보존하고 저장을 막는다. MCP Apps에는 편집 키를 발급하지 않는다.

## 도구 추가

1. 해당 형식의 패키지에 구현한다. 읽기는 `handler(args)`, 쓰기는 `handler(args, target)`으로 정의하고 결과 사전을 반환한다. 쓰기 함수는 공통 계층이 준 임시 `target`에만 기록한다.
2. 해당 패키지의 `__init__.py`에서 도구 이름과 `모듈.함수`를 연결한다. 같은 패키지의 `tools.mjs`에는 이름·설명·Zod 스키마·읽기 여부를 지정한다. 기존 그룹에 넣으면 서버 진입점을 바꿀 필요가 없다.
3. 형식별 모듈이 다른 형식의 내부 코드를 직접 가져오지 않게 한다. 여러 형식의 공통 흐름은 `core` 또는 `templates`로 올린다. [형식 목록](../formats/__init__.py)에 등록된 확장자만 작성 어댑터로 연결된다.
4. 기존 통합 시나리오에 성공·거부 조건과 저장 후 재열기 검사를 넣고 [도구 문서](tools.md)를 갱신한다. `npm run build` 후 `npm test`를 실행한다.

[계약 검사](../tests/contract.py)는 Python 처리 함수의 인수, 형식 어댑터와 패키지 간 직접 의존을 확인한다. [MCP 통합 검사](../tests/documents.test.mjs)는 등록된 이름과 읽기 전용 표시, 세션별 파일 보호, 미리보기 갱신·선택을 대조한다. 테스트는 합성 문서와 임시 디렉터리를 사용한다.

## 데이터 흐름과 제한

도구 입력 → 스키마 확인 → 세션의 최신 작업본 확인 → 원본 해시 검사 → 임시 파일 생성 → 압축 무결성 검사 → 잠금 안에서 다시 확인 → 저장 순으로 처리한다. `source_sha256`은 지정한 입력 파일을, `expected_sha256`은 갱신할 작업본을 검사한다. PDF 인용 검증은 작업 파일에 기록한 원본 해시를 별도로 확인한다.

파일 작업에는 운영체제의 사용자 권한이 적용된다. 디렉터리 격리 기능은 제공하지 않는다. 미리보기는 임의의 경로 토큰을 가진 루프백 주소를 사용한다. 이 주소나 작업 파일을 공개 저장소에 넣지 않는다. 미리보기 결과는 원본 앱의 조판과 다를 수 있다.
