# 로컬 PDF 양식 작업

모든 도구에 원본 PDF의 로컬 절대 경로 `path`를 지정한다. 저장 도구에는 별도 파일 `output`을 지정하고, 검토한 원본의 SHA-256을 알고 있다면 `source_sha256`도 전달한다. PDF 수정은 서명이나 문서 권한 설정이 감지되면 중단한다. 파일 전송이나 외부 서명 서비스 호출은 없다.

## 입력 위치 확인과 기입

1. `detect_form_boxes`로 위젯·사각형·가로선·서명 문구 주변 후보를 찾는다. `detect_signature_zones`는 서명 후보만 반환한다. 선택 인자 `pages`는 1부터 시작하는 쪽 번호 배열이다. 한 번에 최대 50쪽, 후보 2,000개까지 처리한다.
2. `render_page`로 위치를 확인한다. `page`는 1부터 센다. `box`는 회전 적용 후 화면 왼쪽 위를 기준으로 한 [왼쪽, 위, 오른쪽, 아래] 비율이다. 각 값은 0~1이다. 자동 탐지는 추정치이며 스캔 이미지에 OCR을 수행하지 않는다.
3. `fill_flat_form`에 다음과 같은 `entries` 배열을 전달한다. 최대 250개다.

```json
[
  {"page": 1, "box": [0.2, 0.25, 0.6, 0.3], "text": "서울 Seoul", "font_size": 12},
  {"page": 1, "box": [0.1, 0.4, 0.13, 0.43], "checkmark": true}
]
```

한 칸은 `apply_text`에 `page`, `box`, `text`를, 체크는 `apply_checkmark`에 `page`, `box`를 직접 전달한다. 한글·영문 한 줄을 지정한 최대 글자 크기(기본 12pt) 안에서 축소한다. 글자는 Noto 이미지와 검색용 텍스트로 저장한다. 기존 양식 위젯 값은 바뀌지 않으며 위젯이 기입 내용을 가릴 수 있다. 대화형 양식은 `get_pdf_info`로 필드 이름을 확인하고 `fill_pdf`로 작성한다.

## 서명 준비와 확인

- `apply_signature`는 사용자가 해당 문서와 위치에 이미지 사용을 명시적으로 승인한 경우에만 `confirmed: true`와 `signature_path`(로컬 PNG/JPEG, 최대 1,600만 화소), `page`, `box`로 호출한다. 이미지 비율을 유지한다. 서명 이미지는 결과물에서 추출될 수 있다.
- `add_signature_field`는 `name`, `page`, `box`로 빈 /Sig 필드 하나를 만든다. `prepare_signing_packet`은 같은 형식의 `fields` 배열(최대 100개)을 받아 PDF 한 개를 만든다. 이름은 중복될 수 없다. 빈 필드 표시는 PDF 뷰어에 따라 다르다.
- 두 방식 모두 암호학적 전자서명을 생성하거나 신원을 인증하지 않는다. 이미지 부착은 /Sig 값을 채우지 않는다.
- `validate_required_fields`는 AcroForm 필수 목록 `required`, 미입력 목록 `missing`, 누락 여부에 따른 `valid`를 반환한다. 정적 문구, 스크립트 조건, 서명 진위는 검사하지 않는다.

## CSV와 일괄 작성

`extract_to_csv`는 AcroForm 필드명과 현재 값을 헤더 및 한 행으로 UTF-8 BOM CSV에 저장한다. 서명·암호·푸시 버튼은 제외한다. 수식으로 해석될 수 있는 셀 앞에는 작은따옴표를 붙인다. 재입력 전 변경된 헤더와 값을 확인한다.

`bulk_fill_from_csv`는 `csv_path`의 UTF-8 CSV 헤더를 편집 가능한 AcroForm 이름에 대응시키고 각 행을 `form-001.pdf` 등의 파일로 작성해 ZIP 하나로 저장한다. 버튼에는 PDF 내보내기 값(예: `/Yes`, `/Off`)을 사용한다. 원본 양식의 글꼴이 한글을 지원하는지 확인한다. 한도는 CSV 5 MB, 100행, 결과 합계 1,500쪽, 압축 전 200 MiB다. 잘못된 행이나 지원하지 않는 필드가 있으면 일괄 저장을 중단한다.
