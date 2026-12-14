# 인간형 적 외형 베이스라인 v1

사용자가 채택한 인간형 적의 외형과 영상 생성 입력이다. 병사·경비, 도적 추격자, 근육질 경비대장의 공통 외형을 보관한다.

| 역할 | 필드 대기·걷기 입력 | 전투 준비 입력 | 전진 베기 입력 |
|---|---|---|---|
| 병사·경비 | [512×768](guard/guard-field-v1.png) | [768×768](guard/guard-combat-ready-v1.png) | [1280×1280](guard/guard-combat-slash-v1.png) |
| 도적 추격자 | [512×768](pursuer/pursuer-field-v1.png) | [768×768](pursuer/pursuer-combat-ready-v1.png) | [1280×1280](pursuer/pursuer-combat-slash-v1.png) |
| 경비대장 | [512×768](captain/captain-field-v1.png) | [768×768](captain/captain-combat-ready-v1.png) | [1280×1280](captain/captain-combat-slash-v1.png) |

이미지 해시·출처와 관련 영상 작업 ID는 [manifest.json](manifest.json)에 기록한다. 각 이미지는 ImageGen으로 만들었고, 해당 입력 크기로 비율을 유지해 조정했다. 영상 생성 결과와 스프라이트 시트는 별도로 검수·채택하며 게임 에셋 적용을 뜻하지 않는다.
