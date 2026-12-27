# 필드 전투 시뮬레이션

작업공간 루트에서 실행한다. 서버 가상환경과 잠금 맵을 읽고 전투만 별도 프로세스에서 실행한다. 게임 DB에 연결하거나 원장·계정·서비스를 변경하지 않는다.

```bash
sim=./slime-workflow/skills/shared/slime-game-login-review/scripts/field_simulation.sh
"$sim" --list
"$sim" --map "이슬 초원" --arena meadow-field-1 --encounter passive \
  --count 1 --count 2 --count 3 \
  --party hero --party hero,novice --party hero,3/2,novice,4/3 \
  --runs 30 --seed 0
```

- `--list`에서 필드 한글명·ID, 연결된 전장과 조우 ID·인원 범위, 사용할 성장 표본을 확인한다.
- `--map`은 필수다. 여러 필드를 비교하려면 `--map meadow --map dawn-overlook`처럼 반복한다. 전장과 조우를 생략하면 각 필드의 등록 전장과 조우를 모두 사용한다. 명시하면 모든 선택 필드에 존재해야 한다.
- `--count`는 조우당 몬스터 수다. 생략하면 조우 원장의 최소·최대 사이에서 매회 균등 추첨한다. 고정 수는 원장 범위를 넘어도 실험할 수 있다. 전장 배치가 불가능한 조합이 하나라도 있으면 실행 전에 중단한다.
- `--sweep`은 선택한 조우마다 최소 인원부터 최대 인원까지 하나씩 고정해 비교한다. 고정 조우는 한 번만 편성한다. `--count`와 동시에 사용할 수 없다. 각 인원별로 `--runs` 횟수를 모두 실행한다.
- `--party`는 주인공부터 1~4명을 지정한다. 기본값은 `hero,novice`다. `hero`는 신체 2, HP 15, 연습용 롱소드의 기준 캐릭터다. 초보 길드원 `novice`는 동료 자리에서만 사용한다. `3/2`는 가람편 검수용 성장 표본의 신체 3·신체활동 2를 뜻한다. 이 표본은 신체 3부터 철 롱소드, 4부터 가죽 조끼를 착용한다. 실제 계약 자격과 비용은 검사하지 않는다.
- 반복 옵션의 모든 조합에 같은 시드 열을 적용한다. 동일 파티와 전장이라도 회차마다 체력과 내구도를 초기화한다. 기본은 30회다. `--output 새파일.json`으로 회차별 시드·적 수·승패·라운드·파티 HP 손실과 AP 소모를 저장한다. 기존 파일은 덮어쓰지 않는다. 상대 경로는 실행기가 이동한 서버 폴더 기준이다. 작업공간에서 호출할 때는 절대 경로를 권장한다.
- 각 결과는 전장·조우·파티·적 수 설정별로 표시한다. 승률은 전체 시도 중 승리 비율이다. 60라운드 안에 끝나지 않은 건은 limits에 집계한다. AP는 파티 전체가 사용한 누적 비용이다. 심볼 출현 빈도 및 연속 사냥을 자동으로 가중하지 않는다.

### 원장 범위 전체 비교

```bash
"$sim" --map meadow --encounter passive --sweep --party hero --party hero,novice --runs 30 --seed 0
```

결과의 `spawnVersion`과 `encounterCatalogVersion`은 로드한 배치·조우 색인 버전이다. `fixedCount`가 null이면 서버의 스폰 추첨 함수를 사용했다. `bounds`는 원장 경계, `counts`는 실제 실험 빈도다. `outsideLedger`가 true인 결과는 원장 범위를 벗어난 가상 실험이므로 현행 밸런스 집계에서 분리한다. `seed`부터 `runs`회 연속으로 같은 시드를 적용하므로 파티 간 비교가 가능하다.

### 승리 비용과 난이도 판정

[필드 레벨별 목표](../../../../../slime-system-docs/gameplay/exploration/field-level-main.md)와 [배치 버전 5 검수 예시](../../../../../slime-system-docs/gameplay/exploration/field-combat-r3/report-r3.md)를 참고한다. 목표는 시스템 문서에서만 관리한다.

