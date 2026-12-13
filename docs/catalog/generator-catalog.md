# 도구 목록 · 생성기와 관리 기능

2026-11-25 운영 대화의 `/management/assistant/tools` 응답 33개를 기준으로 정리한 목록이다. 등록 이름과 제안 이름을 구분하며 일부 제안 이름을 카탈로그에 적용했으며 나머지는 검토 대상으로 유지한다. 목록은 기준 시점의 스냅샷이고 동적 맵·UI 항목은 실행 환경에 따라 달라진다. 실제 진입 가능 여부와 생성 성공을 보증하지 않는다.

## 이름과 분류 기준

- 생성기는 가능한 한 `모델 또는 서비스명 + 결과물 + 생성기`로 표기한다. 예: `Kimodo 모션 생성기`.
- 추출·편집·검수·관리·번역은 실제 행위를 이름에 사용한다. 생성 기능이 없는 항목에 생성기라는 이름을 붙이지 않는다.
- 화면에 보이는 명칭을 바꾸더라도 기존 ID, 서비스 이름, URL과 과거 이력은 호환성을 유지한다.
- 메뉴에 노출된 상태와 모델 파일 준비, 생성 서비스 실행 가능 상태는 각각 구분한다.

## 도구 검색과 독립 조회 페이지

도구 탐색은 이름·기능 검색과 분야 필터로 도구 카드를 찾는다. 카드의 ‘새 창에서 열기’는 현재 대화와 검색 결과를 유지한 채 해당 화면을 연다. ‘패널에서 열기’는 현재 대화 안에서 사용한다.

시스템 운영 분야에서 관리 명령 검색, 서비스 등록 상태, 콘텐츠 DB 상태를 각각 독립 페이지로 연다. 관리 명령 페이지는 명령 설명과 입력·영향을, 서비스 페이지는 등록·연결 상태를, 콘텐츠 DB 페이지는 DB와 맵 저장 상태를 표시한다.

### 도구 분야

도구가 만드는 결과물이나 검수 대상을 기준으로 한 분야에 배치한다.

| 분야 | 포함하는 작업 |
|---|---|
| 이미지 생성·편집 | MiniMax H3 이미지 생성과 Qwen 이미지 레이어 분리 |
| 영상 생성·편집 | 이미지·텍스트 기반 영상 생성과 참조 영상 편집 |
| 모션·포즈 | DWPose 포즈 추출, Kimodo 모션 생성, 캐릭터 동작 전사 |
| 음악·효과음 | 음악과 효과음 생성 |
| 에셋 편집·검수 | 스프라이트 시트, 빌보드, 건물, 발광 이펙트 편집 |
| 지도 검수 | 통합 맵 검수와 월드맵 검수 |
| 게임 UI | 디자인 시스템과 전투 레이아웃 검수 |
| 문서·번역·협업 | 문서 작업, 프롬프트 번역, Agent Hub 메시지 |
| 시스템 운영 | 모델 다운로드·빌드 상태, 관리 명령, 서비스 등록, 콘텐츠 DB 상태 |

## 현재 탐색 목록

Wan 2.1·2.2 영상 생성기와 전용 모델은 폐기했다. 이전 작업은 이력에서 조회한다.

2026-11-26 실행 중인 8770의 도구 목록은 31개다. 아래 Wan 2.1 I2V·T2V 두 항목은 현재 도구 목록에 없으며, GET 호환 경로의 화면은 실험 종료 안내와 기존 이력 조회를 제공한다. 새 생성 입력은 제공하지 않는다. 정적 검수 경로는 실행 중인 버전을 기록하며, HTTP 응답만으로 화면 사용성이나 기능 지원을 판정하지 않는다.

