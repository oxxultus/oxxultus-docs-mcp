# 설치와 연결

[첫 화면](../README.md) · [모듈 구조](architecture.md)

## 휴대용 패키지

1. Mac Apple Silicon 또는 Windows x64에 맞는 ZIP 하나를 최종 설치 폴더에 푼다. `runtime`, `node_modules`, `preview/dist`, `widget.html`이 함께 있어야 한다.
2. Mac은 `check.command`, Windows는 `check.cmd`로 내장 실행 환경과 문서 작업을 검사한다. 로컬 stdio 클라이언트가 필요하다.
3. Mac은 `configure.command`, Windows는 `configure.cmd`를 실행한다. 출력된 폴더의 설정 중 사용하는 클라이언트에 맞는 항목만 등록한다. 설치 위치가 바뀌면 설정을 다시 생성한다.
4. 기존 `oxxultus-docs` 등록을 교체하고 별도로 등록한 이전 문서 MCP는 사용하지 않는다. 이 도구는 다른 클라이언트 설정을 직접 변경하지 않는다. 새 세션에서 도구 78개와 `document_workflow`를 확인한다.

## 소스 설치 준비

| 환경 | 요구 사항 |
|---|---|
| 공통 | Git, Python 3.12, Node.js 22 이상, npm, curl, 쓰기 가능한 설치 폴더 |
| macOS | `swiftc`가 포함된 Xcode Command Line Tools. Python·LibreOffice·Node의 CPU 아키텍처를 맞춘다. |
| Windows x64 | 64비트 Python 및 Node. Office 렌더러를 빌드할 때 Zig와 64비트 LibreOffice가 필요하다. Zig 0.13.0을 기준으로 작성했다. |

소스 설치에는 패키지·글꼴·OCR 모델 다운로드가 필요하다. 설치 후 문서 처리는 로컬에서 실행한다. 다른 MCP나 클라우드 계정은 필요하지 않다.

## 소스 설치

[README의 명령](../README.md#시작하기)을 사용한다. `setup/bootstrap.py`는 저장소 안에 Python 가상환경을 만들고 npm 패키지를 설치한다. `npm run build`와 같은 빌드로 `widget.html`과 `preview/dist`의 형식별 번들 4개를 생성하고 Noto CJK 글꼴 및 필요한 OCR 데이터를 해시 확인 후 저장한다. macOS는 Vision, Windows는 한국어·영어 Tesseract를 사용한다.

`--office`는 LibreOffice의 설치 폴더를 받는다. 생략해도 T3에서 Word·PowerPoint의 빠른 보기와 Excel 셀 미리보기, 한글·PDF 렌더링을 사용할 수 있다. Office 문서의 인쇄 배치, MCP Apps 미리보기, 페이지 내보내기와 PDF 변환, 전체 통합 테스트에는 필요하다. 이 옵션으로 설치하면 필요한 라이브러리를 `runtime/native/office`로 복사한다.

업데이트할 때는 연결을 정지하고 Git 변경을 받은 다음 같은 설치 명령과 검사를 반복한다. 런타임 구성을 바꿀 때는 새 폴더에서 설치해 확인한 후 전환한다. macOS 소스 설치는 원래 Node 실행 파일을 연결하므로 해당 Node 설치를 유지한다. 폴더를 이동하면 가상환경과 경로 설정을 새로 만든다.

## 클라이언트에 등록

`node setup/config.mjs`는 절대 경로가 포함된 새 `connection-examples/local-*/` 폴더를 만든다. Windows 휴대용 패키지에서는 `configure.cmd`로 같은 작업을 수행한다. 기존 설정을 보존하고 생성된 서버 항목만 사용한다.

| 환경 | 예시 | 설정 |
|---|---|---|
| T3 | `t3.json` | 생성된 command와 args를 MCP 서버로 등록한다. `--t3` 옵션이 포함된다. |
| Codex | `codex.toml` | 해당 서버 섹션을 사용한다. 도구 시간 제한은 180초다. |
| 로컬 stdio 지원 데스크톱 앱 | `desktop.json` | `mcpServers`의 서버 항목을 사용한다. 앱별 설정 형식을 확인한다. |

연결 검사는 새 세션에서 `tools/list`와 `document_workflow` 프롬프트를 확인한다. 명령을 터미널에서 직접 실행하면 JSON-RPC 입력을 기다린다. 이 프로그램은 웹 UI를 띄우는 설치 마법사를 제공하지 않는다.

- T3에서 문서 작성과 수정 시 사용자가 미리보기를 끄지 않았다면 첫 저장 전에 `preview_status` 확인 후 `open_document_preview`에 `surface: "t3"`와 `editable: true`를 전달한다. 이전 버전을 쓰고 있으면 위젯과 에이전트 스킬까지 함께 갱신한다. 반환된 비공개 `target`을 `preview_open`으로 연다. 2.3 이상에서는 `stream_document_text`의 `phase`에 `draft`와 `create`가 포함되는지 확인하고 [저장 전 초안](tools.md#저장-전-초안)을 시작한다. MCP는 화면을 직접 열 수 없으므로 T3 에이전트에 미리보기 도구와 [문서 스킬](../skills/t3-document-preview/SKILL.md)이 필요하다. 버전을 올린 뒤 에이전트 연결을 새로 시작하고 패널도 새로 연다. 구버전의 패널과 저장 이력은 이전되지 않는다.
- MCP Apps 호스트는 `surface`를 `app`으로 지정한다. 위젯 없이도 문서 도구를 이용할 수 있다. ChatGPT·Claude의 모든 버전에서 로컬 stdio 연결이나 동일한 사이드바가 지원된다는 보장은 없다. 원격 URL만 받는 클라이언트에는 이 로컬 구성을 바로 사용할 수 없다.
- 내장 스킬은 `docs://oxxultus/skills/t3-document-preview/SKILL.md`에서 읽거나 `document_workflow` 프롬프트로 불러온다.

## 검증과 문제 해결

- 소스 설치는 `npm run build`와 `npm test`를 실행한다. 휴대용 패키지는 위의 운영체제별 검사 명령을 사용한다.
- `Office 미리보기용 라이브러리가 없습니다.`가 나오면 올바른 경로로 `--office` 설치를 다시 실행한다. 글꼴 대체로 줄바꿈이 달라질 수 있다.
- 쓰기가 거부되면 새 폴더와 파일명을 확인한다. 기존 파일은 같은 세션의 최신 작업본만 갱신할 수 있다. Windows에서는 다른 앱이 잠근 파일을 닫거나 새 사본으로 저장한다.
- Mac과 Windows x64용 실행 파일은 서로 호환되지 않는다. 2.1.0 Windows용 통합 검사는 macOS의 Wine 환경에서 수행했다. 실제 Windows 및 각 데스크톱 앱에서의 설치·화면 검수는 별도로 필요하다.
