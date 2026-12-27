# 레이어 분리 도구 사용 종료와 폐기 완료

2026-12-18에 `qwen-image-layered`, `see-through`와 전용 모델 설정 `lightx2v-qwen-layered`를 사용 종료했다. 확인 시점에 실행 중이거나 대기 중인 작업은 없었다. 관리 메뉴와 기존 페이지, API, Hermes 명령, 모델 준비, 대기열 접수와 재개를 닫았다. 기존 결과는 디스크에 보관한다. 스프라이트 배경은 [팔레트 도구](/management/frame/sprite-palette-tool/)에서 직접 선택하고 보정한다.

## 폐기 전 목록

저장소 기준 경로이며 용량은 종료 당시의 근삿값이다. 아래 목록은 삭제 승인을 의미하지 않는다.

| 분류 | 경로 | 상태 |
|---|---|---|
| Qwen 가중치 | `.model/qwen-image-layered`, `.model/qwen-layered-lightning`, `.model/lightx2v-qwen-layered` | 54 GiB, 811 MiB, 8 KiB. 폐기 완료 |
| See-through 가중치 | `.model/see-through` | 14 GiB. 폐기 완료 |
| 설치 파일 | `.local/see-through`, `.local/see-through-deps` | 19 MiB, 159 MiB. 폐기 완료 |
| See-through 이력 | `.local/generation-history/see-through` | 56개 작업, 약 585 MiB. 원본·PSD·합성 결과와 색인 보존 |
| Qwen 실험 | `.tmp/test/qwen-image-layered`, `.tmp/manager-current/qwen-image-layered` | 첫 프레임 실험과 검토 이미지 보존. 아래 로컬 사본 검증 완료 |
| 전용 코드 | `workflow/generators/qwen_image_layered`, `workflow/generators/see_through`, `gui/LayeredPage.jsx`, `gui/SeeThroughPage.jsx`, `gui/SeeThroughPsd.jsx` | 공용 모듈 이전 후 전용 코드 폐기 |

로컬 `.local/layer-retirement/2026-12-18/`의 `inventory.tsv`는 모델과 설치 경로별 파일 종류·크기·링크 대상 목록이다. `results.sha256`은 위 이력과 실험 경로에 있는 일반 파일의 검증 목록이다. 이 목록만으로 파일을 복원할 수 없다.

## 2026-12-18 추가 준비

- 위 로컬 목록과 같은 위치의 `results/`에 이력과 실험 경로를 그대로 복사했다. 원본과 사본 각각 일반 파일 1,199개가 기존 SHA-256 목록과 일치했다. 같은 디스크에 있어 디스크 장애에는 대비할 수 없다. 사본 검증은 해당 `results/`에서 `sha256sum -c --quiet ../results.sha256`으로 실행한다.
- 공용 준비 모듈을 [workflow/common/lightx2v_runtime.py](../../workflow/common/lightx2v_runtime.py)로 이전했다. 게이트웨이, 모델 목록, 준비 작업자가 같은 모듈을 참조한다. 기존 설치 위치와 고정 리비전은 유지한다.

## 2026-12-18 폐기 완료

- 하드 링크 32쌍은 모두 `.model/qwen-image-layered`와 `.local/model-preparation/Qwen-Image-Layered` 사이에 있었다. 장치와 inode별 대상 경로 수가 전체 링크 수와 일치했고 심볼릭 링크는 없었다. 로컬 `links-found.txt`에 양쪽 경로를 기록했다.
- 전용 모델·설치 경로 6개와 모델 준비 경로 5개를 정리했다. 미완료 다운로드 4개를 포함해 파일 경로 4,090개, 중복 제외 할당량 87.86 GiB다. 로컬 `disposed.tsv`에 inode, 크기와 경로를 기록했다.
- 전용 생성기와 페이지, 전용 테스트와 성능 계획을 제거했다. 공용 코드, 종료 경로 차단, 이력 저장 경로, 다른 모델과 실험 결과는 유지했다.
- See-through 이력 56건(완료 11건, 실패 45건)을 보존했다. 삭제 후 원본과 사본 각 1,199개 해시 대조, 워크플로 화면 빌드, Python 5건과 Node 31건을 통과했다.

## Qwen 레이어 결과 화면의 과거 검수 기록

2026-12-15 실제 이력에서 공용 컴포넌트로 표시한 대표 결과·분리 레이어·경계 병합본·선화 결합 후보 카드를 확인하고 레이어 아이콘으로 원본이 새 탭에 열리는 것을 확인했다. 480px에서 가로 넘침과 콘솔 오류가 없었다. 선화 결합 후보의 새 탭 열기는 별도로 실행하지 않았다.
