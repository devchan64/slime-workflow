# MiniMax H3 영상 편집 사용설명

원본 MP4와 편집 프롬프트로 무음 편집 영상을 생성합니다. 이력 새로고침을 누르면 열린 작업 상세가 닫힙니다. 원본 동작을 조건으로 사용하지만 결과는 재생성되므로 원본과 정확히 같거나 지시가 반드시 반영되지는 않습니다.

**헤르메스 메모리 자동 반환**은 워크플로 서버에서 기본으로 동작합니다. 별도 옵션이나 우선순위 변경은 필요 없습니다. 공용 대기열에서 유휴 헤르메스 상주 모델을 내리면 실행할 수 있는 작업인지 확인한 뒤 반환을 요청합니다. 진행 중인 대화나 다른 GPU 독점 작업을 중단하지 않습니다. 반환 후에도 메모리가 부족할 것으로 예상되면 대기 상태를 유지합니다.

## 입력과 출력 길이

참조 영상은 Diffusers 기본 규칙(짧은 변 768px 기준, 면적 제한 적용)으로 정규화합니다. 출력 해상도는 별도로 지정합니다. 짧은 동작을 5초 이상으로 비교할 때는 원본을 보존하고 마지막 프레임을 반복한 입력 사본을 준비할 수 있습니다. 예를 들어 24fps 56프레임 뒤에 68장을 붙여 124프레임으로 맞춥니다. 원래 동작 구간과 연장 구간을 따로 검수하세요.

- 원본 영상: 512×512, 768×512, 512×768, 768×768, 1024×1024 또는 1344×768, 12fps 또는 24fps, 22~345프레임의 MP4 한 개, 최대 27MiB. 파일의 실제 FPS를 참조 인코더에 전달합니다. 12fps 원본은 사전 변환 없이 첨부하며 모델 내부에서 24fps 시간축에 맞춥니다. 예를 들어 79프레임·12fps 원본에는 같은 길이의 158프레임 출력을 선택할 수 있습니다.
- 출력 영상: 512×512(기본), 768×512, 512×768, 768×768, 1024×1024, 1344×768 또는 1920×1088, 24fps. 원본과 출력을 별도로 선택합니다. 768×768을 포함한 실험 옵션은 GPU 실행과 품질 검수가 필요합니다. 39~345프레임을 17프레임 간격으로 선택합니다. 기본값은 124프레임(약 5.17초)입니다.
- 출력보다 긴 원본은 출력 길이에서 잘립니다. 원본이 짧으면 이후 구간에는 참조 영상이 없습니다. 참조 영상 인코더는 사용 가능한 원본의 끝을 `17n+5`에 맞춰 자를 수 있습니다. 예를 들어 109프레임 원본은 최대 107프레임이 참조됩니다.
- 불투명 PNG 참조 이미지는 최대 9장까지 선택할 수 있습니다. 프롬프트에 유지할 인물·배경·동작과 바꿀 내용을 적습니다. 원본 오디오는 참조하지 않습니다. 오디오 VAE 디코딩을 생략하고 무음 MP4와 프레임을 저장합니다.

