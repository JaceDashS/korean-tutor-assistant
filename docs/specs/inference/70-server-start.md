# Server Start

앱의 버튼으로 현재 설정에 필요한 Mac 서버를 켜고 모델까지 준비한다.

## Requirements

- 생성과 원격 전사에는 Ollama와 추론 API를, 판단 모델에는 Kev를 켠다. 설정된 Mac에만 켜고 이미 켜진 서버는 그대로 둔다.
- 사용자가 누를 때만 켠다. 앱 실행이나 요청 실패만으로 켜지 않는다.
- 서버를 켠 뒤 SSH 접속을 끊는다. 서버는 접속 없이 실행되며 [Idle Shutdown](60-idle-shutdown.md)의 대상이다.
- Neural Desk 세션 중인 Mac에서는 켜지 않고 그 이유를 표시한다.
- 한 Mac에서 실패해도 다른 Mac은 계속 준비하고, 실패한 역할에만 이유를 표시한다.

## Example
- Input: 유휴 종료로 두 Mac의 서버가 꺼져 있다.
- Steps: 시작 준비에서 Mac 서버 켜고 모델 준비를 누른다.
- Expected result: Main에는 Kev, Node에는 Ollama와 추론 API가 켜지고 세 역할이 준비 완료로 표시된다.

- [Design](../../design/inference/70-server-start.md)
- [Test Cases](../../testing/test-cases/inference/70-server-start.md)
