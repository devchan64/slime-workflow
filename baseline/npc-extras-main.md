# 공용 엑스트라 베이스라인

문서 버전: main

[가람편 실명 전용 원화](npc-main.md#가람편-실명-전용-원화)는 다른 배역에 배정하지 않는다.

[유형·용도별 목록](character-story/extras-main.md) · [명명과 재사용 정책](character-story/README.md) · [EP03 제작 이력](character-story/garam/ep03-survivors/README.md)

인물별 전용 원화는 [등급별 목록](README.md#실명-인물과-엑스트라)에서 확인한다. 아래 유형별 폴더는 실명 단역과 엑스트라 등에 배정할 공용 외형을 관리한다. 외형마다 하위 폴더 하나에 채택본과 검수본, 각 제작 기록을 함께 둔다. 채택 파일은 해당 폴더의 `manifest.yaml`에서 확인한다.

| 유형 | 원본 폴더 | 외형 수 |
|---|---|---:|
| [주민](character-story/extras-main.md#주민) | [npc-extras-villager/](npc-extras-villager/) | 36 |
| [여행자](character-story/extras-main.md#여행자) | [npc-extras-traveler/](npc-extras-traveler/) | 13 |
| [운송인](character-story/extras-main.md#운송인) | [npc-extras-carrier/](npc-extras-carrier/) | 19 |
| [일꾼](character-story/extras-main.md#일꾼) | [npc-extras-worker/](npc-extras-worker/) | 25 |
| [담당자](character-story/extras-main.md#담당자) | [npc-extras-staff/](npc-extras-staff/) | 31 |
| [경비](character-story/extras-main.md#경비) | [npc-extras-guard/](npc-extras-guard/) | 13 |
| [무장조](character-story/extras-main.md#무장조) | [npc-extras-fighter/](npc-extras-fighter/) | 5 |
| 합계 | | 142 |

유형은 [공용 목록](character-story/extras-main.md)의 분류를 따른다. 이전 검수본의 생성 입력 경로는 당시 기록이며 외형 ID와 해시로 현재 원본을 대조한다.

혜진·혜원·경수·준기·상철의 원본은 [등급별 인물 폴더](README.md#실명-인물과-엑스트라)에 있다. [제3부 제작 기록](character-story/garam/ep03-survivors/README.md)은 당시 번호를 유지한다.

[실명 단역 24명의 공통 원화 배정표](npc-minor/README.md#공통-원화)에서 장면별 배정을 확인한다. 이든의 공용 범위는 4방향 전신에 한정한다.

EP03에서 이관한 외형은 기존 폴더명과 참조 ID를 유지한다. 예를 들어 [운송인](npc-extras-carrier/carrier-four-directions/manifest.yaml)은 `baseline/npc-extras-carrier/carrier-four-directions/`에 있다. 드렌 전용 [황토색 허리띠 남성](character-story/garam/ep03-survivors/ochre-sash-man-four-directions/manifest.yaml)은 기존 장면 폴더에 남겨 둔다.

제작 기록의 `source.inputs`에서 이전 베이스라인을 가리키는 경로는 유형별 원본 경로로 이관했다. 외부 삽화는 생성 당시 경로와 해시를 유지한다. 이관 시점에 작업 트리에서 퇴역한 EP03 삽화 83개는 `slime-assets`의 `bf5c21e2^` 시점에서 원본 해시를 확인했다. 현재 삽화와 제작 당시 입력은 다를 수 있다.

동규(31번)·선재·정호·석원·선아·해령·도경·해주·태오는 [가람편 전용 목록](npc-main.md#가람편-실명-전용-원화)에서 관리한다. 원본과 검수 이력은 기존 외형 ID를 유지해 조연과 실명 단역 폴더로 옮겼다.
