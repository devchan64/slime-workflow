# 레이어 분리 도구 사용 종료와 폐기 준비

2026-12-18에 `qwen-image-layered`, `see-through`와 전용 모델 설정 `lightx2v-qwen-layered`를 사용 종료했다. 확인 시점에 실행 중이거나 대기 중인 작업은 없었다. 관리 메뉴와 기존 페이지, API, Hermes 명령, 모델 준비, 대기열 접수와 재개를 닫았다. 기존 결과는 디스크에 보관한다. 스프라이트 배경은 [팔레트 도구](/management/frame/sprite-palette-tool/)에서 직접 선택하고 보정한다.

## 현황

저장소 기준 경로이며 용량은 종료 당시의 근삿값이다. 아래 목록은 삭제 승인을 의미하지 않는다.

| 분류 | 경로 | 상태 |
|---|---|---|
| Qwen 가중치 | `.model/qwen-image-layered`, `.model/qwen-layered-lightning`, `.model/lightx2v-qwen-layered` | 54 GiB, 811 MiB, 8 KiB. 전용 여부 재확인 후 폐기 후보 |
| See-through 가중치 | `.model/see-through` | 14 GiB. 폐기 후보 |
| 설치 파일 | `.local/see-through`, `.local/see-through-deps` | 19 MiB, 159 MiB. 다른 환경의 참조 확인 필요 |
| See-through 이력 | `.local/generation-history/see-through` | 56개 작업, 약 585 MiB. 원본·PSD·합성 결과와 색인 보존 |
| Qwen 실험 | `.tmp/test/qwen-image-layered`, `.tmp/manager-current/qwen-image-layered` | 첫 프레임 실험과 검토 이미지 보존. 임시 폴더 정리 전 별도 백업 필요 |
| 보관 코드 | `workflow/generators/qwen_image_layered`, `workflow/generators/see_through`, `gui/LayeredPage.jsx`, `gui/SeeThroughPage.jsx`, `gui/SeeThroughPsd.jsx` | 공용 모듈 분리 및 잔여 참조 확인 후 정리 |

로컬 `.local/layer-retirement/2026-12-18/`의 `inventory.tsv`는 모델과 설치 경로별 파일 종류·크기·링크 대상 목록이다. `results.sha256`은 위 이력과 실험 경로에 있는 일반 파일의 검증 목록이다. 이 목록만으로 파일을 복원할 수 없다.

## 실제 폐기 전 확인

1. 이력과 실험 산출물의 보존 범위를 확정하고 별도 사본의 파일 수와 해시를 대조한다. 다른 실험 폴더나 원본 시트를 일괄 삭제하지 않는다.
2. 공용 `lightx2v-runtime`은 모델 준비, 파일 목록, 게이트웨이에서 `workflow/generators/qwen_image_layered/lightx2v_runtime.py`를 사용한다. 이 모듈을 이전하고 등록 경로와 테스트를 갱신하기 전에는 상위 폴더를 삭제하지 않는다. 다른 Qwen 모델과 공용 가상환경도 유지한다.
3. 대기열, 작업자, 심볼릭 링크, 하드 링크와 환경별 의존성을 재확인한다. 별도 삭제 승인 범위에서 전용 파일만 정리하고 관리 화면 빌드와 활성 생성기 계약 테스트를 다시 수행한다.
