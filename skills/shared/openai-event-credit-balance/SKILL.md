---
name: openai-event-credit-balance
description: OpenAI API 조직의 이벤트·프로모션 크레딧 잔액과 만료일을 확인할 때 사용한다. ChatGPT 구독 사용량이나 Business 워크스페이스 크레딧 조회와 구분한다.
---

# OpenAI 이벤트 크레딧 잔액 조회

사용자가 API 이벤트·프로모션 크레딧의 잔액을 묻거나 확인을 요청하면, 연결된 서비스의 관련 읽기 전용 기능이 있으면 우선 사용하고, 없으면 사용자의 기존 브라우저에서 [API Platform Credit grants](https://platform.openai.com/settings/organization/billing/credit-grants)를 연다. 조직 선택기를 확인하고 사용자가 지정한 조직 또는 기존 문맥에서 확인된 조직을 사용한다. 조직이 불분명하고 결과에 영향을 주면 질문한다.

1. 로그인 또는 조직 소유자 등 필요한 권한이 없으면 화면에서 확인한 상태를 설명하고 적절한 계정으로 접근하도록 요청한다. 비밀번호나 API 키를 대화에 요청하지 않는다.
2. 화면에서 조직, 조회 시점, 표시된 총 잔액과 이벤트·프로모션 지급 건의 잔여액, 만료일 및 상태를 확인해 표시 가능한 값만 보고한다. 통화와 시간대를 표시하거나 미표시임을 밝힌다. 표시되는 정보가 부족하면 추정하지 않는다. 각 지급 건이 특정 이벤트에 해당하는지 화면에 근거가 없으면 단정하지 않는다.
3. API Usage의 비용 보고와 Credit grants 잔액은 다른 정보다. 사용량을 잔액처럼 제시하거나 사용량을 지급액에서 임의로 빼지 않는다. 구매 크레딧 및 자동 충전은 화면에서 확인한 경우에만 상태를 말한다. 조회만 요청받았을 때 구매·충전·설정 변경을 하지 않는다.
4. 잔액이 0이거나 지급 건이 보이지 않을 때는 조직·만료·권한을 확인하고 화면상 결과와 제한을 명확히 보고한다. 인증 실패 또는 데이터에 접근할 수 없으면 금액을 만들어내지 않는다.

ChatGPT 또는 Business 워크스페이스 크레딧인지 명시한 요청에는 해당 제품의 결제 화면을 사용하고 API 잔액과 합산하지 않는다.

공식 참고: [API 크레딧 혜택 및 잔액 확인](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions), [선불 API 결제](https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing).