```bash
"$sim" --map dry-creek --sweep --party hero,novice --seed 1000 --runs 150 \
  --output "$PWD/dry-creek-r1.json"
```

1. 기준 파티는 합산 HP 25의 주인공과 초보 길드원이다. 비교 전후에 같은 시드와 전장을 쓴다. 위 예시의 다음 추가 표본은 1150부터 시작한다. 기존 결과가 있으면 다음 리비전 파일명을 사용한다.
2. 배치 원장에서 조우 ID별 고정 좌표 수와 무작위 배치 수를 합산해 심볼 비중을 구한다. 최초 스폰에서 추첨된 적 수를 심볼 수에 곱하지 않는다. 배치 보류 필드는 분모에서 제외한다.
3. 균등 조건에서 회차 가중치는 조우 심볼 비중을 등록 전장 수, 허용 인원 값의 개수, 해당 조합의 반복 횟수로 차례로 나눈 값이다. 최소·최대 조건은 각 경계만 선택하고 인원 값의 개수를 1로 둔다. 고정 조우는 양쪽에 공유하고 실행 건수는 한 번만 센다.
4. JSON의 `trials`에서 `outcome`이 `WIN`인 회차의 가중치 합을 전체 가중치 합으로 나눠 승률을 구한다. 전체 HP 손실에는 패배도 포함한다. 승리 비용은 승리 회차의 `hpLoss`와 `apSpent`를 각각 가중 합산하고 승리 가중치 합으로 나눈다. 무승은 미산출로 표기한다. 편성 실패와 제한 초과는 별도 보고한다.
5. 반올림 전 균등 결과로 필드마다 네 목표를 판정하고 레벨별 요약은 필드 평균으로 낸다. 경계 고정 실험에서 벗어난 항목도 따로 남긴다. 일반·강적의 분류와 심볼 수를 명시하고 승률 차이(%p)와 승리 비용 차이를 각각 대조한다. 강적에 대한 승리가 드물면 승리 평균이 쉬운 조우에 치우칠 수 있다.

### Worker 배치 갱신 검수

[SYS-0044](../../../../../slime-system-docs/system/specifications/combat-resolution/SYS-0044-monster-encounters.md#worker의-필드-배치-갱신)를 기준으로 검수한다. 시뮬레이터는 저장 채널을 읽지 않으므로 실제 반영 여부는 별도 확인한다.

1. 기동 전후에 승인된 개발 DB를 읽기 전용으로 조회한다. 필드 원장과 `game.channel_directory` 및 `game.channels`를 맵·채널 ID로 대조한다. 도시를 제외하고 심볼 0개인 필드와 비활성 필드도 포함한다. 누락 채널은 따로 기록한다.
2. 서비스 준비 후 첫 주기부터 저장된 `spawnVersion`을 비교한다. 미지정은 0으로 보고 동일·상위 버전은 교체하지 않는다. 구버전이면 약 2초 간격의 후속 주기에서 전투·예약·재출현 대기, 채널 상태와 임대 경합을 확인한다. 보호가 풀린 뒤 다시 읽고 미확인 또는 보류 건수를 남긴다. DB 직접 갱신이나 메모리 재생 결과로 완료 처리하지 않는다.
3. 저장 심볼 ID·조우·선공 수·확정 인원 범위·전체 점유 칸의 도로 침범 여부를 필드별로 대조한다. 새 버전 적용 후 정상 재출현이 없던 심볼의 인스턴스 ID와 인원이 다음 주기에도 유지되는지 확인한다. 비활성 채널은 배치 전용 처리로 회복·배회가 진행되지 않아야 한다.
4. 보호와 재시도는 서버 폴더에서 `.venv/bin/python -B -m unittest tests.test_worker_spawn_refresh tests.test_field_road_protection tests.test_spawn_count`로 회귀 검사한다. 실제 계정의 전투나 예약을 해제해 시험하지 않는다.

### 회귀 검사

회귀 검사는 서버 디렉터리에서 실행한다.

```bash
cd slime-server
PYTHONPATH="$PWD:$PWD/../slime-workflow/skills/shared/slime-game-login-review/scripts" \
  .venv/bin/python -B -m unittest test_field_simulation test_story_simulation
```
