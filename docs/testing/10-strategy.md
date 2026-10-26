# Strategy

기존 unittest와 LAN 및 플랫폼 회귀 검사를 실행한다. 실제 Mac 모델 추론과 모의 테스트 결과를 구분한다. 벤치마크는 동일 입력과 모델 digest, 워밍업, 출력 제한, 전체 지연을 남긴다.

## Example
- Input: 미설치 모델 선택
- Steps: 목록 조회 후 구성 요청
- Expected result: 설치되지 않은 모델 오류, 측정 성공으로 기록하지 않음
