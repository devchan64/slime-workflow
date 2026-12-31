# 테스트용 1프레임 시트 교체 목록

문서 버전: main

[관리 절차](../skills/shared/slime-sprite-pose/SKILL.md#테스트용-1프레임-시트-관리)

| 배우 | 용도 · 동작 · 방향 | 현행 시트 · 불변 버전 | 채택본과 작업 ID | 상태와 교체 목표 |
|---|---|---|---|---|
| 새녘 `saenyeok` | 야외 · idle · down_right | `character.saenyeok.idle` · `main.edit-2026-12-28_22-04-34-b60318cd` · 1프레임 | [채택 PNG](player/mimyeong/sprite-sheets/saenyeok-idle-down-right-main.png) · `b60318cd-5f8c-4467-8c16-596e70997ccd` | 임시 등록 · 원장과 소비자 잠금 확인. 양발을 고정하고 호흡이 이어지는 6fps 대기 루프로 교체 예정. 루프와 게임 내 재생 미검수. |
| 키란 `kiran` | 동행 · story · idle · down_right | `character.kiran.idle` · `main.edit-2026-12-29_08-13-09-d6508427` · 1프레임 | [채택 PNG](npc-companions/kiran/sprite-sheets/kiran-idle-down-right-main.png) · `d6508427-183b-4f43-b55e-385c039deca6` | 임시 등록 · saenyeok-companions-r1 승인. 양발을 고정하고 호흡이 이어지는 6fps 대기 루프로 교체 예정. 게임 재생 미검수. |
| 여울 `yeoul` | 동행 · story · idle · down_right | `character.yeoul.idle` · `main.edit-2026-12-29_08-13-27-5d00f14d` · 1프레임 | [채택 PNG](npc-companions/yeoul/sprite-sheets/yeoul-idle-down-right-main.png) · `5d00f14d-4352-4f1a-8dba-f3c8c2d14e47` | 임시 등록 · saenyeok-companions-r1 승인. 양발을 고정하고 호흡이 이어지는 6fps 대기 루프로 교체 예정. 게임 재생 미검수. |
| 테사 `tesa` (편성 `tessa`) | 전투 · ready / attack / hurt · down_right | `character.tesa.ready`, `character.tesa.attack`, `character.tesa.hurt` · 각 main 1프레임 | [양손 롱소드 원화](npc-companions/tesa/tesa-longsword-main.png) · ImageGen 41107e14-3358-4b8a-9b4c-b2b178a08a66 · 2026-12-29_19-44-43-86dfcb65 / 2026-12-29_19-45-05-db3cc1d9 / 2026-12-29_19-45-25-2000ae9b | 임시 등록. 준비 루프와 공격·피격 단발 동작 교체 예정. hit·hurtStart 각 0번. 실제 타점과 복귀 미검수. |
| 총병 `musketeer` | 야외 · idle · down_left | `monster.musketeer.idle` · `main.edit-2027-01-01_00-45-29-2de8a748` · 12프레임 | 기존 [채택 원화](npc-enemy-extras/musketeer/musketeer-four-directions-main.png) · 등록 `2026-12-29_23-28-45-fa7a9b79` · 기준점 `2026-12-29_23-32-21-33d7f7ea` · 영상 `2027-01-01_00-20-06-53ad837a` · 압축안 r27.1 채택 · 팔레트 `2027-01-01_00-40-25-e57866a2` · 등록 `2027-01-01_00-42-58-ccc0c0b0` · 기준점 `2027-01-01_00-45-29-2de8a748` | 교체 완료 · 원장과 프런트엔드 잠금 해시 일치 · `idle.down_left` 6fps 2초 반복 · 발 (44, 254) · 신체 기준 높이 252px |
| 총병 `musketeer` | 야외 · walk · down_left | `monster.musketeer.walk` · `main.edit-2026-12-29_23-32-49-01ab2827` · 1프레임 | [채택 원화](npc-enemy-extras/musketeer/musketeer-four-directions-main.png) · 등록 `2026-12-29_23-29-14-8b3a895d` · 기준점 `2026-12-29_23-32-49-01ab2827` | 임시 · 원화 우측 사선 보존, 등록 셀 1회 반전. 정식 6fps 걷기 루프로 교체 예정 |
| 중장 호위 `heavy-escort` | 야외 · idle · down_left | `monster.heavy-escort.idle` · `main.edit-2026-12-29_23-33-27-16bf11d0` · 1프레임 | [채택 원화](npc-enemy-extras/heavy-escort/heavy-escort-field-main.png) · 등록 `2026-12-29_23-29-43-b62a9d03` · 기준점 `2026-12-29_23-33-27-16bf11d0` | 임시 · 원화 우측 사선 보존, 등록 셀 1회 반전. 정식 6fps 대기 루프로 교체 예정 |
| 중장 호위 `heavy-escort` | 야외 · walk · down_left | `monster.heavy-escort.walk` · `main.edit-2026-12-29_23-34-41-5eafedd4` · 1프레임 | [채택 원화](npc-enemy-extras/heavy-escort/heavy-escort-field-main.png) · 등록 `2026-12-29_23-30-22-5b1e87a3` · 기준점 `2026-12-29_23-34-41-5eafedd4` | 임시 · 원화 우측 사선 보존, 등록 셀 1회 반전. 정식 6fps 걷기 루프로 교체 예정 |
