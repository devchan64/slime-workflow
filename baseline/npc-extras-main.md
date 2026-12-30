# 공용 엑스트라 원본과 이관 기록

문서 버전: main

배역에 쓸 원화는 [유형·용도별 채택본](npc-catalog/extras-main.md)에서 고른다. 검수본은 [비공개 이력](README.md#채택본과-비공개-검수-이력)에서 관리한다. 외형별 폴더의 `manifest.yaml`에서 채택 파일과 해시를 확인한다.

## 유형별 원본 폴더

| 유형 | 원본 폴더 |
|---|---|
| 주민 | [npc-extras-villager/](npc-extras-villager/) |
| 여행자 | [npc-extras-traveler/](npc-extras-traveler/) |
| 운송인 | [npc-extras-carrier/](npc-extras-carrier/) |
| 일꾼 | [npc-extras-worker/](npc-extras-worker/) |
| 담당자 | [npc-extras-staff/](npc-extras-staff/) |
| 경비 | [npc-extras-guard/](npc-extras-guard/) |
| 무장조 | [npc-extras-fighter/](npc-extras-fighter/) |

신규 외형은 [이름과 이력](npc-catalog/README.md#이름과-이력)에 따라 등록한다. 통합 전 원화의 현재 대표본은 [지역 복색별 통합표](npc-catalog/extras-regional-main.md)에서 확인한다.

## 원본 이관 기록

이전 검수본의 생성 입력 경로는 당시 기록이며 외형 ID와 해시로 현재 원본을 대조한다.

혜진·혜원·경수·준기·상철의 원본은 [등급별 인물 폴더](README.md#실명-인물과-엑스트라)에 있다.

[실명 단역 12명의 이관 기록](npc-minor-main.md#전용-원화-이관)은 익명 배정에서 제외한다.

EP03에서 이관한 외형은 기존 폴더명과 참조 ID를 유지한다. 예를 들어 [통합 전 운송인](npc-extras-carrier/carrier-four-directions/manifest.yaml)은 `baseline/npc-extras-carrier/carrier-four-directions/`에 있다. 드렌 전용 [황토색 허리띠 남성](npc-minor-conditional/dren/ochre-sash-man-four-directions/manifest.yaml)은 드렌의 조건부 단역 폴더에서 장면용 원화로 관리한다.

제작 기록의 `source.inputs`에서 이전 베이스라인을 가리키는 경로는 유형별 원본 경로로 이관했다. 외부 삽화는 생성 당시 경로와 해시를 유지한다. 이관 시점에 작업 트리에서 퇴역한 EP03 삽화 83개는 `slime-assets`의 `bf5c21e2^` 시점에서 원본 해시를 확인했다. 현재 삽화와 제작 당시 입력은 다를 수 있다.

동규(31번)·선재·정호·석원·선아·해령·도경·해주·태오는 [가람편 전용 목록](npc-main.md#가람편-실명-전용-원화)에서 관리한다. 기존 외형 ID를 유지한 채택본과 공개 원장은 조연과 실명 단역 폴더에서 관리한다.

[가람편에서 실명 배역을 익명으로 전환한 기록](character-story/README.md#실명에서-익명으로-전환한-배역)
