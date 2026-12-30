# SAM 2.1 영상 분리

영상 편집기에서 MP4를 선택하고 **SAM 2.1 · 인물과 무기 분리**를 펼친다. 추적은 로컬 CPU에서 한 건씩 실행한다. Ref2VA 요청이나 GPU 예약은 발생하지 않는다. 전체 영상을 메모리에 올리므로 긴 영상은 가용 RAM을 확인한다.

## 준비

워크플로의 영상 실행 환경(`.local/venvs/wan-fun-rocm`)에 PyTorch, torchvision, Transformers(Sam2VideoModel, 5.23.0에서 확인), PyAV, Pillow가 필요하다. 관리 환경에는 OpenCV, Pillow, NumPy가 필요하다. [facebook/sam2.1-hiera-small 고정 리비전](https://huggingface.co/facebook/sam2.1-hiera-small/tree/ee5bba1d82bb8749febdf90f45e84b687142ba03)의 config.json, processor_config.json, preprocessor_config.json, video_preprocessor_config.json, model.safetensors를 `.model/sam2.1-hiera-small/`에 둔다. 실행 중에는 다운로드하지 않는다. 모델 SHA-256은 `0a4067b11ce1e23d5229203f11c718a823060d15a4b23fa2372a7d4b77cbbc60`이다.

## 입력과 실행

24fps 고정 MP4 한 개, 최대 27MiB, 22~107프레임. 해상도는 512×512, 768×512, 512×768, 768×768, 1024×1024, 1344×768을 지원한다. 첫 프레임의 왼쪽 위 픽셀을 (0,0)으로 두고 대상별로 `[x,y,포함 1 또는 제외 0]` 정수 목록을 작성한다. 대상은 1~4개, 각 1~64점이며 포함점이 하나 이상 필요하다. 가는 검은 별도 대상에 검날을 따라 여러 점을 찍고 몸통에 제외점을 찍는다. 아래는 1024×1024 예시다. 입력 영상에 맞춰 좌표와 태그를 바꾼다.

```bash
printf '%s\n' '[[[782,434,1],[780,544,1],[734,656,1],[730,788,1],[860,824,1],[716,902,1],[858,910,1]],[[688,628,1],[632,592,1],[548,536,1],[462,478,1],[714,642,1],[778,550,0],[744,660,0]]]' > points-r1.json
./scripts/workflow.sh command sam2 generate --video source.mp4 --points points-r1.json --tag '검사·흘리기·분리·r1' --detach
./scripts/workflow.sh command sam2 history
./scripts/workflow.sh command sam2 status "$id"
./scripts/workflow.sh command sam2 sam-preview "$id" --frame 1 --output first-r1.png
./scripts/workflow.sh command sam2 sam-export "$id" --output result-r1.zip
./scripts/workflow.sh command sam2 sam-masks "$id" --object 1 > masks-r1.json
```

`id`에는 접수한 작업 ID를 지정한다. --detach를 생략하면 완료까지 기다린다. 취소할 때만 `./scripts/workflow.sh command sam2 cancel "$id"`를 실행한다. 실행기가 다음 프레임 경계에서 중단을 확인한다. 창을 닫아도 작업은 유지된다. 이력은 `.local/generation-history/sam2/jobs/작업ID/`에서 공유한다.

## 결과 검수

ZIP은 업로드된 MP4의 디코딩 색상을 유지한 투명 합집합(output-000.png부터), 8비트 흑백 마스크(object-01-000.png부터), 원본 해시와 좌표·면적을 담은 tracking.json을 포함한다. 가려진 검날을 자동 복원하지 않는다. 소실 프레임과 검 교차 구간은 개별 확인한다.

39·56·73·90·107프레임인 같은 원본에서는 분리 이력에서 대상 번호와 공용 레이어를 고르고 전체 프레임을 교체할 수 있다. 선택 레이어가 덮어써지므로 먼저 사본을 저장한다. 남길 인물과 검은 보호로 지정하고, 지울 대상은 인물·무기 등으로 지정한다. 공용 사본은 6MiB 이하이다. [마스크 편집과 합성](../minimax_h3_ref2va/README.md#영역-지정과-원본-보호)에서 결과를 확인한다.

**분리 이력**에서 완료 작업을 열면 밝은 배경과 어두운 배경으로 전환하며 프레임별 합집합을 확인할 수 있다. 예상 시간은 처리한 프레임과 같은 크기·길이·대상 수의 완료 기록을 기준으로 갱신한다. CPU 단일 실행이라 GPU 대기열 우선순위와 중단 지점 재개는 제공하지 않는다. 다시 실행하려면 같은 영상을 열고 대상 점과 태그를 불러와 새 태그로 접수한다.

### 이력 정리

추적이 끝난 뒤 공용 이력 정리에서 대상 ID와 삭제 범위를 확인한다. CLI는 선택한 한 건에 `history-delete 작업ID`, 전체 대상 조회에 `history-reset-preview`, 전체 영구 삭제에 `history-reset`을 사용한다. 삭제 명령은 보관된 입력 사본·결과·작업 로그와 기록을 복구할 수 없게 삭제한다. 외부 원본과 직접 내려받은 결과는 유지된다.
