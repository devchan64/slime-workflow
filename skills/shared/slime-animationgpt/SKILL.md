---
name: slime-animationgpt
description: SLIME에서 AnimationGPT로 영어 전투 동작 설명을 20fps 22관절 모션과 16fps BODY18 투영 영상으로 생성하고 검수·내보내기할 때 사용한다.
---

# AnimationGPT 모션 생성과 검수

- [사용설명서](../../../workflow/domains/animationgpt/README.md)와 기존 작업 ID를 확인한다. 관절 동작의 생성이 목적일 때 사용한다. 실제 인물·무기 외형을 포함한 새 영상은 [영상 생성](../slime-video-generation/SKILL.md), 원본에서 인물과 검을 분리하는 요청은 [대상 분리](../slime-video-segmentation/SKILL.md)를 적용한다. 검과 손가락의 좌표는 생성되지 않는다.
- `./scripts/workflow.sh command animationgpt model-status`에서 생성 준비를 확인한다. 가중치 준비와 제작자 CPU 환경을 구별한다. 모델이나 서비스 재시작이 필요하면 작업공간 지침을 지킨다.
- 동작을 특정한 영어 문장으로 정리한다. 사용자가 제공한 원문과 시드를 우선한다. 태그에 소재·동작·검수 회차를 적는다. 시드가 없으면 42로 시작하고 비교할 때는 한 조건씩 바꾼다. 투영 각도와 배율은 관절 동작을 변경하지 않는다.
- `./scripts/workflow.sh command animationgpt generate --prompt "영어 동작 설명" --tag "대상·동작·r번호" --seed 42 --detach`로 접수하고 작업 ID를 남긴다. 연결이 끊기면 history에서 먼저 확인한다. 결과 검수만 요청받으면 새 작업을 접수하지 않는다.
- status로 종료 상태를 확인한 뒤 motion-export로 새 ZIP을 내려받는다. joints.npy의 shape, 유한 좌표, 동작 길이와 실제 포즈 영상을 확인한다. 접지·손목 간격·방향·타점·복귀를 검수하고 검술 정확도와 파일 생성 성공을 따로 판정한다. 포즈 영상이 없으면 result.json의 사유를 보고하고 전체 관절을 임의로 자르지 않는다. 자동 채택이나 등록은 하지 않는다.
