# Mac Model Lab

두 Mac은 공유 프로젝트 소스에서 서버를 실행한다. 모델 선택과 단일 입력 테스트 및 동일 한국어 20개 입력 비교를 제공한다. 실패는 실패로 저장하며 지연은 실측한다. 품질 판정과 자동 형식 검사는 구분한다. OS 설정이나 GPU 메모리 한도를 자동 변경하지 않는다.

- [Design](../../design/inference/10-mac-model-lab.md)

## Example
- Input: 체크인은 몇 시에 하나요
- Steps: 서버와 모델 선택 후 테스트 실행
- Expected result: 실제 모델 출력과 지연 표시