| 현재 이름 | 제안 이름 | 역할 | ID | 현재 경로 |
| --- | --- | --- | --- | --- |
| Dasheng-AudioGen 효과음 생성기 | Dasheng-AudioGen 효과음 생성기 | 생성기 | `sfx-dasheng-audiogen` | `/management/frame/sfx-dasheng-audiogen/` |
| DWPose 이미지 추출 | DWPose 포즈 추출 | 포즈 추출 | `dwpose-generator` | `/management/frame/dwpose-generator/` |
| FLUX 3 건물 생성기 | FLUX 3 건물 생성기 | 폐기 | `flux-building-generator` | `/management/frame/flux-image-history/?service=flux-building` |
| FLUX 3 마네킨 생성기 · 폐기 | 기존 이력 조회 · MiniMax 대체 | 폐기 | `flux-mannequin-generator` | `/management/frame/flux-image-history/?service=flux-mannequin` |
| FLUX 3 빌보드 가이드 생성기 | FLUX 3 빌보드 가이드 생성기 | 폐기 | `flux-billboard-generator` | `/management/frame/flux-image-history/?service=flux-billboard` |
| FLUX 3 소품 생성기 | FLUX 3 소품 생성기 | 폐기 | `flux-prop-generator` | `/management/frame/flux-image-history/?service=flux-prop` |
| FLUX 3 식생 생성기 | FLUX 3 식생 생성기 | 폐기 | `flux-vegetation-generator` | `/management/frame/flux-image-history/?service=flux-vegetation` |
| FLUX 3 심리스 타일 생성기 | FLUX 3 심리스 타일 생성기 | 폐기 | `flux-seamless-generator` | `/management/frame/flux-image-history/?service=flux-seamless` |
| FLUX 3 일반 이미지 생성기 | FLUX 3 일반 이미지 생성기 | 폐기 | `flux-image-generator` | `/management/frame/flux-image-history/?service=flux-image` |
| FLUX 3 캐릭터 생성기 | FLUX 3 캐릭터 생성기 | 폐기 | `flux-character-generator` | `/management/frame/flux-image-history/?service=flux-character` |
| FLUX 3 표정 생성기 | FLUX 3 표정 생성기 | 폐기 | `flux-expression-generator` | `/management/frame/flux-image-history/?service=flux-expression` |
| HeartMuLa 3B 음악 생성기 | HeartMuLa 3B 음악 생성기 | 생성기 | `music-heartmula` | `/management/frame/music-heartmula/` |
| Kimodo 모션 생성기 | Kimodo 모션 생성기 | 생성기 | `kimodo-generator` | `/management/frame/kimodo-generator/` |
| MiniMax H3 I2V 영상 생성기 | MiniMax H3 I2V 영상 생성기 | 생성기 | `minimax-h3-i2v-generator` | `/management/frame/minimax-h3-i2v-generator/` |
| MiniMax H3 이미지 생성기 | MiniMax H3 이미지 생성기 | 생성기 | `minimax-h3-image-generator` | `/management/frame/minimax-h3-image-generator/` |
| Wan 2.1 I2V 영상 생성기 | Wan 2.1 I2V 영상 생성기 | 생성기 | `wan21-i2v-generator` | `/management/frame/wan21-i2v-generator/` |
| Wan 2.1 T2V 영상 생성기 | Wan 2.1 T2V 영상 생성기 | 생성기 | `wan21-t2v-generator` | `/management/frame/wan21-t2v-generator/` |
| Wan Animate-2 캐릭터 동작 전사 | Wan Animate-2 동작 전사 생성기 | 생성기 | `wan22-animate2-generator` | `/management/frame/wan22-animate2-generator/` |
| Wan Fun Control 영상 생성기 | Wan Fun Control 영상 생성기 | 생성기 | `wan22-fun-control-generator` | `/management/frame/wan22-fun-control-generator/` |
| Wan2.2 I2V 영상 생성기 | Wan2.2 I2V 영상 생성기 | 생성기 | `wan22-i2v-generator` | `/management/frame/wan22-i2v-generator/` |
| Wan2.2 VACE-Fun 영상 생성기 | Wan2.2 VACE-Fun 영상 생성기 | 생성기 | `wan22-vace-generator` | `/management/frame/wan22-vace-generator/` |
| MiniMax H3 Ref2VA 영상 편집기 | MiniMax H3 영상 편집 | 생성기 | `minimax-h3-ref2va-generator` | `/management/frame/minimax-h3-ref2va-generator/` |
| 건물 에셋 관리 | 건물 에셋 관리 | 관리 | `building-editor` | `/management/frame/building-editor/` |
| 공용 빌보드 에셋 관리 | 공용 빌보드 에셋 관리 | 관리 | `asset-editor` | `/management/frame/asset-editor/` |
| 디자인 시스템 · 토큰과 기본 컴포넌트 | 디자인 시스템 · 토큰과 기본 컴포넌트 | 검수 | `ui-62838d08dcbc31e6-design-system` | `/ui-62838d08dcbc31e6/review/design-system.html` |
| 맵 통합 검수 | 맵 통합 검수 | 검수 | `map-review-iseulon` | `/management/frame/map-review/?map=iseulon&townPage=1` |
| 모델 다운로드·빌드 상태 | 모델 관리 | 관리 | `model-management` | `/management/frame/model-management/` |
| 발광 이펙트 좌표 검수 | 발광 이펙트 좌표 검수 | 검수 | `effect-editor` | `/management/frame/effect-editor/` |
| 스프라이트 시트 편집기 | 스프라이트 시트 편집기 | 편집 | `sprite-sheet-editor` | `/management/frame/sprite-sheet-editor/` |
| 월드맵 검수 | 월드맵 검수 | 검수 | `world-map` | `/management/frame/world-map/` |
| 헤르메스 문서 작업 | 헤르메스 문서 작업 | 헤르메스 | `hermes-agent` | `/management/frame/hermes-agent/documents/` |
| 전투 레이아웃 · 전체 전장 | 전투 레이아웃 · 전체 전장 | 검수 | `ui-62838d08dcbc31e6-battlefield-layout` | `/ui-62838d08dcbc31e6/review/battlefield-preview.html` |
| 프롬프트 번역 | 프롬프트 번역 | 번역 | `prompt-translation` | `/management/frame/prompt-translation/` |

## 별도 확인된 미등록 기능

| 이름 | 현재 상태 |
| --- | --- |
| AnimationGPT | 모델 파일 준비와 내부 실험 파이프라인만 존재한다. 공용 생성 요청·상태·이력 서비스 및 생성 화면이 없어 탐색에 등록되지 않았다. ROCm 실행기와 생성 서비스를 검증한 뒤 생성기로 등록한다. |

## 변경 관리

- 카탈로그 원본은 `workflow/common/management_catalog.py`이며 탐색 API는 이를 사용한다. 이 문서는 기록과 정리 기준으로 사용한다.
- 신규·이름 변경·폐기 시 카탈로그, 화면 명칭, 생성기 변경 기록 및 이 문서를 함께 갱신하고 실제 화면과 게이트웨이 연결을 검증한다.
- 모델 관리에만 등록된 파일을 생성기로 표시하지 않는다. 생성기는 요청·상태·이력·결과와 화면이 실제 연결된 경우에만 현행으로 표시한다.
- 이전 이름과 동적 항목 검색, 기존 URL 및 작업 이력 호환성을 검증한다.
