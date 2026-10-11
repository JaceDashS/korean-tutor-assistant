# 공식 한국어 규칙 자료

수집일: 2026-08-22

이 디렉터리는 앱 코드와 분리된 로컬 지식자료입니다. 원문 HTML은 `raw/`에 보존하고, 검색에 사용할 수 있도록 같은 내용을 `markdown/`에 정리했습니다.

## 수집 완료 범위

### 국립국어원 한국어 어문 규범

| 자료 | 공식 출처 | 로컬 원문 | Markdown |
|---|---|---|---|
| 한글 맞춤법 | [공식 페이지](https://korean.go.kr/kornorms/m/m_regltn.do) | `raw/korean-orthography.html` | `markdown/korean-orthography.md` |
| 표준어 규정·표준 발음법 | [공식 페이지](https://korean.go.kr/kornorms/m/m_regltn.do?regltn_code=0002) | `raw/standard-language-pronunciation.html` | `markdown/standard-language-pronunciation.md` |
| 외래어 표기법 | [공식 페이지](https://korean.go.kr/kornorms/m/m_regltn.do?regltn_code=0003) | `raw/loanword-orthography.html` | `markdown/loanword-orthography.md` |
| 국어의 로마자 표기법 | [공식 페이지](https://korean.go.kr/kornorms/m/m_regltn.do?regltn_code=0004) | `raw/romanization.html` | `markdown/romanization.md` |

현재 페이지에 표시되는 규정 원문·해설·예시를 보존했습니다. 따라서 다음 세부 항목도 포함되어 있습니다.

- 두음 법칙: 한글 맞춤법 제10~12항
- 겹쳐 나는 소리: 한글 맞춤법 제13항
- 연음·겹받침 연음·절음: 표준 발음법 제13~15항
- 구개음화: 표준 발음법 제17항
- 비음화: 표준 발음법 제18항
- 유음화: 표준 발음법 제20항
- 경음화: 표준 발음법 제23~28항
- ㄴ 음의 첨가: 표준 발음법 제29항
- 사이시옷이 붙은 단어의 발음: 표준 발음법 제30항

검증한 조항 범위는 한글 맞춤법 1~57항, 표준 발음법 1~30항, 외래어 표기법 1~15항, 로마자 표기법 1~8항입니다. 표준어 규정 페이지에는 표준어 사정 원칙과 표준 발음법이 함께 포함되어 있습니다.

### 한국어교수학습샘터 문법·표현

- 초급·중급 목록 페이지 27개를 저장했습니다.
- 목록에서 중복을 제거한 고유 문법·표현 ID 257개의 상세 HTML을 저장했습니다.
- 257개 상세 항목을 각각 Markdown으로 변환했습니다.
- 각 항목에는 의미와 용법, 예문, 형태 정보, 문장 구성 정보, 유사 문법 등 원문에 있는 설명을 포함했습니다.

| 자료 | 공식 출처 | 로컬 위치 |
|---|---|---|
| 목록 페이지 | [문법·표현 내용 검색](https://kcenter.korean.go.kr/kcenter/search/dgrammar.do) | `raw/grammar-index/` |
| 상세 원문 | [상세 페이지 형식](https://kcenter.korean.go.kr/kcenter/search/dgrammar/view.do?id=31&mode=view) | `raw/grammar-items/` |
| 검색용 Markdown | 위 상세 페이지와 동일 | `markdown/grammar-items/` |

## 답변 연결 인덱스

발음 질문에서 규칙명을 직접 말하지 않는 경우를 처리하기 위해
knowledge_base/pronunciation_rules.json에 발음 변화·자연어 질문 표현·대표 예문·공식
조항 연결 정보를 별도로 정리했습니다. 앱은 이 인덱스를 먼저 검색하고, 일치하는
규칙이 없을 때만 공식 Markdown을 키워드 검색합니다.

예를 들어 같이 → [가치], 국물 → [궁물], 여자 ← 녀자를 각각 구개음화, 비음화,
두음 법칙으로 연결합니다. 이 인덱스의 요약은 설명용이며, 답변 근거의 우선순위는
raw/ 원문과 markdown/ 변환본에 둡니다.

## 원문 보존 원칙

- HTML 원문은 출처 확인과 재변환을 위해 삭제하지 않습니다.
- Markdown은 검색·검토용 사본이며, 원문과 차이가 생기면 공식 페이지를 기준으로 다시 변환합니다.
- 규정 원문과 교육용 설명을 같은 신뢰도로 취급하지 않습니다.
- 향후 벡터 인덱스를 만들 때에는 파일별 공식 URL과 수집일을 메타데이터로 함께 넣습니다.
- 자료별 저작권 및 공공누리 조건은 [한국어교수학습샘터 저작권 정책](https://kcenter.korean.go.kr/kcenter/licensePolicy.do)을 확인합니다.

## 아직 별도 수집하지 않은 자료

- 표준국어대사전 전체 표제어 데이터
- 한국어기초사전 전체 표제어 데이터
- 온라인가나다 전체 상담 사례
- 교육과정·교재 PDF 원문 전체

위 자료들은 ‘규칙 조항’ 자체가 아니라 사전·사례·교육 보조자료이므로, 규범 원문과 분리하여 필요 범위만 추가 수집합니다.
