# SLIME 작업공간 .tmp 관리 가이드

작업공간 루트에서 사용하는 관리 기준이다. 각 저장소의 `AGENTS.md`와 개별 보존 지시를 우선한다. **정리 단위는 생성 도구와 용도가 확인된 산출물 하나다.** 날짜가 오래됐거나 Git에서 무시된다는 이유만으로 폴더 전체를 삭제하지 않는다.

## 생성 이력 보호

2026-12-18 이관 이후 관리 생성기 작업과 이력 색인은 `slime-workflow/.local/generation-history/<서비스 ID>/{jobs,index}/`에 있다. 사용자 확인을 거친 생성기별 삭제와 초기화로만 정리한다. `.tmp/test`에 남은 독립 실험과 진단 자료, 미이관 이력 및 `.tmp/manager-current`의 편집기 자료도 일괄 삭제하지 않는다. [이관 내역과 점검 절차](generation-history-storage-plan.md)를 참고한다.

## 먼저 점검할 곳

2026-12-18 측정값이다. 상위 폴더에는 다른 작업도 섞여 있어 표시 용량 전체를 회수할 수 있다고 가정하지 않는다.

| 경로 | 사용량 | 판단 기준 |
|---|---:|---|
| `slime-frontend/.tmp/` | 400.6 GiB | 시간과 임의 접미사가 붙은 실행 폴더 안의 `ui-review/`만 우선 검토한다. 스크립트, 후보 에셋, 로그 등 형제 항목은 보존한다. |
| `slime-workflow/.tmp/ui-review/` | 약 157 GiB | 검수 스냅샷 중 참조가 끝난 복사본을 검토한다. |
| `slime-workflow/.tmp/test/hermes-agent/jobs/` | 약 119 GiB | 종료된 작업별로 변경 반영과 재개 필요성을 확인한다. |
| `slime-workflow/.tmp/test/`의 나머지 실험 | 실험별 상이 | 프롬프트, 모델, 참조 이미지, 후보, 결과, 로그를 함께 검토한다. 기본 보존한다. |
| 작업공간 루트 `.tmp/` | 약 7.7 GiB | 에피소드 제작 작업이 포함된다. 담당자가 완료와 원본 등록을 확인할 때까지 보존한다. |

## 생성할 때

- 해당 저장소의 `.tmp/`를 사용하고 Git 추적에서 제외한다. 여러 저장소에 걸친 작업만 루트 `.tmp/<작업명>/`에 분리한다.
- 워크플로우 실험은 `slime-workflow/.tmp/test/<실험명>/<YYYY-MM-DD_HH-mm-ss>/`, 프런트엔드와 비공개 서버의 후보·실험 에셋은 각 저장소의 `.tmp/<YYYY-MM-DD_HH-mm-ss>/`에 둔다. 한국 시각을 사용하고 기존 결과를 덮어쓰지 않는다. 도구가 관리하는 UI 빌드와 Hermes 작업은 기존 명명 방식을 유지한다.
- 장기 작업은 실행 기록에 생성 도구, 목적, 입력 버전, 재생성 명령, 완료 시각과 보존 사유를 남긴다. 진행 중인 작업의 임시 파일은 생성 도구가 직접 관리한다.
- 정식 채택된 자산은 소유 저장소에 등록하고 참조와 해시를 확인한다. 모델 다운로드는 워크플로우의 `.model/` 정책을 따른다. `.model/`, `.local/`, `.qa/`, DB, 백업, 승인된 제작 자산은 이 가이드의 정리 범위에서 제외한다.

## 보관 기간과 정리 범위

검증을 통과한 UI 검수 캐시와 완료된 Hermes 작업의 재현 가능한 사본만 자동 정리한다. 실험 자료는 수동 검토 대상으로 남긴다.

- **UI 빌드와 스냅샷**은 완료 후 48시간이 지나면 검토한다. 각 경로에서 최근 성공한 3개와 현재 참조 중인 모든 버전을 기간과 무관하게 보존한다. 실패하거나 미완성인 빌드는 별도 확인한다.
- **Hermes 작업**은 성공 완료 후 7일이 지나면 작업 사본을 검사한다. 실패, 중단, 재개 대기, 미반영 변경이 있는 작업은 보존한다.
- **실험과 제작 자료**는 30일마다 담당자와 검토한다. 유일한 사본, 미채택 후보, 출처 기록, 보존 요청이 있거나 용도가 불명확한 자료에는 만료 기한을 두지 않는다.

## 읽기 전용 점검

