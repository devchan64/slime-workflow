# 애니메이션 제작 공용 모듈

> [자료 버전 규칙](../../AGENTS.md#자료-버전-규칙)에 따라 신규 채택본은 `main`, 신규 검수본은 매년 `rYY.1`부터 표기한다. 기존 `v1`·`rN`·`v1-rN`은 보존하고 올해 발급한 최대 순번에서 이어간다.


현행 모션 생성은 [Kimodo](../kimodo/README.md)를 사용한다. [제작·검수 절차](../../docs/character-animation.md)를 참고한다.

| 용도 | 모듈·설정 | 현재 범위 |
| --- | --- | --- |
| 기존 포즈 시트 패킹 | `pack_walk_sheets.py` | 과거 고정 프레임 규격용 도구. 새 모션에 무조건 적용하지 않음 |
| 스탠딩 앵커 검수 | `review_standing_anchors.py` | 기존 시트 검수 보조 도구 |

재현용 리포트·버전 고정 에셋의 출처는 보존하며, 일반 실험은 `.tmp/test/<실험명>/<한국시간 실행일시>/`에 기록한다.

## 걷기 패킹과 대기 앵커 테스트본

두 도구는 기본적으로 `.tmp/test/<animationId>/<한국시간 실행일시>/rYY.N/`에 저장한다.
`--output-dir`은 출력 위치다. 동일한 에셋 저장소(`SLIME_ASSETS_ROOT`, 기본값은 이웃 slime-assets)의 `.local/sprite-revisions/<animationId>/`에 등록 영수증과 `generated/` 생성 기록을 구분해 보관한다. 생성기와 등록기는 같은 동작 잠금 아래 올해 발급한 회차의 최댓값 다음 번호를 배정한다. 기본 출력과 현재 지정한 출력에 있는 과거 실행 폴더도 확인한다. 이전에 다른 위치에서만 제작한 자료는 최초 실행 때 그 위치를 지정하거나 검증 가능한 좌표를 가져온다. 이후 출력 폴더를 바꾸거나 확정해도 번호가 이어진다. 대기와 걷기는 각각 매년 `rYY.1`부터 시작한다.
피격 후보를 다시 열 때는 `generated/rYY.N.json`의 `animationId`, `version`, `sourceKey`가 각각 동작 ID, 파일명 회차, 후보 출처 키와 일치할 때만 같은 회차를 쓴다. 손상된 JSON, 중복 필드, 누락되거나 일치하지 않는 발급 정보는 재사용하지 않는다. 기존 파일과 번호는 보존하고 유효한 동일 후보가 없으면 해당 연도 최대 회차 다음 번호를 발급한다. 같은 후보에 유효한 회차가 둘 이상이면 발급을 중단한다. 이때 기록을 삭제하거나 덮어쓰지 말고 동작별 발급 이력을 확인한다.

앵커 검수 페이지 생성기와 대기 검수 생성기는 발급 시 `generated/rYY.N.json`에 `anchorSourceSha256`을 기록한다. 이 값은 동작·버전·시트 해시·프레임 배치·산출물 유형·좌표 모드를 묶어 검증하며 편집하는 좌표는 제외한다. `sheetDirectory`는 워크플로 `.tmp` 기준의 검수 시트 폴더다. 저장할 때 실제 PNG를 다시 확인하므로 시트 이동·교체 후에는 새 검수 회차를 생성한다. 생성 기록은 등록 승인으로 사용하지 않는다. 과거 `animation-anchor-edits`의 해당 연도 회차도 숨김 여부에 관계없이 최댓값에 포함한다. 이력 결과가 손상되면 좌표 파일, 요청 파일 순으로 회차를 확인한다. 모두 읽을 수 없으면 경고와 함께 해당 기록만 건너뛴다. 발급 기록이 없거나 출처가 저장되지 않은 기존 검수본은 덮어쓰지 않고 새 페이지를 생성한다.
생성 오류가 발생하면 해당 폴더를 `failed-<식별자>`로 옮겨 로그와 함께 보존한다. 다음 실행이 같은 회차로 다시 시도한다.

```bash
python3 generators/animation/pack_walk_sheets.py --normalized-dir "$NORMALIZED_CELLS"
python3 generators/animation/review_standing_anchors.py --sheets-dir "$STANDING_SHEETS"
```

완료 로그의 폴더에서 걷기는 `walk.animation.json`, 대기는 `idle-rYY.N.animation.json`을 확인한다.
각 파일의 `version`과 `source.json`의 회차가 일치해야 한다. 대기 좌표와 검수 HTML도 같은 회차를 사용한다.
이 도구들은 등록 원장을 변경하지 않는다. 생성 회차는 채택 영수증이 아니다. 등록할 시트를 `sheet-register`의 `version: test`로 검수하면 다음 회차와 등록 영수증이 생긴다. 사용자가 선택한 등록 회차만 `candidateVersion`으로 지정해 `main`으로 확정한다.

## 회차 규칙 회귀 검사

워크플로 루트에서 `.venv/bin/python -m unittest generators.animation.tests.test_walk_packing`으로 대기·걷기 출력의 회차와 관련 파일 표기를 검증한다.
등록과 재확정까지 확인하려면 [자료 버전 검사](../../docs/asset-version-audit.md)를 실행한다.
