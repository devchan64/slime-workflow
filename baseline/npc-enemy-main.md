# 적 NPC 원화

문서 버전: main

적대 여부는 장면별 역할이다. [NPC 제작 원본](npc-main.md)의 서사 등급과 인물 ID를 유지한다. 실명 인물은 비적대 장면과 같은 원본을 연결하며 인물 수에 중복 합산하지 않는다.

| 구분 | 인물과 제작 원본 | 가람편 조우의 전투 키 |
|---|---|---|
| 익명 엑스트라 | [역할별 원화](npc-enemy-extras/README.md) · [채택 기록](npc-enemy-extras/manifest.json) | 경비 등 `guard`, 추격자 등 `pursuer`, 추격조장 `captain` |
| 조건부 실명 단역 | [드렌](npc-enemy-minor-conditional/dren/manifest.yaml) | `dren-enemy` |
| 조건부 실명 단역 | [바르덴](npc-enemy-minor-conditional/barden/manifest.yaml) | `barden-enemy` |
| 주요 사건 인물 | [세르크](npc-enemy-key-figures/serk/manifest.yaml) | `serk` |
| 주요 사건 인물 | [사벨](npc-enemy-key-figures/sabel/manifest.yaml) | `sabel-enemy` |
| 주요 사건 인물 | [오르센](npc-enemy-key-figures/orsen/manifest.yaml) | `orsen-enemy` |

익명 원화에는 중장 호위, 총병, 교단 복색 4종과 교체 이력인 석궁수도 포함한다. 삽화용 역할 ID로 실행 키를 추정하지 않는다. 과거 제작 기록의 `human-enemies/` 경로는 `npc-enemy-extras/`에서 찾는다. 등록표의 `category` 값은 `human-enemies`로 유지한다.

[조우별 대조 절차](../docs/story-human-enemies-main.md)에 따라 전투 직전 삽화의 무기를 확인한다.
