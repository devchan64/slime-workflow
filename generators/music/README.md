# 배경음악 생성 워크플로우

현행 음악 생성기는 **MiniMax Music 3**입니다. HeartMuLa는 사용 중단되었습니다. 기존 음원과 이력을 보존하고 MiniMax에서 맵 예제와 Demucs MR 분리 환경을 계속 사용합니다.

MiniMax-Music3는 공용 `.venv`의 ROCm PyTorch와 공용 Diffusers를 사용한다. 가용 VRAM이 32GiB 이상이면 구성요소를 하나씩 GPU에 올리고, 그 미만이면 CPU 오프로딩과 언어 모델 레이어 스트리밍을 사용한다. 모델 준비는 `.venv/bin/python tools/manager.py model prepare music-minimax`, 5초 생성은 `.venv/bin/python tools/manager.py command music-minimax generate --prompt "soft flute" --duration-seconds 5 --seed 7`을 사용한다. [과거 전환·실험 기록](HISTORY.md)은 재현 참고용이다.

## 맵 예제와 MR 분리

[MiniMax 사용설명서](../music-minimax/README.md)를 따른다. [맵 예제 30개](minimax_maps.yaml)는 MiniMax 요청 형식으로 관리한다. 생성과 MR 분리는 모두 저장소의 공용 `.venv/bin/python`을 사용한다. 별도 HeartLib 설치는 필요 없다.

## HeartMuLa 이력

신규 생성·준비·재개는 중단했다. 오디오 생성이력에서 HeartMuLa를 선택해 과거 입력·원곡·MR·보컬과 로그를 확인한다. `.local/generation-history/music-heartmula/`의 작업과 색인은 그대로 유지한다. 작업 단위로 상태와 로그를 조회할 수 있다.

```sh
.venv/bin/python tools/manager.py command music-heartmula status <생성ID>
.venv/bin/python tools/manager.py command music-heartmula logs <생성ID>
```

## 공식 자료


- [HeartMuLa 모델 카드](https://huggingface.co/HeartMuLa/HeartMuLa-oss-3B-happy-new-year), [HeartCodec](https://huggingface.co/HeartMuLa/HeartCodec-oss-20260123), [HeartLib](https://github.com/HeartMuLa/heartlib): Apache-2.0 안내.
- [Demucs](https://github.com/facebookresearch/demucs): MIT 안내.
- 코드·가중치 재배포 조건과 생성 음악의 권리 검토는 구분한다. 사용 권한이 있는 가사를 입력하며 라이선스 표기만으로 결과의 비침해가 보장되지는 않는다.
