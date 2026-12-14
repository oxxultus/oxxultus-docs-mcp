# 이전 99개 도구의 대체 범위

이전 통합판의 호출 이름을 기준으로 한 작업별 대응표다. 2.1의 여러 도구가 이전 도구 하나를 나누어 맡기도 한다. 같은 이름이라도 인수와 응답 형식은 달라질 수 있다. 기능 대응은 구현 범위를 뜻하며 원래 서버와의 동등성 시험 결과는 아니다.

| 구분 | 이전 도구 수 | 기준 |
|---|---:|---|
| 유지 | 8 | 기존 자체 도구의 핵심 사용 흐름 유지 |
| 주요 작업 대체 | 28 | 독립판으로 주요 작업 수행 가능 |
| 부분 지원 | 41 | 형식·편집 범위·화면 등 일부 제약 |
| 미구현 | 22 | 대응 도구 없음 |

기존 세 서버는 실행·설치에 필요하지 않다. 외부 서명 서비스 연동과 계정 인증은 로컬 처리 범위에서 제외했다. 미구현 행의 설명은 이전 도구가 하던 작업이다.

## 문서와 미리보기

| 이전 이름 | 범위 | 2.1 도구 | 설명 |
|---|---|---|---|
| `read_data` | 유지 | `read_data` | 표·파일·문서의 내용 읽기 |
| `create_document` | 유지 | `create_document` | 데이터와 본문으로 Word·PPT·Excel·HWPX 생성 |
| `inspect_document` | 유지 | `inspect_document` | 문단·셀·도형의 텍스트와 편집 ID 조회 |
| `edit_document` | 유지 | `edit_document` | 지정 ID의 문구·셀 수정, 원본 확인 및 사본 저장 |
| `export_pdf` | 유지 | `export_pdf` | 문서 PDF 내보내기. 한글 문서는 이미지 기반 |
| `open_document_preview` | 유지 | `open_document_preview` | 저장 시 갱신되는 T3·MCP Apps 미리보기 |
| `get_preview_selection` | 유지 | `get_preview_selection` | 선택 영역 이미지와 페이지 조회 |
| `preview_data` | 유지 | `preview_data` | 미리보기 상태·페이지 조회, 선택 및 종료. 앱 내부용 |

## OfficeCLI

| 이전 이름 | 범위 | 2.1 도구 | 설명 |
|---|---|---|---|
| `officecli` | 부분 지원 | `create_document` · `edit_document` · `insert_word_paragraphs` · `edit_slides` · `add_chart` · `add_formula` | 도형·문단·표·수식 등 지원. 임의 XML 명령과 전체 CLI 동작은 지원하지 않음 |

## Kordoc

