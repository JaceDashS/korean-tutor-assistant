# Strategy

기존 unittest와 LAN 및 플랫폼 회귀 검사를 실행한다. 실제 Mac 모델 추론과 모의 테스트 결과를 구분한다. 벤치마크는 동일 입력과 모델 digest, 워밍업, 출력 제한, 전체 지연을 남긴다.

## Desktop Validation

Qt 위젯 회귀 검사는 QCoreApplication 검사와 분리된 프로세스에서 실행한다. 프리셋 전환의 연결 보존, 토큰 초기화, 사용자 설정 복원, 네 가지 판단 결과와 혼합 출력 보존을 검사한다. 신호 모니터 검사는 네트워크와 STT 호출을 금지한다.

Windows 독립 실행은 Python을 PATH에서 제외하고 다른 작업 폴더에서 EXE를 실행한다. 이는 Python 미설치 별도 PC의 설치 검증을 대신한다고 주장하지 않는다. 포함 리소스와 CUDA 실행은 실제 공개 음성 한 건으로 별도 확인한다. 신호 입력은 실제 마이크와 루프백에서 확인하며 저장하거나 전사하지 않는다.

- [Desktop Scenarios](test-cases/desktop/40-desktop-workflow.md)

## Example
- Input: 미설치 모델 선택
- Steps: 목록 조회 후 구성 요청
- Expected result: 설치되지 않은 모델 오류, 측정 성공으로 기록하지 않음
