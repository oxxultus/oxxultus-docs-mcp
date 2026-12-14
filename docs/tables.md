# 양식 분석과 표 확장

DOCX, PPTX, HWPX, XLSX 원본을 그대로 두고 새 파일에 결과를 저장한다. 기존 양식을 반복 사용하려면 매번 같은 원본을 읽고 다른 `output`을 지정한다.

1. `parse_form({path})`의 `items`에서 `kind`, `key`, 대상 `id`를 확인한다. `offset`과 `limit`으로 다음 결과를 읽는다. `sha256`은 쓰기 요청의 `source_sha256`에 전달한다.
2. `placeholder`는 `{{소속}}` 같은 자리표시자다. `fields`는 일치하는 모든 위치에 적용한다. `label`은 한글로 시작하는 짧은 표 셀과 오른쪽 셀의 **후보**다. 머리글과 일반 텍스트도 잡힐 수 있다. `label_id`, `id`, `value`를 대조한 뒤 `labels`에 입력한다. 끝의 콜론은 생략한다.
3. `unique: false`인 라벨은 자동 입력할 수 없다. 이때는 `edit_document`에서 대상 ID와 기존 값을 직접 지정한다. 기존 값이 있는 고유 라벨은 `overwrite_labels: true`로만 바꾼다. `protected: true`인 후보는 제외한다.

`fill_template` 요청 예시

```json
{
  "path": "/tmp/template.docx",
  "output": "/tmp/report.docx",
  "fields": { "소속": "운영팀" },
  "labels": { "성명": "예시" },
  "table": {
    "anchor": "document/table2/R2C1/p1",
    "data": [["품목", "수량"], ["노트", 3], ["파일", 2]],
    "skip_header": true,
    "grow": true
  }
}
```

- `anchor`는 첫 입력 셀 ID다. `skip_header`는 데이터 첫 행을 건너뛴다. `null`은 값 입력을 생략한다. `table.overwrite`는 기존 일반 값에만 적용한다. 수식과 중복 지정은 거부한다.
- `grow: true`는 필요한 만큼 아래와 오른쪽으로만 늘린다. 빈 양식만 확장하려면 `expand_table({path, output, anchor, rows, columns})`을 쓴다. 크기는 시작 셀을 포함한 입력 범위다. 기존 셀을 밀거나 삭제하지 않는다.
- Word·PowerPoint·한글은 단일 문단의 직사각형 표에서 마지막 행·열의 서식을 복제한다. 너비는 기존 비율에 맞추고 PowerPoint는 총 높이도 유지한다. 병합·중첩·복합 셀은 지원하지 않는다. 최대 20,000셀, 63열이다. 긴 내용, 슬라이드 넘침, 한글 쪽 나눔은 렌더링 결과로 확인한다.
- Excel은 `양식!B4`와 같은 워크시트 주소를 사용한다. 기본 입력도 빈 주소를 생성한다. 확장 시 새 셀은 범위 안의 위쪽 또는 왼쪽 셀 서식을 따른다. 기존 셀 서식, 열 너비, 행 높이, 필터는 변경하지 않는다. 구조화된 표가 있는 시트에서는 확장을 거부한다. 병합·배열 수식 범위와 수식 셀은 보호한다.