작업공간 루트에서 실행한다. 첫 명령 묶음은 전체 여유 공간과 큰 하위 경로를 보여 준다. 상위와 하위 용량은 중복 합산하지 않는다.

```bash
df -h .
du -xh --max-depth=1 .tmp slime-frontend/.tmp slime-workflow/.tmp slime-workflow/.tmp/test | sort -hr | head -30
```

다음 명령은 현재 검수 번들 두 곳과 매니페스트 존재 여부를 확인한다. 후보 목록을 만들기 전과 실제 정리 직전에 다시 실행한다.

```bash
python3 - <<'PY'
import json
from pathlib import Path

record = json.loads(Path("slime-workflow/.tmp/ui-review/latest.json").read_text())
for key in ("sourceBundle", "snapshotBundle"):
    bundle = Path(record[key]).resolve(strict=True)
    print(key, bundle)
    if not (bundle / "manifest.json").is_file():
        raise SystemExit("매니페스트 확인 필요. UI 정리 중단")
PY
```

## 정리 전후 체크리스트

1. **실행 상태 확인** — 빌드, 8770 검수 서비스, 작업 큐, 실행 잠금과 재개 요청을 확인한다. 실행 중이거나 상태를 알 수 없는 항목은 제외한다. 디렉터리 수정 시각만으로 완료를 판정하지 않는다.
2. **UI 참조 확인** — 위 점검이 실패하면 UI 정리를 중단한다. 두 번들 및 상위 폴더, `latest.json`, 서비스가 이미 로드한 경로, 별도 고정된 검수본을 보호한다. `manifest.json`과 생성 도구를 대조하고 사용자 산출물이 섞이면 보류한다.
3. **Hermes 변경 확인** — `status.json`, `result.json`, `change.diff`와 실제 대상 저장소를 대조한다. `workspace/`의 미커밋·미추적·무시 파일도 살핀다. 완료 상태만으로 패치 반영을 추정하지 않는다. 기록이나 작업 사본이 복구에 필요하면 작업 전체를 보존한다.
4. **목록 검토** — 후보별 실제 경로, 크기, 완료 시각, 재생성 근거, 제외 사유를 기록한다. 심볼릭 링크, 다른 마운트, 허용 경로 밖의 대상은 제외한다. 목록 검토와 삭제를 분리하고 승인된 항목만 처리한다. 작업 상태나 참조가 바뀌면 목록을 다시 만든다.
5. **결과 확인** — 같은 명령으로 여유 공간과 두 번들을 재확인한다. 실제 회수량과 남긴 항목을 기록한다. 같은 디스크 안에서 폴더를 이동하면 여유 공간은 늘지 않는다.

## UI 검수 자동 정리 운영

이 PC에서 사용자 systemd 타이머 `slime-ui-review-cleanup.timer`가 한국 시각 짝수 시각 15분에 실행된다. 사용자 서비스가 중지된 동안 놓친 실행은 다음 활성화 때 한 번 보충한다. 빌드 잠금이 사용 중이면 이번 회차를 건너뛴다.

자동 정리 경로는 `slime-frontend/.tmp/<시각>-<6자리>/ui-review`와 `slime-workflow/.tmp/ui-review/<시각>-<12자리>/ui-review`이다. 완료 후 48시간이 지나고 실행 폴더 안의 모든 항목이 48시간 이상 변경되지 않아야 한다. 각 경로의 최근 검증 성공본 3개, 최신 참조 쌍, 현재 게시본, 고정된 참조와 남은 스냅샷의 원본을 보존한다. 추가 파일이나 링크, 마운트, 해시 불일치가 있는 실행 폴더도 남긴다.

**수동 고정**이 필요하면 해당 실행 폴더에서 `ui-review/` 옆에 `.keep` 파일을 둔다. 스냅샷을 고정하면 원본도 보호된다. 독립 원본을 고정해도 별도의 스냅샷까지 자동 고정되지는 않는다. 장기간 열어 둘 화면은 이 방법으로 보호한다.

작업공간 루트에서 아래 명령으로 조회할 수 있다. 첫 명령은 잠금 파일을 사용할 수 있으며 검수 산출물을 삭제하지 않는다.

```bash
python3 -B slime-workflow/scripts/cleanup_ui_reviews.py
systemctl --user list-timers slime-ui-review-cleanup.timer
journalctl --user -u slime-ui-review-cleanup.service -n 30 --no-pager
```

실행 기록의 `bundles`는 처리 건수, `bytes`는 파일 할당량 합계, `free_delta`는 실행 중 파일시스템 여유 공간 변화량이다. 같은 디스크에서 다른 작업이 실행되면 두 용량은 다를 수 있다.