| 이전 이름 | 범위 | 2.1 도구 | 설명 |
|---|---|---|---|
| `detect_format` | 주요 작업 대체 | `detect_format` | 확장자와 파일 헤더·압축 내부 구조를 대조 |
| `parse_chunks` | 부분 지원 | `parse_chunks` | 문단·셀·페이지 단위. 모든 제목·개조식 계층을 복원하지 않음 |
| `parse_form` | 부분 지원 | `parse_form` · `inspect_hwpx_fields` | 한국어 레이블과 인접 셀 후보, HWPX 필드 조회. 후보 확인 필요 |
| `place_seal` | 부분 지원 | `stamp_hwpx` | 승인된 이미지 사용. 문단 기준 오프셋으로 배치 |
| `add_memo` | 주요 작업 대체 | `add_hwpx_memo` | 단일 글자 모양 구간의 문구에 연결 |
| `redact_document` | 부분 지원 | `mask_text` | 편집 가능 텍스트만 치환. 숨은 데이터와 이력까지 제거하지 않음 |
| `extract_profile` | 부분 지원 | `inspect_hwpx_style` · `apply_hwpx_style` | 기본 글자 모양과 정렬. 표 테두리·음영 묶음은 미지원 |
| `build_agency_pack` | 부분 지원 | `build_agency_pack` | 예시 HWPX의 지정 문구 서식·공통 필드명과 입력한 규칙 저장. 문체 자동 학습 제외 |
| `writing_guide` | 부분 지원 | `writing_guide` | 등록한 규칙·용도별 서식과 누락 필드 조회. 규칙 자동 추론 제외 |
| `agency_pack_info` | 주요 작업 대체 | `agency_pack_info` | 독립판 .agency.json 양식과 입력한 규칙 조회. 기존 서버의 저장 형식은 변환하지 않음 |
| `lint_document` | 부분 지원 | `lint_hwpx` · `validate_document` | 일부 표기·빈 항목·구조 점검. 수치 대사 및 논리 검수는 별도 |
| `parse_document` | 부분 지원 | `read_data` · `inspect_document` · `parse_chunks` · `export_markdown` · `ocr_page` | 본문·표·쪽별 텍스트 및 PNG 인식. 수식 OCR, 구조 전체 복원 미지원 |
| `parse_metadata` | 부분 지원 | `parse_metadata` | Office·한글·PDF의 일부 속성과 파일 식별 정보 |
| `parse_pages` | 부분 지원 | `read_data`, `render_page` | PDF 범위와 HWP 텍스트, 한글 쪽별 이미지를 읽음. HWPX 실제 조판 쪽 기준 구조화 파싱은 미지원 |
| `compare_documents` | 부분 지원 | `compare_documents` | 같은 확장자의 텍스트만 비교. HWP와 HWPX 간 직접 비교 및 구조 단위 변경 분석은 미지원 |
| `fill_form` | 부분 지원 | `fill_template` · `fill_hwpx_fields` · `expand_table` | 자리표시자·확인한 레이블·표·단순 누름틀 지원. 복합 필드 제외 |
| `patch_document` | 부분 지원 | `edit_document` · `fill_template` · `insert_word_paragraphs` · `expand_table` | 문단·셀·표 편집. Markdown 기반 전체 구조 복제는 미지원 |
| `render_document` | 부분 지원 | `render_page`, `export_pdf`, `open_document_preview` | PNG·PDF와 미리보기 지원. SVG·HTML·JPEG 개별 출력, 강조 표시, 암호 입력 등은 미지원 |
| `crop_regions` | 부분 지원 | `render_page`, `get_preview_selection` | 지정한 사각형은 잘라 볼 수 있음. 표·그림·문단·도형을 자동 검출해 개별 파일로 저장하는 기능은 미지원 |
| `extract_tables` | 부분 지원 | `extract_tables` | 표의 행·열 값 추출 가능. 데이터 표와 결재란·배치용 표 분류, 시각적 근거와 위치 내보내기는 미지원 |
| `generate_document` | 부분 지원 | `create_document` | HWPX 생성 가능. 기관별 프리셋과 Markdown 기반 표지·목차·결재란·쪽 번호 자동 구성은 미지원 |
| `parse_table` | 주요 작업 대체 | `extract_tables` | 표 목록에서 원하는 표를 선택. 구형 HWP는 먼저 HWPX로 변환 |
| `convert_to_hwpx` | 주요 작업 대체 | `convert_hangul` | 일반 HWP를 HWPX로 변환. 암호 입력과 엔진 선택은 없으며 복잡한 서식은 육안 검수 필요 |

## PDF Tools

