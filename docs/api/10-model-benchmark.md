# Model Benchmark

POST /v1/benchmark는 기존 Bearer 인증을 요구한다. JSON text는 1~16000자의 발화다. 응답은 api_version과 input, model, suggestions, raw_output, first_output_s, total_s, generation_s, tokens_per_s, resident_models, sampled_host_peak_used_gb, quality를 포함한다. total_s는 앱 후처리를 포함하고 quality는 unreviewed다. 입력 오류는 400, 인증 오류는 401, 추론 실패는 503이다.

## Example
- Input: 인증 헤더와 {"text":"주말에 부산에 다녀왔어요."}
- Steps: 토큰 확인, 모델 잠금, 실제 제안 생성과 측정
- Expected result: 제안과 측정값 또는 명시적 오류

- [Design](../design/inference/10-mac-model-lab.md)
