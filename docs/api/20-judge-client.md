# Judge Client

외부 Kev 서버 호출은 기존 kta 추론 API 버전 필드를 요구하지 않는다. 모든 요청은 선택한 판단 서버의 Bearer 토큰을 사용한다. 실패는 사용자에게 판단 서버 오류로 표시한다.

## Models

`GET /v1/models`로 제공 모델을 확인한다. 모델 설정은 서버가 받는 모델 ID 또는 별칭이다. 기본 별칭은 `kev-latest`다. 수업 중에는 `JudgeClient.report_use`가 같은 요청으로 사용 중임을 요청 로그에 남긴다([Idle Shutdown](../design/inference/60-idle-shutdown.md)).

## Decision

`POST /v1/systemone`의 입력은 `state` 발화, `model`, `questions` 객체다. `questions.answer`와 `questions.suggest`는 각각 `type: noul`과 영어 지시문을 갖는다. 지시문은 `inference/judge.py`의 `QUESTIONS`에 정의한다.

응답의 `answers.answer.noul`, `answers.suggest.noul`은 유한한 0~1 점수여야 한다. 각각 0.548, 0.455 이상이면 해당 출력을 생성한다. 둘 다 참이면 실제 답변과 실제 제안을 각각 생성한다. 둘 다 거짓이면 생성하지 않는다.

## Example

- Input: 한국어 단어 의미를 물으면서 주말 경험도 이야기한 발화.
- Steps: System One 호출 후 answer 0.8, suggest 0.7 수신.
- Expected result: 두 임계값을 모두 넘으므로 답변과 제안을 생성한다.

- [Design](../design/desktop/40-desktop-workflow.md)
