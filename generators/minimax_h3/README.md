# MiniMax H3 FL2VA 사용설명

MiniMax H3 FL2VA로 프롬프트와 선택한 이미지에 따라 영상과 오디오를 생성합니다. 생성 전 입력을 검토해 GPU 대기열에 접수하고, 생성 이력에서 진행 상태와 결과 영상·프레임을 확인할 수 있습니다.

## 사용 순서

1. 생성 모드를 선택하고, 모드에 필요한 첫 프레임 또는 마지막 프레임 이미지를 첨부합니다.
2. 장면·동작을 입력하고 필요하면 장면의 소리와 배경음악을 각각 입력합니다. 영상 길이, 스텝, Turbo 사용 여부와 시드도 설정합니다. 세 항목은 공식 필드명으로 결합되어 요청 검토에 표시됩니다. 이미지 모드에서는 첫 프레임과 마지막 프레임의 시점 안내도 자동 추가합니다. 마지막 프레임 시각은 `(프레임 수 - 1) / 24`초입니다. Weapon Combat 트리거는 안내보다 앞에 유지합니다. 프레임 시점 문구가 Diffusers에서 참조 이미지와 특별한 토큰으로 연결되는지는 검증되지 않았습니다. 선택 항목은 비워 두면 제외되며, 소리나 음악이 없도록 지시하려면 해당 항목에 `N/A`를 입력합니다.
3. **생성 요청 검토**에서 입력과 GPU 대기열을 확인하고 접수합니다.
4. 생성 이력에서 진행 상태와 결과를 확인합니다. 이력의 입력 보기를 통해 저장된 입력도 확인할 수 있습니다.

기본값은 **832×480, 124프레임·24fps(약 5.17초), Turbo 사용·4스텝, 시드 42**입니다. 생성된 동작과 품질은 직접 검수해야 합니다.

## 생성 모드와 입력

| 모드 | 이미지 입력 | 현재 검증 상태 |
|---|---|---|
| 텍스트만 | 없음 | GPU 생성 미검증 |
| 첫 프레임 | 첫 이미지 필수 | 첫 이미지 기반 생성 확인 |
| 마지막 프레임 | 마지막 이미지 필수 | GPU 생성 미검증 |
| 첫·마지막 프레임 | 첫 이미지와 마지막 이미지 모두 필수 | 124·192프레임 GPU 생성 확인 |

프롬프트는 모든 모드에서 필수입니다. 화면은 입력 이미지를 흰 여백과 함께 832×480으로 맞추며, API에는 832×480 PNG를 전달합니다. 첫·마지막 프레임은 조건으로 사용되며 픽셀 완전 일치를 보장하지 않습니다.

## 영상 길이와 해상도

