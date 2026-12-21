# 애니메이션 제작 공용 모듈


현행 모션 생성은 [Kimodo](../kimodo/README.md)를 사용한다. [제작·검수 절차](../../docs/character-animation.md)를 참고한다.

| 용도 | 모듈·설정 | 현재 범위 |
| --- | --- | --- |
| 기존 포즈 시트 패킹 | `pack_walk_sheets.py` | 과거 고정 프레임 규격용 도구. 새 모션에 무조건 적용하지 않음 |
| 스탠딩 앵커 검수 | `review_standing_anchors.py` | 기존 시트 검수 보조 도구 |

재현용 리포트·버전 고정 에셋의 출처는 보존하며, 일반 실험은 `.tmp/test/<실험명>/<한국시간 실행일시>/`에 기록한다.

## 걷기 패킹과 대기 앵커 테스트본

두 도구는 기본적으로 `.tmp/test/<animationId>/<한국시간 실행일시>/v1-rN/`에 저장한다.
`--output-dir`은 이력을 쌓는 공통 루트다. 같은 자료를 반복 검수할 때는 같은 루트를 사용한다.
기존 실행 폴더의 회차 중 가장 큰 숫자 다음을 예약한다. 대기와 걷기는 각각 `v1-r1`부터 시작한다.
생성 오류가 발생하면 해당 폴더를 `failed-<식별자>`로 옮겨 로그와 함께 보존한다. 다음 실행이 같은 회차로 다시 시도한다.

```bash
python3 generators/animation/pack_walk_sheets.py --normalized-dir "$NORMALIZED_CELLS"
python3 generators/animation/review_standing_anchors.py --sheets-dir "$STANDING_SHEETS"
```

완료 로그의 폴더에서 걷기는 `walk.animation.json`, 대기는 `idle-v1-rN.animation.json`을 확인한다.
각 파일의 `version`과 `source.json`의 회차가 일치해야 한다. 대기 좌표와 검수 HTML도 같은 회차를 사용한다.
이 도구들은 등록 원장을 변경하지 않는다. 사용자 확정 후 등록 프로그램에서 선택한 회차를 `v1`으로 등록하고 기존 원본과 등록 이력을 보존한다.

## 회차 규칙 회귀 검사

워크플로 루트에서 `.venv/bin/python -m unittest generators.animation.tests.test_walk_packing`으로 대기·걷기 출력의 회차와 관련 파일 표기를 검증한다.
등록과 재확정까지 확인하려면 [자료 버전 검사](../../docs/asset-version-audit.md)를 실행한다.
