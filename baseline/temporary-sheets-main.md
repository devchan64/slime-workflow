# 테스트용 1프레임 시트 교체 목록

문서 버전: main

[관리 절차](../skills/shared/slime-sprite-pose/SKILL.md#테스트용-1프레임-시트-관리)

| 배우 | 용도 · 동작 · 방향 | 현행 시트 · 불변 버전 | 채택본과 작업 ID | 상태와 교체 목표 |
|---|---|---|---|---|
| 새녘 `saenyeok` | 야외 · idle · down_right | `character.saenyeok.idle` · `main.edit-2026-12-28_22-04-34-b60318cd` · 1프레임 | [채택 PNG](player/mimyeong/sprite-sheets/saenyeok-idle-down-right-main.png) · `b60318cd-5f8c-4467-8c16-596e70997ccd` | 임시 등록 · 원장과 소비자 잠금 확인. 양발을 고정하고 호흡이 이어지는 6fps 대기 루프로 교체 예정. 루프와 게임 내 재생 미검수. |
| 키란 `kiran` | 동행 · story · idle · down_right | `character.kiran.idle` · `main.edit-2026-12-29_08-13-09-d6508427` · 1프레임 | [채택 PNG](npc-companions/kiran/sprite-sheets/kiran-idle-down-right-main.png) · `d6508427-183b-4f43-b55e-385c039deca6` | 임시 등록 · saenyeok-companions-r1 승인. 양발을 고정하고 호흡이 이어지는 6fps 대기 루프로 교체 예정. 게임 재생 미검수. |
| 여울 `yeoul` | 동행 · story · idle · down_right | `character.yeoul.idle` · `main.edit-2026-12-29_08-13-27-5d00f14d` · 1프레임 | [채택 PNG](npc-companions/yeoul/sprite-sheets/yeoul-idle-down-right-main.png) · `5d00f14d-4352-4f1a-8dba-f3c8c2d14e47` | 임시 등록 · saenyeok-companions-r1 승인. 양발을 고정하고 호흡이 이어지는 6fps 대기 루프로 교체 예정. 게임 재생 미검수. |
| 테사 `tesa` (편성 `tessa`) | 전투 · ready / attack / hurt · down_right | `character.tesa.ready`, `character.tesa.attack`, `character.tesa.hurt` · 각 main 1프레임 | [양손 롱소드 원화](npc-companions/tesa/tesa-longsword-r1.png) · ImageGen 41107e14-3358-4b8a-9b4c-b2b178a08a66 · 2026-12-29_19-44-43-86dfcb65 / 2026-12-29_19-45-05-db3cc1d9 / 2026-12-29_19-45-25-2000ae9b | 임시 등록. 준비 루프와 공격·피격 단발 동작 교체 예정. hit·hurtStart 각 0번. 실제 타점과 복귀 미검수. |