| 이전 이름 | 범위 | 2.1 도구 | 설명 |
|---|---|---|---|
| `unlock_pdf` | 미구현 | — | 비공개 암호 입력 창으로 PDF를 세션에서 열기 |
| `get_pdf_unlock_status` | 미구현 | — | 해당 PDF의 세션 내 잠금 해제 상태 확인 |
| `lock_pdf` | 미구현 | — | 세션의 PDF 암호를 잊고 다시 잠금. 파일 암호화와 다른 기능 |
| `import_host_pdf` | 미구현 | — | 호스트가 보낸 PDF 바이트를 작업 폴더에 가져오기. 앱 내부용 |
| `open_pdf_workspace` | 미구현 | — | 전용 PDF 작업 공간의 시작 화면 열기. 앱 내부용 |
| `list_pdfs` | 주요 작업 대체 | `list_pdfs` | 지정 폴더의 PDF 목록. 재귀 탐색 제외 |
| `bulk_fill_from_csv` | 주요 작업 대체 | `bulk_fill_from_csv` | UTF-8 CSV의 각 행을 양식에 채워 ZIP으로 저장 |
| `save_profile` | 주요 작업 대체 | `save_profile` | 사용자가 지정하는 로컬 .profile.json 파일. 평문 저장 |
| `load_profile` | 주요 작업 대체 | `load_profile` | 사용자가 지정하는 로컬 .profile.json 파일. 평문 저장 |
| `list_profiles` | 주요 작업 대체 | `list_profiles` | 사용자가 지정하는 로컬 .profile.json 파일. 평문 저장 |
| `fill_with_profile` | 주요 작업 대체 | `fill_with_profile` | 사용자가 지정하는 로컬 .profile.json 파일. 평문 저장 |
| `extract_to_csv` | 부분 지원 | `extract_to_csv` | 한 번에 PDF 양식 한 개를 하나의 행으로 내보냄 |
| `validate_pdf` | 주요 작업 대체 | `validate_required_fields` | AcroForm 필수 입력 플래그와 누락 여부 확인 |
| `read_pdf_layout` | 주요 작업 대체 | `read_pdf_layout` | 쪽별 단어 좌표·텍스트·크기·원본 해시 |
| `convert_pdf_to_markdown` | 부분 지원 | `export_markdown` | 쪽별 텍스트. 표·목차의 시각적 구조는 복원하지 않음 |
| `verify_table_proposal` | 부분 지원 | `verify_table_proposal` | 선이 있는 표의 셀과 SHA-256 재대조. OCR·병합 구조 판정 제외 |
| `search_pdf_text` | 주요 작업 대체 | `search_pdf_text` | 선택한 범위의 문자열과 문맥 조회. 호출당 최대 40쪽 |
| `get_pdf_resource_uri` | 미구현 | — | 원본 PDF 바이너리용 pdf:// 리소스 주소 제공 |
| `get_active_document` | 미구현 | — | 현재 활성 PDF·백업 경로·마지막 변경 기록 조회 |
| `set_active_document` | 미구현 | — | PDF 뷰어의 활성 파일과 백업·변경 상태 복원 |
| `read_pdf_bytes` | 미구현 | — | 원본 PDF 바이너리를 구간별로 읽기. 앱 내부용 |
| `inspect_pdf_accessibility` | 부분 지원 | `inspect_pdf_accessibility` | 태그·언어 등 구조 지표. 접근성 인증을 제공하지 않음 |
| `get_page_analysis` | 부분 지원 | `read_pdf_layout` | 단어·선·이미지 등 일부 지표. 스캔 유형 자동 분류 제한 |
| `create_signature` | 미구현 | — | 이름이나 이미지로 재사용 가능한 서명 생성 |
| `get_allowed_directories` | 미구현 | — | PDF 전용 허용 폴더 목록과 설정 출처 확인 |
| `list_signatures` | 미구현 | — | 저장한 서명 목록 조회 |
| `load_signature` | 미구현 | — | 기존 서명 불러오기와 미리보기 |
| `add_signature_field` | 주요 작업 대체 | `add_signature_field` | 빈 /Sig 필드와 위치를 설정 |
| `apply_signature` | 부분 지원 | `apply_signature` | 명시적 승인 후 서명 이미지를 배치. 인증서·전자서명 이력 관리 미지원 |
| `prepare_signing_packet` | 부분 지원 | `prepare_signing_packet` | 여러 서명란을 가진 PDF 한 개 생성. 전송·서명 제외 |
| `apply_text` | 주요 작업 대체 | `apply_text` | 회전을 반영한 사각형에 텍스트를 그림 |
| `fill_flat_form` | 주요 작업 대체 | `fill_flat_form` | 정적 PDF에 글자와 체크 표시. AcroForm 필드값은 별도 |
| `detect_signature_zones` | 부분 지원 | `detect_signature_zones` | 벡터 선·상자·텍스트 기반 후보. 스캔 양식 OCR 자동 배치 제외 |
| `detect_form_boxes` | 부분 지원 | `detect_form_boxes` | 벡터 선·상자·텍스트 기반 후보. 스캔 양식 OCR 자동 배치 제외 |
| `fetch_pdf_from_url` | 미구현 | — | URL에서 PDF를 내려받아 저장 |
| `reveal_in_finder` | 미구현 | — | 운영체제 파일 관리자에서 해당 파일의 위치 열기 |
| `start_lumin_authorization` | 미구현 | — | Lumin 계정 로그인 시작 |
| `finish_lumin_authorization` | 미구현 | — | Lumin 계정 로그인 완료 |
| `prepare_lumin_request` | 미구현 | — | Lumin 서명 요청의 참여자와 만료일 설정, 전송 전 검토 |
| `send_lumin_request` | 미구현 | — | 사용자 확인을 받은 Lumin 서명 요청 발송 |
| `check_lumin_status` | 미구현 | — | Lumin 서명 요청 진행 상태 조회 |
| `download_lumin_artifact` | 미구현 | — | Lumin 서명 결과 파일 다운로드 |
| `create_extraction_workspace` | 부분 지원 | `create_extraction_workspace` | 로컬 JSON과 PDF 해시를 연결해 쪽·인용문·추출값을 대조. 전용 UI·이력 DB·의미 검증 제외 |
| `inspect_extraction_state` | 부분 지원 | `inspect_extraction_state` | 로컬 JSON과 PDF 해시를 연결해 쪽·인용문·추출값을 대조. 전용 UI·이력 DB·의미 검증 제외 |
| `read_extraction_workspace` | 부분 지원 | `read_extraction_workspace` | 로컬 JSON과 PDF 해시를 연결해 쪽·인용문·추출값을 대조. 전용 UI·이력 DB·의미 검증 제외 |
| `read_extraction_chunk` | 부분 지원 | `read_extraction_chunk` | 로컬 JSON과 PDF 해시를 연결해 쪽·인용문·추출값을 대조. 전용 UI·이력 DB·의미 검증 제외 |
| `submit_extraction_proposal` | 부분 지원 | `submit_extraction_proposal` | 로컬 JSON과 PDF 해시를 연결해 쪽·인용문·추출값을 대조. 전용 UI·이력 DB·의미 검증 제외 |
| `verify_extraction_proposal` | 부분 지원 | `verify_extraction_proposal` | 로컬 JSON과 PDF 해시를 연결해 쪽·인용문·추출값을 대조. 전용 UI·이력 DB·의미 검증 제외 |
| `verify_extraction_batch` | 부분 지원 | `verify_extraction_batch` | 로컬 JSON과 PDF 해시를 연결해 쪽·인용문·추출값을 대조. 전용 UI·이력 DB·의미 검증 제외 |
| `delete_extraction_workspace` | 미구현 | — | 전용 검증 작업 공간 삭제 |
| `review_extraction_workspace` | 부분 지원 | `review_extraction_workspace` | 로컬 JSON과 PDF 해시를 연결해 쪽·인용문·추출값을 대조. 전용 UI·이력 DB·의미 검증 제외 |
| `fill_pdf` | 부분 지원 | `fill_pdf` | 서명되지 않은 AcroForm의 텍스트·선택·버튼 필드만 처리. 서명 보존 증분 저장과 XFA 예외 처리는 미지원 |
| `set_pdf_metadata` | 부분 지원 | `set_pdf_metadata` | 제목·작성자·주제·키워드 설정. XMP 동기화·증분 저장 미지원 |
| `get_pdf_identity` | 주요 작업 대체 | `get_pdf_identity` | 본문 해석 없이 경로·크기·SHA-256 확인 |
| `display_pdf` | 부분 지원 | `open_document_preview`, `get_preview_selection` | 보기·이동·영역 선택 지원. 텍스트 검색·선택과 필드 패널·서명 모드를 갖춘 PDF 전용 뷰어는 미지원 |
| `split_pdf` | 주요 작업 대체 | `split_pdf` | 범위 목록 또는 일정 간격으로 나눈 PDF를 ZIP으로 저장 |
| `compare_pdfs` | 부분 지원 | `compare_pdfs` | 페이지별 본문·크기·이미지 차이 확인. 객체 간 구조 비교는 제외 |
| `get_pdf_info` | 부분 지원 | `get_pdf_info` | 페이지 수·크기, 기본 메타데이터, 필드 조회. XMP와 상세 페이지 기하 정보 등은 제한 |
| `read_pdf_fields` | 주요 작업 대체 | `read_pdf_fields` | 이름·유형·필수 여부·일반 필드값. 서명·암호값 제외 |
| `read_pdf_content` | 주요 작업 대체 | `read_data` | 전체 텍스트를 쪽 단위로 읽음. 긴 문서는 나눠 읽으며 별도 추출 완전성 상태값은 없음 |
| `read_pdf_pages` | 주요 작업 대체 | `read_data` | 시작 위치와 개수로 페이지 범위 읽기. 인자와 결과 구조가 바뀜 |
| `render_pdf_page` | 주요 작업 대체 | `render_page` | 한 페이지를 PNG로 렌더링. 이전 뷰어의 상세 좌표 정보와 크기 옵션은 다름 |
| `render_pdf_region` | 주요 작업 대체 | `render_page` | 선택한 사각형을 PNG로 렌더링. 왼쪽 위 기준 0~1 상대 좌표 사용 |
| `merge_pdfs` | 주요 작업 대체 | `assemble_pdf` | 여러 PDF를 한 파일로 병합. 기존 메타데이터 보존 정책과 차이 있음 |
| `rotate_pdf_pages` | 주요 작업 대체 | `assemble_pdf` | 페이지를 묶어 90·180·270도로 회전 |
| `reorder_pdf_pages` | 주요 작업 대체 | `assemble_pdf` | 지정 순서로 재배열. 전체 페이지의 중복·누락 검사와 별도 페이지 라벨 지정은 없음 |
| `apply_page_plan` | 주요 작업 대체 | `assemble_pdf` | 페이지 선택·삭제·회전·재배열을 조합. 페이지 라벨과 XFA 옵션은 없음 |
