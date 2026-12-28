---
name: openai-credit-image-generation
description: Use OpenAI API credits to generate or edit images through the user's selected OpenAI Playground or API, then save and verify the outputs. Use when the user explicitly requests credit-funded image generation, not for ordinary built-in image generation or credit balance queries alone.
---

# OpenAI 크레딧 이미지 제작

[공통 제작 절차](../../domains/image-credit-main.md)에서 사용자 요청 범위, 경로 선택, 참조와 보관 기준을 먼저 확인한다. 제작 후 같은 문서의 저장·검증·보고 기준을 적용한다.

## 실행 경로

- API 또는 CLI를 지정했다면 사용 가능한 `imagegen` 스킬과 그 번들 CLI 지침을 따른다. API 키는 비밀로 취급하며 채팅에 보내도록 요청하지 않는다. 키가 없으면 로컬 환경에 안전하게 설정하도록 안내한다. Playground 로그인과 API 키는 별도 인증 수단이다.

## 제작과 보관

1. UI에 실제로 표시되는 모델·설정과 사용자가 선택한 품질을 사용한다. 비용이 발생하는 생성은 사용자가 요청한 범위 내에서 수행한다. 사용자가 예산을 지정했다면 이를 지키고, 불확실한 비용이나 반복 실패로 초과할 가능성이 있으면 진행을 멈추고 설명한다.
2. 생성 후 실제 이미지와 참조를 비교하고, 가능한 경우 파일의 크기·형식·투명도와 필요한 프레임·배치를 검사한다. 시각 검수와 런타임 검증은 구분하고, 생성 요청·생성 완료·파일 저장·채택을 각각 구분해 보고한다. 게임 애니메이션은 접지·앵커·프레임 연결과 소비 규격을 확인하며 미검증 사항을 명시한다.