예약을 중지하려면 `systemctl --user disable --now slime-ui-review-cleanup.timer`를 사용한다. 다시 켜려면 `systemctl --user enable --now slime-ui-review-cleanup.timer`를 실행한다. 서비스 설정 원본은 `slime-workflow/scripts/systemd/`에 있다. 설치본은 `~/.config/systemd/user/`에 있으며 실행 경로는 `%h/ws_slime/slime-workflow`를 기준으로 한다.

## Hermes 작업 사본 자동 정리

사용자 타이머 `slime-hermes-workspace-cleanup.timer`는 매일 한국 시각 03:35에 실행한다. 사용자 서비스 중지로 누락한 실행은 다음 활성화 때 한 번 보충한다. UI 검수 빌드와 별도로 실행한다.

- 삭제 범위는 `slime-workflow/.tmp/test/hermes-agent/jobs/<작업 ID>/workspace/` 하나다. 원본 저장소, 작업 폴더, 요청, 결과, 실행 로그, 기준 기록과 `change.diff`는 유지한다.
- 성공 종료 후 168시간이 지난 작업만 확인한다. 완료 시각이 없는 기존 상주 작업은 성공 상태 파일과 결과 파일 중 더 늦은 수정 시각을 사용한다.
- **계속 보존할 때는 작업 ID 폴더에 `.keep` 파일을 둔다.** 진행 중인 작업, 실패·취소·부분 완료, 실행·재개 잠금, 대기열과 미처리 지시, 이미지 제안의 참조 사본, 연결 정보가 불명확한 사본은 남긴다.
- 기준 커밋과 저장 패치를 대조한다. 격리 사본의 별도 수정·미추적·무시 파일, 기준 사본에만 남은 파일, 실제 저장소의 현재 커밋에서 확인할 수 없는 변경분, 링크나 하위 마운트가 있으면 보존한다. 원본 작업 트리에서 직접 편집한 경우에도 실제 원본 폴더는 정리하지 않는다.
- 보존 판정은 매회 다시 확인한다. 정리 대상이었던 사본이 없어도 작업 기록과 패치는 조회할 수 있다. 보존한 작업은 수동 검토할 수 있다.

작업공간 루트에서 다음 명령으로 삭제 예정 사본과 보존 사유, 예약 상태, 최근 기록을 확인한다.

```bash
python3 -B slime-workflow/scripts/cleanup_hermes_workspaces.py
systemctl --user list-timers slime-hermes-workspace-cleanup.timer
journalctl --user -u slime-hermes-workspace-cleanup.service -n 120 --no-pager
```

예약 중지는 `systemctl --user disable --now slime-hermes-workspace-cleanup.timer`, 재활성화는 `systemctl --user enable --now slime-hermes-workspace-cleanup.timer`를 사용한다. 타이머를 중지해도 이미 시작한 서비스는 완료될 때까지 실행된다.

## 구현된 점검 명령과 빌드 동작

작업공간 루트에서 다음 명령을 실행한다.

```bash
python3 slime-workflow/scripts/review_tmp_usage.py
```

경로별 검토 사유와 건수를 출력한다. 파일을 삭제하거나 자동 실행 일정을 등록하지 않는다. UI는 매니페스트와 스냅샷 기록의 수정 시각, Hermes는 성공 종료 시각, 실험은 실행 폴더 수정 시각을 기준으로 삼는다. 실험의 30일 기준은 첫 검토를 위한 근사치다. 폴더 수정 시각은 내부 파일의 마지막 편집을 보장하지 않는다. 형식이 다른 기존 실험과 작업공간 루트 자료는 직접 점검한다.

UI 목록은 각 경로의 최근 완성 기록 3개와 `latest.json`의 두 경로를 제외한다. 전수 해시 검사, 활성 서비스와 고정본 확인, Hermes 변경 반영 여부 판정은 수행하지 않는다. 출력 목록을 삭제 명령에 전달하지 않는다.

프런트엔드는 검수 빌드 후 최근 실행 경로에서 출처와 파일 해시가 일치하는 번들을 찾는다. 일치하면 이번에 만든 미게시 사본만 폐기한다. 빌드 중에는 임시 사본 한 개 분량의 여유 공간이 필요하다. 최종 경로는 `/ui-review/complete` 로그를 기준으로 확인한다. 워크플로우는 검수 빌드와 스냅샷 선택을 잠금으로 직렬화하고, 캐시 재사용 시에도 `latest.json`을 갱신한다.
