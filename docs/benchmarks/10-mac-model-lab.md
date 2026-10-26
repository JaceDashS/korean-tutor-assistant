# Mac Model Lab

2026-10-26 실제 Apple M6 Mac 두 대에서 측정했다. 16GB 후보는 qwen3.5:9b, 32GB 품질 비교 후보는 qwen3.6:35b다. 다만 어느 조합도 모든 입력에서 전체 생성 2초 목표를 만족하지 않았다. 35B의 메모리 여유도 충분하지 않아 상시 운영 최적 모델로 확정하지 않는다.

## Measurements

| Mac | Model | First output median s | Total median s | Total max s | Median tokens per s | Failures | Within 2s | Sampled host peak GiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 16GB | qwen3.5:9b | 0.20 | 2.40 | 2.92 | 35.2 | 0/20 | 1/20 | 13.55 |
| 32GB | qwen3.5:9b | 0.19 | 2.15 | 2.72 | 36.9 | 0/20 | 1/20 | 21.24 |
| 16GB | qwen3:8b | 0.17 | 3.21 | 3.68 | 27.6 | 0/20 | 0/20 | 10.76 |
| 32GB | qwen3.6:35b | 0.31 | 2.14 | 2.53 | 54.7 | 0/20 | 3/20 | 29.78 |
| 16GB | qwen3.5:4b | 0.12 | 2.08 | 2.28 | 38.5 | 2/20 | 3/20 | 11.09 |

실패가 있는 4B의 지연 통계는 성공한 18개 기준이며 실패율은 전체 20개 기준이다. 4B의 앞선 실행에서는 3개 실패, 원문 보존을 추가한 최종 재실행에서는 2개 실패했다. 원문에서 JSON 문법 오류를 확인했다. 낮은 지연만으로 채택하지 않는다.

## Conditions
- 모든 모델 다운로드 완료 후 동일 한국어 발화 20개를 순차 실행했다. 모델별 반복 평균 실험이나 온도 통제 실험은 아니다.
- Whisper small을 실제 CPU int8 경로로 먼저 적재했다. LLM context 2048, think false, temperature 0.2, num_predict 120, keep_alive 2m이다.
- 기존 OllamaEngine.suggestions의 프롬프트와 파서 및 후처리를 재사용했다. 첫 출력 계측을 위해 전송만 streaming으로 변경했다.
- Qwen 3.5 및 3.6은 이번 Ollama 0.40.11에서 safetensors와 MLX runner를 선택했고, Qwen 3 8B는 GGUF와 llamacpp runner였다. 양자화와 runner를 통일한 순수 파라미터 비교가 아니라 실제 설치된 배포 조합 비교다.
- 첫 출력은 첫 비어 있지 않은 응답 조각이다. JSON 제안은 생성 완료 후 사용할 수 있으므로 첫 출력 지연을 화면에 제안이 뜨는 시간으로 해석하지 않는다.
- 전체 지연은 서버에서 실제 제안 생성과 파서 및 후처리, 메모리 샘플 종료까지다. UI 네트워크 왕복과 음성 인식 지연은 포함하지 않는다.
- 별도 준비 요청 시간은 16GB 9B 3.76초, 8B 2.52초, 32GB 9B 2.05초, 35B 15.49초였다. 이는 OS 재부팅 후 콜드 스타트 측정이 아니다.

## Memory
- 각 성공 요청의 Ollama size_vram은 size와 같았다. 이는 Ollama의 GPU 적재 보고이며 GPU 사용률 계측이 아니다.
- 35B의 최대 resident size는 약 24.77GiB였다. 32GB 호스트의 vm_stat 샘플 최대는 29.78GiB였고 적재 후 swap 사용 약 438MiB, 마지막 약 414MiB를 관찰했다. GPU 한도나 OS 설정을 바꾸지 않았다.
- 16GB의 9B 측정은 약 528MiB의 기존 swap이 있는 상태였으며 측정 중 증가하지 않았다. 9B를 스왑 없이 운영할 수 있다고 단정하지 않는다.
- 호스트 수치는 250ms 간격으로 total minus free inactive speculative를 계산한 샘플 최대다. 다른 앱과 OS를 포함하며 정확한 allocator peak가 아니다.

## Output Review
한국어 품질을 사람에게 블라인드 평가받지 않았으며 정확도 점수는 산출하지 않았다. UI에는 실제 원본과 후처리 결과를 보관하고 사용자 품질 판정을 저장할 수 있다.

- 35B는 주말 부산 발화에 부산 여행지, 주말 활동, 부산 음식처럼 짧은 명사구를 생성했다. 9B는 어디 갔어요, 누구와 함께였어요 등 문장형이 관찰되어 형식 준수가 더 약했다.
- 35B도 이미 알려진 정보를 반복하는 제안이 남았다. 지하철을 잘못 타서 늦었다는 발화에 늦은 이유가 포함되는 사례가 있어 완전한 정확성을 보장하지 않는다.
- 4B는 발음이 어렵다는 발화에 음식 관련 제안을 생성하는 등 주제 이탈도 관찰했다.

## Example
- Input: 주말에 부산에 다녀왔어요
- Steps: 같은 입력과 프로덕션 프롬프트로 서버와 모델별 생성, 원본 및 후처리 결과 저장
- Expected result: 지연과 출력이 함께 검토되며 첫 출력만으로 2초 목표 통과 판정하지 않음

## Reproduction
실행 방법은 [Model Lab Guide](../guides/10-mac-model-lab.md), 측정 구현은 [Design](../design/10-mac-model-lab.md), 테스트 조건은 [Scenarios](../testing/scenarios/10-mac-model-lab.md)를 따른다. CLI label final로 기록한 각 조합의 최신 완료 실행을 표에 사용했다. 원본은 로컬 UI의 저장 결과에서 확인한다.

## Sources
모델 태그는 [Qwen 3.5 9B](https://ollama.com/library/qwen3.5:9b), [Qwen 3.5 4B](https://ollama.com/library/qwen3.5:4b), [Qwen 3.6 35B](https://ollama.com/library/qwen3.6:35b) 공식 목록에서 확인했다. 위 성능 수치는 이 프로젝트의 실제 실행 결과다.