[공식 모델 카드](https://huggingface.co/MiniMaxAI/MiniMax-H3)는 4~15초 출력을 설명합니다. 현재 [Diffusers 파이프라인](https://huggingface.co/docs/diffusers/main/en/api/pipelines/minimax_h3)은 5~15초 범위와 `17n+5` 프레임 정렬을 적용하므로 기본 지원 범위는 124~345프레임입니다. 39·56·73·90·107프레임은 최소 길이 검사를 완화한 실험 옵션입니다. 더 긴 출력은 GPU 메모리와 실행 시간이 늘며 실제 실행 검증이 필요합니다.

## 영역 지정과 원본 보호

**H3 Inpainting**과 **Person Remover V1**은 실험 기능입니다. 둘 다 원본과 같은 해상도, 고정 24fps, 39~345프레임(17 간격)을 사용합니다. 짧은 입력을 임의로 늘리지 않습니다. 실험 시작값은 Diffusers 13스텝(12회 평가), Turbo·Motion Repair·Vanish 끔입니다. 일반 편집과 객체 제거의 기존 설정은 그대로 유지됩니다.

1. 편집 유형을 선택하고 원본 MP4를 불러옵니다. 처음에는 영상 전체가 보입니다. 확대 메뉴에서 1×, 2×, 4×로 바꿀 수 있습니다. 프레임 번호는 화면에서 1부터 시작합니다. 원본 교체 전에는 **마스크 사본 저장**을 누르세요. 다른 파일로 교체하면 이전 마스크가 해제됩니다.
2. **영역 편집**에서 인물·무기·그림자·효과를 따로 그립니다. 브러시, 지우개, 세 점 이상 찍은 뒤 **면 채우기**를 사용할 수 있습니다. 흑백 PNG 여러 장을 선택하면 현재 프레임부터 파일명 숫자순으로 해당 레이어를 교체합니다. 흰색은 포함, 검은색은 제외입니다. 빈 구간은 빈 프레임으로 유지합니다.
3. 남길 손과 검은 **보호**에 그립니다. 겹치는 픽셀 수와 검 교차, 퇴장 구간을 확대해 확인합니다. 끝 프레임을 정해 복사하면 그 구간의 같은 레이어를 덮어씁니다. 최근 12회 변경까지 되돌릴 수 있습니다.
4. **모델 영역**의 녹색은 대상 확장(기본 5px, 최대 32px) 후 보호를 뺀 범위입니다. 합성은 원래 그린 범위 안에서만 이루어집니다. 안쪽 경계(0~16px)는 선형 색공간에서 혼합합니다. 보호 및 바깥 픽셀은 기준 RGB와 일치해야 저장됩니다. MP4는 손실 압축이므로 PNG로 판정하세요.
5. 참조를 생략하면 원본 첫 장을 사용합니다. 첫 장에 제거 대상이 있으면 같은 구도의 깨끗한 PNG를 첨부하세요. 첫 프레임에 편집 영역이 있는데 참조가 없으면 접수가 거절됩니다. 검과 손이 가려진 곳은 원본 복사만으로 복원되지 않습니다.
6. **기존 후보 MP4 비교**에서 원본·후보·합성·흰색 채움을 확인합니다. 길이와 종횡비가 같은 후보를 사용하고 타점이나 위치가 밀리면 합성을 보류하세요. 비교 화면은 경계 혼합 전입니다. 배경 전체를 흰색으로 만들려면 그 배경을 편집 영역에 포함하세요.

### 처리기 선택과 설치

- [H3 Inpainting 고정 블록](https://huggingface.co/diffusers-modular/minimax-h3-inpainting/blob/b2689ca8dfde829808c6c4d9039f9214507e257e/minimax_h3_inpaint_blocks.py)을 `.local/minimax-h3-ref2va/inpaint.py`에 둡니다. 검증한 로컬 코드가 원본 RGB, FPS, 시간별 이진 마스크, 이미지 참조를 따로 받습니다. 프롬프트에는 `<Picture 1>`과 채울 장면을 설명합니다. 잠재 공간에서는 주변 픽셀과 시간이 묶이므로 최종 합성으로 보존 범위를 고정합니다.
- [Person Remover V1](https://huggingface.co/akatz-ai/MiniMax-H3-Person-Remover-LoRA/tree/fe136b3dc93aea993b9f194d48ea9859fdc2de14)의 지역별 라이선스와 이용 허가를 확인한 뒤 `H3-Person-Remover-V1.safetensors`를 `.model/minimax-h3-motion-loras/`에 둡니다. 강도 1.0, 원본 크기의 깨끗한 첫 장과 녹색 가이드 영상을 사용합니다. 녹색 인물을 지우고 배경과 나머지 동작을 유지하라고 지시합니다. 로컬 Diffusers 단일 추론은 제작자의 ComfyUI Relay 22프레임 창·18프레임 이력과 er_sde/simple 스케줄러를 재현하지 않습니다.
- 작업 접수와 실행 때 `masked.py`에 고정한 SHA-256을 확인합니다. 준비 상태는 `.venv/bin/python tools/manager.py command minimax-h3-ref2va model-status`의 `mask_ready`에서 확인하세요. 파일 준비만으로 추론 성공이나 품질이 보장되지는 않습니다.

### CPU 추적과 후보 재합성

저장한 마스크 사본을 사용합니다. 아래 명령은 slime-workflow 루트에서 실행합니다. 경로는 자신의 입력과 새 검수본 이름으로 바꾸세요. 두 작업 모두 GPU 대기열을 사용하지 않습니다.

```bash
PYTHON=.local/venvs/wan-fun-rocm/bin/python
"$PYTHON" -m workflow.common.video_mask_tracking source.mp4 mask-edit.json tracked-r1.json person 10 16 36
"$PYTHON" -m workflow.common.video_composite source.mp4 tracked-r1.json result-r1 --candidate candidate.mp4
"$PYTHON" -m workflow.common.video_composite source.mp4 tracked-r1.json white-r1 --white
```

- 추적 인자는 레이어(`person`, `weapon`, `shadow`, `effect`, `protect`), 시작·기준·끝 번호입니다. 기준 마스크에서 앞뒤로 광학 흐름을 계산합니다. 해당 레이어가 이미 있는 프레임은 새 기준으로 삼습니다. 면적이 35% 넘게 변하거나 사라지면 해당 방향을 멈춥니다. SAM이나 인물 인식은 사용하지 않습니다. 대상이 등장한 구간만 지정하고 **마스크 사본 불러오기**로 결과를 열어 검과 손의 교차, 잔상, 오추적을 수정하세요.
- 완료 이력의 `attempts/시도ID/preview.mp4`를 직접 지정하면 결과 기록의 해시를 확인한 뒤 같은 시도의 원본 PNG를 사용합니다. 독립 MP4와 GUI 모델 작업은 업로드한 MP4의 RGB 디코딩 결과를 기준으로 합니다. 후보만 같은 비율로 원본 크기에 맞춥니다. 새 폴더에 PNG와 입력 출처·해시·프레임 수가 담긴 `composition.json`을 저장합니다.
- API에서는 저장한 JSON을 `mask_edit` 객체로 보내고 `turbo`를 false로 설정합니다. `method`는 `inpaint` 또는 `person`, `source`는 MP4 SHA-256, `expand`와 `feather`는 정수 픽셀입니다. `layers`는 0번부터 프레임당 한 객체이고 각 값은 원본 크기 단일 채널 8비트 PNG의 Base64입니다. 빈 프레임도 `{}`로 포함합니다. 전체 사본 한도는 6MiB입니다. 새 작업 폴더에 `mask-edit.json`을 분리 저장하고 이력 복원과 재개 시 해시를 검증합니다.

## 원본 동작을 유지하는 복장 교체

라이트 아머 대기 모션 검수에서 4방향 복장 시트의 사선 전신을 그대로 첨부하자 캐릭터가 참조 그림의 자세를 따라가는 현상이 관찰됐습니다. 복장만 교체할 때는 다음 순서로 참조를 준비하는 것을 권장합니다.

1. 크기와 여백을 맞춘 **최종 입력 MP4**에서 첫 프레임을 추출합니다. 기존 작업을 다시 편집할 때는 해당 작업에 저장된 입력 MP4를 사용합니다.
2. 추출한 프레임을 편집 원본으로 삼아 옷과 장비만 바꿉니다. 4방향 복장 시트는 이 단계에서 재질·색·장비 형태를 확인하는 데 사용합니다.
3. 원본 첫 프레임과 착장 이미지를 같은 크기로 겹쳐 봅니다. 얼굴 방향, 양손 위치, 발 간격과 발바닥 접지선, 머리 위 여백이 맞는지 확인합니다. 장갑과 부츠처럼 옷 때문에 윤곽이 달라지는 부위는 손목과 발목 위치를 기준으로 봅니다.
4. 원본 MP4를 동작 입력으로, 착장 이미지를 복장 참조 PNG로 첨부합니다. 프롬프트에는 자세·움직임·구도는 `<Video 1>`, 의상은 `<Picture 1>`에서 가져오도록 적습니다.

효과를 비교할 때는 원본 MP4·프롬프트·시드·생성 설정을 유지하고 참조 PNG만 교체합니다. 생성 후에는 첫 자세와 함께 중간 프레임의 대기 동작, 마지막 프레임에서 다음 루프로 이어지는 접지를 확인합니다.

## H3-Vanish-Anything 객체 제거

[배포 모델](https://huggingface.co/subash/H3-Vanish-Anything)의 사용 허가 범위를 확인하고 `h3_vanish_anything.safetensors`를 `.model/minimax-h3-motion-loras/`에 둡니다. 배포 리비전은 `9194e61a0784a65aa6c4577be4f64279b234dcfc`입니다. 모델 상태에서 크기를 검사하고 실행 직전에 [고정 SHA-256](vanish.py)을 대조합니다. 가중치는 저장소에 포함하지 않습니다.

1. **편집 유형 → 객체 제거**를 선택하고 원본 MP4를 첨부합니다. 미리보기에서 해상도와 평균 FPS, 프레임 수를 확인합니다. 기존 작업은 기본적으로 꺼져 있습니다. CLI는 요청 JSON에 `"vanish_weight": 1.6`을 추가합니다. 끌 때는 키를 생략합니다.
2. 제거 지시 칸에 `Remove the man in blue on the left, his sword and the sparks.`처럼 지울 대상과 위치를 한 문장으로 적습니다. 이때 항목명 없이 원문이 전달됩니다. 검수 화면에서 최종 문구와 강도를 확인합니다.
3. 강도는 0 초과 2 이하입니다. 1.6부터 시작하고 잔여물이 있으면 2.0과 비교합니다. 첫 대조에서는 Turbo와 Motion Repair를 끕니다. 객체 제거 선택과 권장 설정 일괄 적용은 두 옵션을 끄고 강도 1.6과 시험 13스텝을 적용합니다. 이력 복원은 저장값을 유지합니다. 일반 편집과 모션 보정은 Turbo 8스텝으로 시작합니다. 배포자의 ComfyUI 예시는 시험 12회·최종 25회입니다. Diffusers의 모델 평가 횟수를 맞추려면 각각 13·26스텝을 선택합니다. 두 환경의 결과가 같다는 보장은 없습니다. 대기 중에는 현재 생성 작업에서 순번과 대기 사유를 확인합니다.
4. 가려진 부분은 새로 그려집니다. 가람의 검과 상대 검이 교차한 지점, 손가락·검끝의 소실, 섬광 잔여물과 배경 흔들림을 원본과 대조합니다. 배포 예시는 BF16 기반이며 로컬 FP8 품질 및 다른 LoRA와의 결합은 별도 검증이 필요합니다.

## 프롬프트 작성

[공식 Ref2VA 프롬프트 가이드](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md)는 참조 대상 정의(`subject_definitions`), 작업 요약(`summary`), 참조 유지 관계(`retention_analysis`), 상세 장면(`detailed_description`), 장면의 소리(`overall_soundscape`), 배경음악(`non_diegetic_music`)을 순서대로 작성하도록 안내합니다. 화면에서 항목별로 입력하면 비어 있지 않은 항목을 순서대로 합쳐 요청 검토와 이력에 표시합니다. 상세 장면만 필수이며, 단순한 지시도 사용할 수 있습니다. 소리와 음악 항목은 프롬프트에만 반영되며 출력 영상에는 음원이 포함되지 않습니다.

원본 편집 영상은 `<Video 1>`, 이미지 출처는 선택 순서대로 `<Picture 1>`, `<Picture 2>` 등으로 설명할 수 있습니다. 인물·화풍·동작 등 실제 참조할 대상은 `<Subject 1>`처럼 정의하고 출처와 관계를 직접 설명합니다. 예를 들어 원본 영상은 `<Video 1> is the source video for the target video edit.`로 지정할 수 있습니다. 이미지가 영상의 실제 첫 프레임이라는 의미를 자동으로 부여하지 않으며, 이미지가 제공하는 특징과 유지·변경 여부를 사용자가 결정합니다. 이 화면의 원본 오디오는 입력으로 사용되지 않으므로 오디오 복사·참조를 지정해도 원본 음원이 전달되지 않습니다. 각 표기의 특별한 토큰 처리 여부와 효과는 현재 실행 경로에서 검증되지 않았습니다. 기존 자유 형식 프롬프트는 상세 장면 입력란으로 복원됩니다.

### 원본 영상에서 일부 대상을 지우는 편집

[공식 Ref2VA 가이드](https://huggingface.co/MiniMaxAI/MiniMax-H3/raw/main/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md)의 편집 형식을 사용합니다. 아래는 MP4 한 개만 사용한 가람 흘리기 r10의 입력 예시입니다. 화면에서는 항목명 아래의 내용만 각 입력란에 넣습니다. CLI에서는 전체를 하나의 프롬프트로 전달합니다.

```text
subject_definitions:
<Video 1> is the source video for the target video edit.
<Subject 1> is Garam in <Video 1>, the barefoot brown-haired swordsman on the right wearing a sleeveless taupe top and dark shorts, including his own two-handed longsword.

summary:
[video editing] The target video is an edited version of <Video 1>. Remove the blue-clad opponent, his entire sword, his shadow and all visual effects. Keep <Subject 1> performing the original movement alone against the clean white background.

retention_analysis:
<Video 1> (scene composition in [Shot 1]): partially_preserved - retain the static side camera, framing, white background and timing while replacing the opponent, his weapon and all impact effects with plain white space.
<Subject 1> (appears in [Shot 1]): fully_preserved - retain Garam's original appearance, costume, proportions, position, footwork, grip, sword length, blade path and movement timing.

detailed_description:
[Shot 1] In the static full-body side view of <Video 1>, only <Subject 1>, the brown-haired swordsman on the right in a taupe top and dark shorts, stands barefoot facing left in the opening guard. The left side is clean white space into which his own sword extends. He deflects, steps forward, makes the same diagonal countercut and returns to guard in the original rhythm. Follow the blade attached to his hands continuously, including its full reach to the left. Restore any obscured portions as a single straight steel blade with a consistent length, intact crossguard and two hands on the grip. Keep the white background uniform wherever the other swordsman, his shadow or his blade appeared, including the entering and exiting blade tips. Maintain sharp outlines and steady lighting without contact flashes, sparks, radial lines, glow, trails, ghost blades or afterimages.

overall_soundscape: N/A

non_diegetic_music: N/A
```

대상 정의와 유지 관계는 라벨마다 한 줄씩 씁니다. 화면 구성 일부를 바꾸는 영상과 그대로 유지할 인물을 구분합니다. 특성을 다른 대상에 옮길 때는 `attribute_transfer`, 분위기나 구도만 느슨하게 참고할 때는 `weak_reference`를 씁니다. 이 표기는 모델에 보내는 텍스트이며 영역 마스크나 보존 강도 설정으로 동작하지 않습니다. 실제 결과에서 제거와 동작 보존을 각각 확인합니다.

## 임시 파일 경로

접수 전 MP4 검사는 저장소의 `.tmp/minimax-h3-ref2va-validation/`에서 수행하며 검사 후 임시 사본을 삭제합니다. GPU 작업자는 PyTorch 초기화 전에 Python 임시 디렉터리와 `TMPDIR`, `TMP`, `TEMP`를 해당 실행의 `attempts/<시도 ID>/runtime-tmp/`로 설정합니다. 실제 설정 경로는 작업 로그의 ‘임시 작업 경로’에서 확인할 수 있습니다.

## Comfy Kitchen INT8 Attention 실험

기본값은 PyTorch SDPA입니다. ROCm 작업자용 선택 패키지는 저장소 루트에서 별도로 설치합니다.

```sh
.local/venvs/wan-fun-rocm/bin/python -m pip install --no-deps --target .local/minimax-h3-ref2va/ck-0.2.42 comfy-kitchen==0.2.42
```

편집기에서 **Comfy Kitchen INT8 Attention · 실험**을 켜거나 요청에 `"attention_backend": "comfy_kitchen_int8"`을 추가합니다. 생략하거나 `"sdpa"`를 지정하면 기본 경로를 사용합니다. Turbo, Vanish와 독립적으로 선택하며 기존 이력을 복원할 때는 저장값을 따릅니다. 상태 조회의 `ck_int8_installed`는 파일 존재만 확인합니다. GPU 작업자가 HIP 지원 여부를 검사하며 실패하면 중단합니다.

적용 범위는 기존 Ref2VA Transformer의 마스크 없는 BF16 자기 어텐션입니다. INT8 내부 양자화로 출력이 달라질 수 있습니다. 실제 선택과 분할은 `runtime-environment.json`, `contiguous-attention.jsonl`에서 확인합니다. 분할 시 INT8 임시 버퍼 예산을 각 그룹의 BF16 텐서 2개분만큼 추가합니다.

```sh
.venv/bin/python workflow/generators/minimax_h3_ref2va/benchmark_attention.py
```

위 명령은 공용 GPU 대기열에 한 건을 추가합니다. 출력된 폴더의 `status.json`에서 완료를 확인한 뒤 `benchmark.json`을 읽습니다. 3,520과 63,134토큰에서 동일한 합성 BF16 Q/K/V를 사용합니다. 각 경로를 한 번 예열한 뒤 순서를 교대로 바꿔 6회 측정합니다. GPU 시간에는 연속 배치 복사, 양자화와 그룹 출력 결합을 포함합니다. 피크는 입력 외 PyTorch 추가 할당량입니다. 대기, 모델 로드, 영상 인코딩·디코딩은 제외합니다. 마지막 쌍의 전체 원소로 오차를 계산합니다. 실제 영상의 품질과 전체 처리 시간은 별도 검증합니다.

## 어텐션 메모리 관리

각 호출에서 5 GiB를 남기고 Q/K/V 복사와 출력을 담을 수 있는 가장 큰 그룹(56, 14, 8, 4헤드)을 선택합니다. 분할 시 전체 토큰을 유지하고 그룹 출력을 미리 할당한 버퍼에 순서대로 씁니다. 4헤드도 들어가지 않으면 중단합니다. 이 계산은 커널 내부 할당까지 보장하지 않습니다. 시도별 `contiguous-attention.jsonl`의 `heads_per_chunk`는 호출 전에 선택한 크기이며 성공을 뜻하지 않습니다.

## 텍스트 인코더 해제

선택적 **인코딩 후 텍스트 인코더 해제**는 기본적으로 꺼져 있습니다. 켜면 참조 텍스트 인코딩 후 INT8 인코더를 CPU 사본 없이 해제하고 GPU 메모리 변화를 로그에 기록합니다. 기존 저장 입력의 `text_encoder_offload` 설정을 재사용하지만 이제 CPU 이동이 아니라 해제를 수행합니다. ROCm 및 현재 양자화 로더에서의 실제 효과와 생성 품질은 검증이 필요한 실험입니다.

## Turbo와 Motion Repair

- Turbo LoRA는 선택 사항이며 기본적으로 켜져 있습니다. 현재 설치된 가중치에 맞춰 **8스텝을 권장하며 새 요청의 기본값으로 사용합니다**. 4스텝은 실험 설정이고 5·7·9스텝은 기존 이력 복원용입니다.
- Turbo를 끄면 2~51스텝을 입력할 수 있습니다. Turbo 미사용 경로의 GPU 실행과 품질은 검증 전입니다. 기존 이력에 Turbo 설정이 없으면 기존과 같이 Turbo 사용으로 복원합니다.
- Motion Repair V2는 선택 사항이며 기본적으로 꺼져 있습니다. 켜면 강도를 0 초과 1 이하로 입력하고 Turbo 사용 여부와 조합할 수 있습니다. 선택적 트리거 `bunny_crisp_motion`은 체크하면 최종 프롬프트에 추가되며, 이미 포함되어 있으면 중복하지 않습니다. 적용된 프롬프트는 요청 검토와 이력에서 확인할 수 있습니다. 기본값 0.4는 [Ref2VA 사용 사례](https://huggingface.co/spaces/taowright/minimax-h3-ref2va/blob/main/README.md)를 참고한 실험값입니다. ComfyUI 가중치 변환 시 alpha와 rank가 같다고 가정합니다. Diffusers·FP8 환경에서 조합의 GPU 실행과 보정 효과는 검증 전입니다.

스텝은 Diffusers `num_inference_steps` 인자와 동일하며, 종료 지점을 포함하므로 실제 모델 평가는 일반적으로 입력값보다 1회 적습니다. 이전 이력은 실행 조건이 유지되도록 복원 시 공식 인자로 변환합니다. FP8 저장·BF16 GPU 계산, INT8 텍스트 인코더와 연속 배치 어텐션을 사용합니다. 입력 조건이 지원 범위를 벗어나거나 GPU 여유 메모리가 부족하면 작업을 중단합니다. 해상도별 생성은 실험 설정이며 생성 완료와 출력 품질은 별도로 확인해야 합니다. 입력 파일의 사본과 해시는 작업 기록에 보관됩니다.

MiniMax H3와 가중치의 라이선스 및 사용자의 개별 허가 조건이 적용됩니다.

### 비유한 값 진단

이력 태그가 정확히 `Ref2VA 유한값 진단`인 경우에만 실행 시도 폴더의 `finite-trace.jsonl`에 인코더와 VAE 및 Transformer의 검사 경계를 기록합니다. 첫 비유한 값 검출 시 스택과 형상을 기록하고 실패 처리합니다. Transformer SDPA 출력 검사에서 실패하면 입력을 `failed-sdpa.pt`로 보존합니다. 수치 검사와 동기화로 시간과 메모리 사용량이 달라집니다. 미검사 연산과 커널 내부의 발생 위치는 확정할 수 없습니다.