- **영상 길이:** 22·39프레임(약 0.92·1.63초, 실험) 또는 124\~345프레임을 17프레임 간격으로 선택합니다. 24fps에서 약 5.17\~14.38초입니다.
- **길이 제한:** [모델 카드](https://huggingface.co/MiniMaxAI/MiniMax-H3)는 4\~15초를 명시하지만, 현재 [Diffusers 파이프라인](https://huggingface.co/docs/diffusers/main/en/api/pipelines/minimax_h3)은 5\~15초와 `17n+5` 프레임 정렬을 적용합니다. 22·39프레임은 공식 범위 밖이며 실행 시 해당 작업에 한해 Diffusers 최소 길이 검사를 완화하는 미검증 실험입니다. 이외의 과거 짧은 실험 이력은 조회만 가능합니다.
- **해상도:** 화면의 새 생성은 832×480입니다. 기존 768×448 이력도 조회할 수 있습니다. 두 해상도는 모델의 일반 학습 해상도보다 낮은 실험 설정이며 2K 재생성은 제공하지 않습니다.

기록된 GPU 성공 사례와 다른 길이·모드의 결과는 별도 검증이 필요하며, 메모리 부족이나 실행 실패가 발생할 수 있습니다.

## 소리와 음악 프롬프트

[공식 FL2VA 프롬프트 작성 가이드](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md)는 장면·동작을 `integrated_multimodal_description`, 환경음과 발소리·검소리 같은 동작음을 `overall_soundscape`, 장면 밖 배경음악을 `non_diegetic_music`으로 구분해 설명합니다. 예를 들어 효과음은 원하고 배경음악은 원하지 않으면 다음처럼 작성할 수 있습니다.

```text
For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.

integrated_multimodal_description: [Shot 1] The swordsman advances and slashes once.

overall_soundscape: Footsteps and one sword swish.

non_diegetic_music: N/A
```

`non_diegetic_music: N/A`는 배경음악이 없다는 지시이며 효과음까지 음소거하는 뜻은 아닙니다. `overall_soundscape: N/A`는 전체 영상에 완전한 무음을 명시적으로 원하는 경우에만 사용합니다. 장면 속 인물이 실제로 듣는 음악은 장면 설명에 기술합니다. 간단한 자유 문장 `No music`도 입력할 수 있지만 공식 가이드의 구조화된 표기와는 다르며, 효과음의 유무를 명확히 지정하지 않습니다.

현재 생성기는 영상과 오디오를 함께 생성합니다. 프롬프트는 소리를 원하는 방향으로 유도하는 지시이며 음악 배제나 완전한 무음을 보장하지 않으므로 결과를 직접 확인해야 합니다. 완전한 무음 파일이 필요하면 생성 후 오디오 트랙을 제거합니다.

## 스텝과 Turbo

Turbo 설정은 선택 사항이며 생략한 기존 요청·이력은 Turbo 사용으로 처리합니다. `steps`는 Diffusers `num_inference_steps` 인자와 동일하며 그대로 전달합니다. 종료 지점이 포함되므로 실제 모델 평가는 일반적으로 입력값보다 1회 적습니다. Turbo는 4·8과 기존 이력 복원용 5·7·9를, 미사용은 2\~51을 선택할 수 있습니다. 이전 방식의 저장 이력은 실제 실행 조건을 보존하도록 복원 시 공식 인자로 변환합니다.

동작 LoRA는 **사용 안 함**, Weapon Combat V1, Combat Base V2 중 하나를 선택하며 강도는 0 초과 1 이하입니다. Turbo와 함께 사용할 수 있으나 동작 LoRA와 Turbo 중첩의 GPU 결과와 품질은 검증 중입니다. Motion Repair V2는 Ref2VA 영상 편집기에서 선택합니다. Weapon Combat 제작자는 다른 강한 동작 LoRA와의 중첩을 권장하지 않습니다. 저장 이력에 선택과 강도를 기록하며 과거 Weapon Combat 실험도 복원합니다. 가중치 형식을 변환할 때 배율은 alpha와 rank가 같다고 가정합니다.

### 동작 LoRA 사용과 확인 사례

- 한손검술 실험에서는 Weapon Combat LoRA를 사용해도 검을 쥔 손이 바뀐 것처럼 보이거나, 베기 중 몸이 돌아가고 발·무기 움직임이 부자연스러운 결과가 관찰됐습니다. 한손 사용과 손 유지 지시만으로 해결되지 않은 사례가 있으므로 실제 영상과 프레임에서 검을 쥔 손, 무기 궤적, 스탠스와 발 이동을 확인해야 합니다. 이 관찰은 사용한 입력과 설정의 실험 결과이며 모든 한손검 동작에서 동일한 문제가 발생한다는 뜻은 아닙니다.

- [Weapon Combat V1 모델 카드](https://huggingface.co/JOKER141/MiniMax-H3-Weapon-Combat-LoRA)는 무기 궤적과 연속 동작을 목표로 하며 트리거 `BUNNY`를 명시합니다. Weapon Combat을 선택하면 트리거 `BUNNY`가 없으면 최종 프롬프트의 맨 윗줄에 단독으로 추가하고 다음 내용과 빈 줄로 구분합니다. 맨 윗줄에 단독으로 직접 입력한 트리거는 유지합니다. 그 외 위치에 `bunny`(대소문자 무관) 또는 `버니`가 포함되면 오류로 접수를 막습니다. 기존 이력은 조회할 수 있습니다. 최종 프롬프트는 요청 검토와 이력에서 확인할 수 있습니다. 카드의 강도 0.45는 한 커뮤니티 예시의 값이며 보편적 권장값으로 명시되어 있지는 않습니다. 제작자는 단독 사용을 권장하고 다른 강한 동작 LoRA와의 중첩이 불안정할 수 있다고 설명합니다. Turbo 중첩의 호환성은 별도 확인이 필요합니다.
- [Combat Base V2 모델 카드](https://huggingface.co/JOKER141/MiniMax-H3-Combat-Base-V2)는 트리거 없이 시작하고, 강한 동작이 필요할 때 `prfight2`를 사용할 것을 제안합니다. 제작자는 `res_multistep` + `simple` 또는 `euler` + `beta`를 권장합니다. 이 생성기의 Diffusers 스케줄러 설정이 해당 ComfyUI 조합과 동등한지는 확인하지 않았으며, 생성기에서 이 조합을 선택할 수 없습니다.
- 2026-11-30 작업 `2026-11-30_21-26-48-af230a5c`는 Radeon 8060S에서 832×480, 124프레임, 시드 1872768732, Turbo 4스텝과 Weapon Combat 0.45로 생성이 완료됐습니다. 실행 기록은 Turbo와 Weapon Combat 대상 각각 312개를 기록합니다. 프롬프트에는 `BUNNY`가 없었습니다. GPU 대기 제외 실행은 약 10분 38초였으며, 4프레임 간격 표본에서는 두 차례 공격이 보였지만 검을 다시 들고 한손·반대 방향 왕복 베기는 명확하지 않았습니다. 이 한 사례는 같은 시드의 미적용 결과와 다른 동작을 보였으나 LoRA의 일반적인 효과나 트리거 유무의 영향을 확정하지 않습니다.

현재 적용하는 [LightX2V FL2VA Turbo 8-step v1.0 LoRA](https://huggingface.co/lightx2v/Minimax-h3-Turbo/blob/main/minimax_h3_fl2v_turbo_8step_v1.0_bf16.safetensors)는 544p 혼합 비율로 학습한 모델입니다. 제작자의 [모델 사양](https://github.com/ModelTC/Minimax-H3-Turbo#1-model-specs)은 증류에 사용한 모델 평가 횟수를 8회, 권장 추론 횟수를 **8회 또는 4회**로 명시합니다. 공식 인자 기본값은 4이며 이 구현에서는 모델 평가 3회입니다. 모델 평가 4·8회는 공식 인자 5·9에 해당합니다. 이전 6회 평가 이력은 공식 인자 7로 복원됩니다. Turbo 미사용은 별도 실험입니다. 832×480 실행 환경에서 각 설정의 품질과 속도는 직접 비교해야 합니다.

## 프롬프트 작성

[MiniMax 공식 프롬프트 가이드](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/.agents/skills/h3-prompt-writing/references/base-en.txt)는 첫 이미지 기반 생성에서 **첫 이미지의 구도와 자세 → 동작 시작 → 이어지는 동작 → 마무리 자세** 순서로 묘사하도록 안내합니다. 이미지에서 유지할 인물, 의상, 소품, 위치를 밝히고 카메라와 동작의 순서도 구체적으로 적습니다. 동시에 일어나야 하는 동작은 그 관계를 직접 설명합니다.

### 상세 동작 지시의 한계와 비교 방법

공식 가이드의 구체적인 장면 서술은 프롬프트 작성 방법이지, 발 순서나 관절 움직임을 정확히 수행한다는 보장은 아닙니다. 세부 지시를 더 길게 적는 것만으로 결과가 개선된다고 가정하지 않습니다. 예를 들어 `2026-12-01_20-31-21-b79f04a5`에서는 앞발이 먼저 움직이고 뒷발이 따라오도록 지시했지만, 표본 검수에서는 뒷발을 먼저 모은 뒤 앞발을 내미는 모습에 가까웠습니다. 이는 해당 입력·설정의 단일 사례이며 모든 상세 지시가 실패한다는 뜻은 아닙니다.

발 순서처럼 세밀한 동작을 시험할 때는 같은 첫 이미지·시드·프레임 수·모델 설정을 유지하면서 동작 문장만 바꿉니다. 우선 `The swordsman performs an advance step toward the mannequin.`처럼 동작 이름과 목표를 간결하게 지시한 결과를 상세 지시 결과와 비교할 수 있습니다. 용어만으로 발 순서가 지켜지는지도 보장되지 않으므로 앞발과 뒷발의 실제 이동 순서·교차 여부·몸 방향을 프레임과 재생 영상으로 검수합니다. 필요하면 접근을 먼저 생성하고 적합한 프레임을 후속 동작의 시작으로 사용합니다.

공식 가이드는 영상에 보일 내용을 `integrated_multimodal_description`, 장면 속 소리를 `overall_soundscape`, 배경 음악을 `non_diegetic_music`으로 구분하는 형식을 제시합니다. 생성기의 장면·동작, 장면의 소리, 배경음악 입력란에 각각 작성하면 요청 시 해당 형식으로 결합됩니다. 기존 자유 형식 입력은 복원할 수 있으며, 구조화된 이력은 각 입력란으로 나뉩니다. 가이드의 첫 프레임 표기 `<Picture 1>`을 이 Diffusers 실행 경로에서 별도 토큰으로 처리하는지는 검증하지 않았습니다. 실제 기준 이미지는 이미지 선택란에 넣어야 합니다.

예를 들어, 한 걸음 전진하며 내려베는 동작은 다음처럼 작성할 수 있습니다.

```text
integrated_multimodal_description: [Shot 1] A full-body sword fighter in the reference image faces right against a plain white background. The camera holds a static side view. The fighter pushes off the rear foot and steps forward. As the foot travels, the hips and center of mass move forward and the right arm raises the sword overhead. While still stepping, the fighter makes one vertical downward slash, driven by the forward weight shift and rotation of the hips and torso. The advancing foot plants as the sword comes down, and the fighter follows through into a low, balanced stance. The steel sword remains in the right hand; the entire body and sword stay visible.

overall_soundscape: A footstep and clothing movement accompany the step, followed by the sound of the sword moving through the air.

non_diegetic_music: N/A
```

이 예시는 공식 형식을 적용한 시험안이며 생성 결과가 검증된 프롬프트는 아닙니다. 음악을 원하면 `non_diegetic_music`에 악기와 속도 등을 설명하고, 음악이 필요하지 않으면 예시처럼 `N/A`를 사용합니다. 모델이 소리를 생성하므로 전체 무음을 원할 때만 소리 항목에 무음을 명시합니다.

## 확인한 사용 경험

2026-11-24 Radeon 8060S에서 768×448 검술 시험은 발 전진과 검 들기가 나왔지만 내려베기는 완성되지 않았습니다. GPU 대기 제외 실행은 약 10분 20초였습니다.

같은 날 832×480 한손검 시험에서는 뒷발 전진과 수직 내려베기가 나왔습니다. 해당 생성은 약 17분 13초가 걸렸습니다. 한 차례 결과이므로 다른 입력의 품질을 보장하지 않습니다. 공식 형식으로 작성한 위 시험안의 효과는 아직 확인하지 않았습니다.

## 모델과 준비

Hugging Face Diffusers 0.43.0, MiniMax H3 FL2VA FP8 저장·GPU BF16 계산, INT8 텍스트 인코더, 선택 가능한 LightX2V Turbo LoRA, 공식 영상·오디오 VAE를 사용합니다. ROCm GPU에서 연산하며 CPU 추론이나 모델 오프로딩으로 자동 전환하지 않습니다. 파일 크기와 고정 런타임을 준비 상태에서 확인하고, 실행 시 모델 파일 SHA-256을 확인합니다. 구성요소가 없으면 준비 상태에 표시하며 자동으로 다른 모델을 사용하지 않습니다.

MiniMax H3 및 파생 가중치는 MiniMax H3 Community License와 개별 사용 허가 조건을 따릅니다. 기존 허가는 허가받은 사용자의 신청 내용에 따른 것으로, 타인에게 허가가 이전되는 것은 아닙니다. H3 출력은 관련 라이선스 조건에 따라 취급하세요.

## 헤르메스 대화 자동 보고

헤르메스 대화에서 제안을 확인하고 접수한 작업은 생성 완료 후 원 대화에 분석 보고서를 전달합니다. 생성 상태와 보고 상태는 별도로 표시합니다. 시각 모델을 사용할 수 없으면 관찰 불가로 기록하며, 영상 분석은 최종 MP4의 시작·중간·끝 표본과 첫 참조를 사용하므로 전체 동작과 재생 품질을 보증하지 않습니다. 오디오는 파일 정보만 확인하며 내용은 분석하지 않습니다. 독립 생성기에서 접수한 작업은 대화에 자동 연결하지 않습니다.

보고서 작성이 실패했거나 시각 관찰이 불가능했던 경우 대화의 보고 상태에서 재분석할 수 있습니다. 재분석은 생성 결과를 다시 만들지 않으며, 이전 보고서가 있으면 대화에 유지합니다. 시스템 메모리가 부족하면 분석을 대기하고 상태에 사유를 표시합니다.
