# Oxxultus Docs MCP

원본 양식에 값을 채우고, 데이터로 새 보고서를 만들고, 미리보기에서 지정한 부분을 다시 편집하는 로컬 문서 서버입니다. macOS와 Windows x64에서 MCP 표준 입출력(stdio)으로 연결합니다.

[설치와 연결](docs/installation.md) · [도구 76개](docs/tools.md) · [이전 99개와 비교](docs/compatibility.md) · [모듈 구조](docs/architecture.md)

> **사용 예시**
>
> “이 장비 목록에서 모델명과 수량을 읽어 발주처의 세로형 PPT 양식에 넣어 줘. 표가 부족하면 확장하고, 총수량은 Excel과 대조해 줘. 원본은 그대로 두고 작성본을 미리보기로 보여 줘.”

AI 클라이언트가 요청을 해석하고 본문을 작성합니다. 이 서버는 실제 파일을 읽고 편집하고 저장합니다. 이전 문서 MCP 세 개를 설치하거나 실행할 필요가 없습니다. 모델 API 키도 요구하지 않습니다.

## 어떤 작업을 할 수 있나요?

| 파일 | 지원 작업 | 사용 예시 |
|---|---|---|
| Word · DOCX | 새 보고서, 기존 문단·셀 수정, 서식 복사, 문단·이미지 삽입 | [검토 문단 추가](docs/tools.md#word와-excel) |
| Excel · XLSX | 시트·범위 읽기, 목록 생성, 일반 셀 채우기, 수식·차트 | [데이터로 문서 만들기](docs/tools.md#데이터로-문서-만들기) |
| PowerPoint · PPTX | 장표 작성·복제·재배열, 도형 이동, 표·차트, 겹침 점검 | [선택한 도형 수정](docs/tools.md#powerpoint) |
| 한글 · HWPX | 누름틀·이름 셀, 공문 서식, 메모, 인장, 기관별 작성 규칙 | [한글 양식](docs/hangul.md) |
| PDF | 추출·비교, 쪽 구성, 양식·서명란, CSV 일괄 작성, 원문 대조 | [양식과 서명란](docs/pdf-forms.md) · [인용 검증](docs/tools.md#pdf-원문-대조) |
| 이미지·스캔 | 지정 영역 렌더링, 한영 OCR, 이미지 삽입 | [검수와 미리보기](docs/tools.md#검수와-미리보기) |

## T3에서 작성 과정 보기

`--t3`로 연결하면 에이전트에 문서 작성·수정 전 사이드바를 열도록 안내합니다. 2.2.1부터 새 Word·PowerPoint·Excel·한글(HWPX) 문서는 [저장 전 초안](docs/tools.md#저장-전-초안)에서 작업명, 제목, 본문, 표를 작성하는 대로 볼 수 있습니다. 첫 저장이 끝나면 같은 탭에 실제 문서가 표시됩니다. 바뀐 쪽을 따라가며, 패널에서 자동 이동을 끌 수 있습니다. 미리보기가 필요 없으면 요청할 때 알려 주세요.

- 한글은 rhwp로 페이지를 직접 그립니다. DOCX와 PPTX는 [OOXML 렌더러](https://github.com/yukiyokotani/office-open-xml-viewer)로, XLSX는 시트별 셀로 먼저 표시합니다.
- `--office`로 설치하면 Word·PowerPoint·Excel은 저장이 잠시 멈춘 뒤 인쇄 배치로 바뀝니다. Excel의 셀 미리보기에는 숨긴 행·열과 차트를 표시하지 않으며 수식을 재계산하지 않습니다.
- **직접 편집**에서 문구나 위치를 검색하고 문단 또는 셀을 선택하세요. 수정 후 **저장** 또는 Ctrl/⌘ + Enter를 누르면 같은 작업본에 반영됩니다. 원본과 수식은 보호됩니다.
- **AI 작성 중**에는 클라이언트가 전송하는 문구가 도착할 때마다 표시됩니다. 글자별로 보내면 한 글자씩 보입니다. 호스트가 아직 보내지 않은 모델 출력은 볼 수 없습니다. 페이지 조판은 저장 후 갱신됩니다.
- 직접 입력과 작성 중계는 T3에서 이 세션이 만든 DOCX·PPTX·XLSX·HWPX 작업본에 적용됩니다. HWP는 HWPX 작업본으로 바꾼 뒤 편집하고 필요하면 HWP를 다시 내보내세요. [연결과 예시](docs/tools.md#t3-직접-편집과-작성-중계)

## 시작하기

**휴대용 ZIP을 받았다면** 운영체제에 맞는 파일 하나를 풀고 아래 순서로 실행하세요. Node.js, Python, 문서 처리 라이브러리와 인쇄 엔진이 포함됩니다. 세 MCP를 따로 설치할 필요가 없습니다.

| 패키지 | 실행 검사 | 연결 설정 생성 |
|---|---|---|
| macOS Apple Silicon | `check.command` | `configure.command` |
| Windows x64 | `check.cmd` | `configure.cmd` |

설정 파일에서 `oxxultus-docs` 항목 하나를 사용하세요. 이전 통합판이 등록돼 있으면 같은 항목의 실행 경로를 교체합니다. 독립판은 76개 도구를 제공합니다. [이전 도구별 지원 범위](docs/compatibility.md)도 확인하세요.

### 소스에서 설치하기

GitHub의 소스 압축 파일에는 실행 환경이 포함되지 않습니다.

Python 3.12, Node.js 22 이상과 npm이 필요합니다. macOS는 Swift 컴파일러, Windows에서 Office 인쇄 배치와 PDF 내보내기를 빌드할 때는 Zig가 필요합니다. 아래 예시는 LibreOffice가 설치된 경우입니다. 경로가 다르면 `--office` 값을 바꾸세요.

```sh
git clone https://github.com/oxxultus/oxxultus-docs-mcp.git
cd oxxultus-docs-mcp
```

**macOS**

```sh
python3.12 setup/bootstrap.py --office /Applications/LibreOffice.app
node setup/config.mjs
npm test
```

**Windows x64 · PowerShell**

```powershell
py -3.12 setup/bootstrap.py --office "C:\Program Files\LibreOffice"
node setup/config.mjs
.\check.cmd
```

`connection-examples/` 아래에 T3, Codex, 데스크톱 클라이언트의 설정 예시가 생깁니다. 설치 과정은 사용 중인 연결을 변경하지 않습니다. [설치 옵션과 클라이언트별 연결](docs/installation.md)을 확인하세요.

## 실무에서 쓰는 순서

1. **원본 확인** · `read_data`로 시트와 범위를 읽습니다. 양식은 `inspect_document`와 `parse_form`으로 편집 ID와 레이블 후보를 확인합니다.
2. **작성본 만들기** · [기존 양식](docs/tables.md)은 `fill_template`으로 채웁니다. 양식이 없으면 `create_document`에 제목·본문·표를 전달합니다. 첫 저장에는 새 출력 경로를 씁니다.
3. **검수** · `compare_documents`와 `validate_document`로 변경된 값과 누락 항목을 찾고, `render_page`로 쪽 나눔과 배치를 확인합니다.
4. **지정 수정** · 열려 있는 미리보기는 저장할 때마다 갱신됩니다. 사용자가 표시한 위치와 실제 문서 ID를 대조한 뒤 필요한 부분을 수정합니다.

## 범위와 주의사항

- 한 서버가 문서 도구 72개와 미리보기·편집 도구 4개를 제공합니다. 이전 통합판 기준으로 8개를 유지하고, 28개의 주요 작업을 대체하며, 41개를 부분 지원합니다. 나머지 22개는 [대응표](docs/compatibility.md)에 표시했습니다.
- T3는 전송된 초안을 실시간으로 보여 줍니다. 페이지 배치는 파일을 저장할 때 갱신됩니다. T3 패널과 MCP Apps 리소스를 지원합니다. 실제 표시 위치와 선택 기능은 클라이언트에 따라 다릅니다.
- 구형 HWP는 HWPX 사본으로 변환해 편집합니다. 한글 PDF 내보내기는 페이지 이미지 방식입니다. 복잡한 표·서체·결재란·수식은 최종 제출 전에 원본 앱에서 확인하세요.
- 서명 이미지는 시각적 표시입니다. 인증서 기반 서명, 외부 전자서명 전송을 제공하지 않습니다. `mask_text`는 숨은 정보나 수정 이력을 제거하지 않습니다.
- 로컬 프로세스 권한으로 파일을 엽니다. 도구 결과가 연결한 AI 클라이언트로 전달되므로 민감한 문서의 열람 범위를 확인하세요. 값·인용문이 들어 있는 JSON과 미리보기 접속 주소도 보호하세요.

[개발 구조와 테스트](docs/architecture.md) · [문서 작업 스킬](skills/t3-document-preview/SKILL.md)
