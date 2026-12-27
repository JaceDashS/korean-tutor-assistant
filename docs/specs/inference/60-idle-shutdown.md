# Idle Shutdown

두 Mac은 Neural Desk와 함께 쓴다. 이 앱의 서버를 1시간 이상 쓰지 않으면 그 Mac의 프로젝트 서버와 모델을 자동으로 내린다.

## Requirements

- 대상은 [Service Shutdown](50-service-shutdown.md)과 같은 프로젝트 Ollama, 추론 API, Kev다. 다른 프로세스는 건드리지 않는다.
- 한 Mac에서 어느 서버든 쓰고 있으면 그 Mac의 서버를 모두 유지한다. 두 Mac은 따로 판단한다.
- 모델 준비와 전환, 생성, 원격 전사, 측정, 판단 요청, 모델 적재와 내려받기를 사용으로 본다. 추론 서버의 상태와 모델 목록 조회는 사용이 아니다.
- 실시간 듣기에서 발화가 인식되는 동안은 추론 요청이 없어도 수업 중으로 본다. 듣기만 켜 두고 말소리가 없으면 사용이 아니다.
- 앱이 비정상 종료되거나 PC가 꺼져도 동작한다.
- 서버를 자동으로 다시 켜지는 않는다. 사용자가 [Server Start](70-server-start.md)로 켠다. 기본 시간은 Neural Desk의 유휴 기준과 같은 60분이다. `KTA_IDLE_MINUTES`로 바꾸며 0이면 끈다.
- 앱 PC의 로컬 Whisper는 Mac 자원을 쓰지 않으므로 대상이 아니다.

## Example
- Input: 수업을 마쳤지만 앱을 닫지 않았다. 마지막 요청은 14:00이다.
- Steps: 각 Mac이 1분마다 마지막 사용 시각을 확인한다.
- Expected result: 15:00에서 약 1분 안에 두 Mac의 서버가 내려간다. 앱은 열려 있고, 다시 쓰려면 버튼으로 서버를 켠다.

- [Design](../../design/inference/60-idle-shutdown.md)
- [Test Cases](../../testing/test-cases/inference/60-idle-shutdown.md)
