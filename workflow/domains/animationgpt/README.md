# AnimationGPT 모션 생성기

영어로 한 사람의 동작을 설명하면 전체 동작의 3차원 관절과 포즈 영상을 만든다. [AnimationGPT](https://github.com/fyyakaxyy/AnimationGPT)의 제작자 가중치를 로컬 CPU에서 실행한다. 손목 위치는 제공하지만 손가락·무기 형상·검끝 경로·상대·충돌은 출력하지 않는다.

## 웹 사용법

1. 관리 도구의 **모션·포즈 → AnimationGPT 모션 생성기**에서 모델 준비 상태를 확인한다.
2. 태그와 영어 지시문을 입력한다. 한 명의 진행 방향, 발을 딛는 순서, 팔 동작과 복귀를 짧게 적는다. 시드는 0~2147483647이다. 길이는 모델이 결정한다.
3. 포즈 영상용 각도(-180~180°), 화면 배율(0.1~1), 얼굴점 추정 여부를 고른다. 0°는 세계 좌표 기준이며 인물의 정면을 뜻하지 않는다.
4. **생성 요청 검토 → 모션 생성 시작**으로 접수한다. CPU에서 한 건씩 처리하고 창을 닫아도 작업은 유지된다. 공용 GPU 대기열을 사용하지 않는다. 같은 입력과 시드의 완료 기록이 있으면 전체 처리 시간의 중앙값을 표시한다.
5. **생성 이력과 결과**에서 작업을 열고 관절 재생, 시점 회전, 프레임 이동으로 접지와 손목 간격을 확인한다. 시점 변경은 저장된 영상에 영향을 주지 않는다. 결과 ZIP에는 원본 관절과 사용 가능한 포즈 영상이 들어 있다.

## 통합 CLI

워크플로 저장소에서 실행한다. GUI와 CLI가 동일한 명령 게이트웨이와 작업 이력을 사용한다.

```bash
./scripts/workflow.sh command animationgpt model-status
./scripts/workflow.sh command animationgpt generate --tag '롱소드·사선베기·r1' \
  --prompt 'A swordsman steps forward and swings a longsword diagonally downward with both hands.' \
  --seed 42 --yaw 90 --scale 0.8 --detach
./scripts/workflow.sh command animationgpt history
./scripts/workflow.sh command animationgpt status "$id"
./scripts/workflow.sh command animationgpt motion-export "$id" --output motion-r1.zip
./scripts/workflow.sh command animationgpt motion-preview "$id" > preview-r1.json
```

접수 응답의 작업 ID를 id에 넣는다. --detach를 생략하면 완료까지 기다린다. --include-face는 얼굴점 추정 옵션이다. 취소하려는 작업에만 `cancel "$id"`를 사용한다. 중단 지점 재개는 지원하지 않는다. 저장된 입력을 불러와 새 태그로 접수할 수 있다.

## 출력과 검수

- joints.npy는 20fps HumanML3D 22관절 배열이며 모양은 [프레임 수, 22, 3]이다. motion.json과 result.json에는 시드, 모델 해시, 소스 리비전, 프레임 수와 투영 결과가 기록된다.
- pose/pose-001.mp4는 832×480, 16fps의 BODY18 직접 투영이다. pose/pose-export.json에서 프레임 대응을 확인한다. 변환 결과가 5~129프레임 범위를 벗어나면 자동 절단하지 않고 관절과 사유를 보관한다.
- 그림자·피부·의상과 무기 궤적은 포함하지 않는다. 얼굴점은 추정값이다. 손목 간격, 발 미끄러짐과 동작 순서를 직접 검수한다. 모션 시작·종료 토큰이 누락된 출력은 실패 처리한다.
- 관리 폴더는 .local/generation-history/animationgpt/jobs/작업ID/다. 이력 삭제는 입력·결과·로그를 영구 삭제한다. 선택 삭제는 history-delete, 전체 대상 확인은 history-reset-preview, 전체 삭제는 history-reset이다. 실행 중에는 삭제가 거절된다.

## 설치 기준

모델 관리에서 AnimationGPT 파일과 라이선스 상태를 확인한다. CLI 모델 준비 명령은 prepare다. 제작자 가중치는 Samba 백업에서 복원하며, 실행 환경은 별도다. .local/animationgpt/upstream에 [MotionGPT 고정 소스](https://github.com/OpenMotionLab/MotionGPT/tree/001aaca8d0ee218fc17f8265d11ac124044fe42f)를 준비한다. .local/animationgpt-legacy/venv에는 Python 3.10, CPU PyTorch 2.0.1과 Transformers 4.38.2가 필요하다. 관리 환경 .venv는 NumPy·imageio·imageio-ffmpeg를 사용한다. 실행 전 소스와 가중치를 다시 검사한다. [기존 연구 기록](RESEARCH.md)에 비교 실험을 보관한다.
