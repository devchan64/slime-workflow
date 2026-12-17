# 도구 목록 · 생성기와 관리 기능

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
| 영상 생성·편집 | 이미지 기반 영상 생성과 참조 영상 편집 |
| 모션·포즈 | DWPose 포즈 추출, Kimodo 모션 생성 |
| 음악·효과음 | 음악과 효과음 생성 |
| 에셋 편집·검수 | 스프라이트 시트, 빌보드, 건물, 발광 이펙트 편집 |
| 지도 검수 | 통합 맵 검수와 월드맵 검수 |
| 게임 UI | 전투 레이아웃 검수 |
| 문서·번역·협업 | 문서 작업, 프롬프트 번역, Agent Hub 메시지 |
| 시스템 운영 | 모델 다운로드·빌드 상태, 관리 명령, 서비스 등록, 콘텐츠 DB 상태 |

## 기본 등록 도구

관리 메뉴의 기본 등록값을 기준으로 한다. 지도·게임 UI 등 게시 시 추가되는 화면은 [화면 목록](../ui/screen-inventory.md)을 참고한다. [편집·검수 및 운영 문서](../tools/README.md)와 [과거 실험 기록](../archive/experiments/README.md)은 따로 관리한다.

| 이름 | ID | 경로 |
| --- | --- | --- |
| Agent Hub 협업 메시지 | `agent-hub` | `/management/frame/agent-hub/` |
| DWPose 이미지 추출 | `dwpose-generator` | `/management/frame/dwpose-generator/` |
| Dasheng-AudioGen 효과음 생성기 | `sfx-dasheng-audiogen` | `/management/frame/sfx-dasheng-audiogen/` |
| HeartMuLa 3B 음악 생성기 | `music-heartmula` | `/management/frame/music-heartmula/` |
| Kimodo 모션 생성기 | `kimodo-generator` | `/management/frame/kimodo-generator/` |
| MiniMax H3 FL2VA 영상 생성기 | `minimax-h3-i2v-generator` | `/management/frame/minimax-h3-i2v-generator/` |
| MiniMax H3 Ref2VA 영상 편집기 | `minimax-h3-ref2va-generator` | `/management/frame/minimax-h3-ref2va-generator/` |
| MiniMax H3 건물 생성기 | `minimax-h3-building-generator` | `/management/frame/minimax-h3-building-generator/` |
| MiniMax H3 마네킨 생성기 | `minimax-h3-mannequin-generator` | `/management/frame/minimax-h3-mannequin-generator/` |
| MiniMax H3 빌보드 가이드 생성기 | `minimax-h3-billboard-generator` | `/management/frame/minimax-h3-billboard-generator/` |
| MiniMax H3 소품 생성기 | `minimax-h3-prop-generator` | `/management/frame/minimax-h3-prop-generator/` |
| MiniMax H3 식생 생성기 | `minimax-h3-vegetation-generator` | `/management/frame/minimax-h3-vegetation-generator/` |
| MiniMax H3 심리스 타일 생성기 | `minimax-h3-seamless-generator` | `/management/frame/minimax-h3-seamless-generator/` |
| MiniMax H3 이미지 생성기 | `minimax-h3-image-generator` | `/management/frame/minimax-h3-image-generator/` |
| MiniMax H3 캐릭터 생성기 | `minimax-h3-character-generator` | `/management/frame/minimax-h3-character-generator/` |
| MiniMax H3 표정 생성기 | `minimax-h3-expression-generator` | `/management/frame/minimax-h3-expression-generator/` |
| Qwen 이미지 레이어 분리 | `qwen-image-layered-generator` | `/management/frame/qwen-image-layered-generator/` |
| See-through 캐릭터 레이어 분리 | `see-through-generator` | `/management/frame/see-through-generator/` |
| 건물 에셋 관리 | `building-editor` | `/management/frame/building-editor/` |
| 공용 빌보드 에셋 관리 | `asset-editor` | `/management/frame/asset-editor/` |
| 메인스토리 편집기 | `story-editor` | `/management/frame/story-editor/` |
| 모델 다운로드·빌드 상태 | `model-management` | `/management/frame/model-management/` |
| 발광 이펙트 좌표 검수 | `effect-editor` | `/management/frame/effect-editor/` |
| 스프라이트 시트 편집기 | `sprite-sheet-editor` | `/management/frame/sprite-sheet-editor/` |
| 월드맵 검수 | `world-map` | `/management/frame/world-map/` |
| 프롬프트 번역 | `prompt-translation` | `/management/frame/prompt-translation/` |
| 헤르메스 | `hermes-agent` | `/management/frame/hermes-agent/` |

## 별도 확인된 미등록 기능

| 이름 | 현재 상태 |
| --- | --- |
| AnimationGPT | 모델 파일 준비와 내부 실험 파이프라인만 존재한다. 공용 생성 요청·상태·이력 서비스 및 생성 화면이 없어 탐색에 등록되지 않았다. ROCm 실행기와 생성 서비스를 검증한 뒤 생성기로 등록한다. |

## 변경 관리

- 카탈로그 원본은 `workflow/common/management_catalog.py`이며 탐색 API는 이를 사용한다. 이 문서는 기록과 정리 기준으로 사용한다.
- 신규·이름 변경·폐기 시 카탈로그, 화면 명칭, 생성기 변경 기록 및 이 문서를 함께 갱신하고 실제 화면과 게이트웨이 연결을 검증한다.
- 모델 관리에만 등록된 파일을 생성기로 표시하지 않는다. 생성기는 요청·상태·이력·결과와 화면이 실제 연결된 경우에만 현행으로 표시한다.
- 이전 이름과 동적 항목 검색, 기존 URL 및 작업 이력 호환성을 검증한다.
