# 워크플로우 UI 가이드 목차

게임과 관리도구가 공유하는 시각 기준은 slime-server-private의 통합 HTML 가이드에서 관리한다. 이 목차에서는 관리도구의 사용 흐름, 적용 현황과 검수 절차를 찾을 수 있다. 관리 도구의 모바일 검수는 필수가 아니며 데스크톱·확대 및 데스크톱 내 좁은 패널은 [검수 기준](accessibility-review.md)을 따른다. 생성기마다 같은 역할의 요소를 구별하기 쉽고 같은 순서로 읽을 수 있도록 관리한다. 개별 생성기 사용법은 해당 생성기 페이지에서 제공한다.

1. [글자·행간과 레이아웃 여백](../../../slime-server-private/docs/design/system/specifications/client-rendering/ui-visual-guide/typography-type-scale.html#section-spacing): 정보 레벨과 레이아웃별 수치 기준.
2. 통합 UI 가이드의 [컴포넌트](../../../slime-server-private/docs/design/system/specifications/client-rendering/ui-visual-guide/components.html)와 [레이아웃](../../../slime-server-private/docs/design/system/specifications/client-rendering/ui-visual-guide/layout.html) 목차에서 역할별 기준을 확인한다. 독립 창을 구성할 때는 [관리도구 페이지](../../../slime-server-private/docs/design/system/specifications/client-rendering/ui-visual-guide/layout-tool-page.html)를 먼저 확인한다.
3. [생성기 사용 흐름](generator-workflows.md): 입력·진행·이력·결과의 공통 계약.
4. [이미지 생성기 페이지 UI](image-generator-pages.md): 참조 입력·프롬프트 검토·이미지 결과와 이력 재사용.
5. [접근성과 검수](accessibility-review.md): 실제 화면의 검수 방법과 범위.
6. [적용 현황](adoption-status.md): 확인 시점과 미적용·미검증 범위.
7. [검수 기록](history/): 과거 확인 내용과 당시의 한계.
8. [화면 목록](screen-inventory.md): 독립·대화 내 연결과 후속 검수 범위.

기존 [워크플로우 UI 가이드](../management-ui.md)는 기존 링크와 도구별 동작 명세를 유지한다. 공통 서식·컴포넌트·레이아웃은 통합 HTML 가이드의 해당 항목을 수정하고 여기에서 연결한다. 과거 계획 및 검수 기록은 현행 구현이나 규칙의 근거로 자동 승격하지 않는다. 기능별 실행·저장 계약은 [클라이언트 가이드](../management-clients.md), 생성기 문서 관리는 [생성기 구성 가이드](../generator-structure.md)를 따른다.

수치와 사용 흐름은 목표 계약이다. 각 화면이 실제로 준수하는지는 적용 현황 및 검수 기록에서 확인한다. 문서 이동 시 기존 제목 앵커와 외부 참조를 유지하거나 함께 수정한다.

효과음 생성 버튼의 기본·키보드 초점·비활성 상태는 [실제 화면 검수 절차](accessibility-review.md#효과음-생성-요청-검토)를 따른다. 게임과 관리도구의 시각 사례는 공유 작업공간의 [SLIME UI 가이드 · 화면별 사례](../../../slime-server-private/docs/design/system/specifications/client-rendering/ui-visual-guide/case-sfx.html#workflow-sfx)에서 함께 관리한다.
