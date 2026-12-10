# 헤르메스 원고 관계 추출 비교 재현

워크플로 저장소 루트에서 실행한다. 평가 대상은 기존 두 원고의 링크 없는 구절 14개, 변경 영향 질문 4개, 첫 구절의 내용을 시민권 가격으로 교체한 수정 사례 1개다. 구절·정답·질문·프롬프트는 `implicit_impact.py`에 있다.

| 구성 | 실험 조건 |
| --- | --- |
| 생성 | Qwen3.8-27B-UD-IQ4_XS.gguf, llama3-8b-instruct-fp16.gguf |
| 임베딩 | Qwen3-Embedding-0.6B-f16.gguf, last pooling |
| 실행 환경 | AMD Ryzen AI MAX+ PRO 395, CPU 스레드 12개, llama-server fe22bbfa |
| 디코딩 | temperature 0, seed 7, 출력 한도 192토큰, 추론 비활성화 요청, 동일한 label·evidence JSON 스키마 |
| 검색 | 원문·제목 임베딩 코사인 유사도 80%, 질의 토큰 일치 비율 20%, 질문별 최대 3개. 관계 검색은 같은 순위에서 모델이 질문에 부여한 규칙에 해당하는 구절만 반환 |
| 입력 지문 SHA-256 | WARD-TOWERS.md = 17d56cbffcad9c93ebe85ab1d2e0e5c422e80558c0a98faa3c4cf56dace1fa23 |
| 입력 지문 SHA-256 | CITIZENS-AND-VISITORS.md = 2dc47f6959391d46795977b598ba8fc4235e5e176e490a2475112bbf5014e799 |

각 셸에서 실행 파일과 라이브러리 경로를 설정한다.

```bash
bin=.local/writer-agent/llama.cpp-b10964/build-rocm/bin
export LD_LIBRARY_PATH="$bin:/opt/rocm/lib"
```

한 셸에서 임베딩 서버를 유지한다.

```bash
"$bin/llama-server" -m .model/qwen3-embedding-0.6b/Qwen3-Embedding-0.6B-f16.gguf \
  --embedding --pooling last -ngl 0 -t 12 -c 2048 -np 1 --port 18275
```

다른 셸에서 생성 서버를 실행한다. 모델마다 서버를 교체해 순서대로 측정한다.

```bash
model=.model/qwen3.8-27b-iq4-xs/Qwen3.8-27B-UD-IQ4_XS.gguf
# Llama 실행 시 model=.model/kimodo/ollama/llama3-8b-instruct-fp16.gguf
"$bin/llama-server" -m "$model" -ngl 0 -t 12 -c 2048 -np 1 --reasoning-budget 0 --port 18274
```

서버 준비 후 각 모델의 결과를 별도 파일에 저장한다.

```bash
python3 -m generators.writer_agent.benchmarks.implicit_impact ../slime-server-private/docs/design \
  http://127.0.0.1:18275 http://127.0.0.1:18274 > qwen.json
# Llama 서버로 교체한 뒤 동일 명령의 출력 파일을 llama.json으로 변경한다.
python3 -m generators.writer_agent.benchmarks.score_relations qwen.json llama.json
```

정밀도는 예측한 양성 간선 중 규칙 ID가 맞은 비율, 재현율은 사전 표기한 양성 간선 9개 중 맞힌 비율이다. N은 간선 없음이다. 지연은 모델 적재와 임베딩 시간을 제외한 최초 14개 요청의 중앙값이다. 인용 일치 수는 반환한 문자열이 원문에 연속해서 나타나는지 측정하며, 인용이 선택한 규칙을 실제로 뒷받침하는지는 원문과 대조한다.
