# 관리 GUI 화면 목록

[기본 등록 도구](../catalog/generator-catalog.md)와 게시 화면을 구분한다. 검수 당시의 주소와 수량은 [화면 검수 기록](management-screen-review.md)을 참고한다.

| 영역 | 독립 화면 또는 경로 | 대화 내 경로 | 후속 검수 범위 |
| --- | --- | --- | --- |
| 이미지 생성·편집 | MiniMax H3 이미지·건물·마네킨·캐릭터·표정·소품·식생·빌보드 가이드·심리스 타일, Qwen 이미지 레이어 분리 | 이미지 도구 | 참조 순서, 입력 복원, 결과 조회 |
| 영상·동작 | MiniMax H3 FL2VA·Ref2VA, Kimodo, DWPose | 영상·모션 도구 | 조건 입력과 결과 재생 |
| 메인스토리 | `story-editor` | 장면 검수 | 대본과 단계별 진행 |
| --- | --- | --- | --- |
| 오디오·텍스트 | `music-heartmula`, `sfx-dasheng-audiogen`, `prompt-translation`, `writer-agent` | 각 생성 폼 | 입력·이력·결과, 음악·효과음 재생 중 접기와 오류 |
| 모델 관리 | `model-management` | 생성기의 모델 준비 링크로 이동 | 목록·카탈로그·백업 비교의 조회 상태와 선택 복구 |
| 편집·에셋 | `sprite-sheet-editor`, `effect-editor`, `building-editor`, `asset-editor` | 대화의 빌보드 검색 등은 별도 선택 흐름 | 원본 선택, 편집·검수, 저장·내보내기의 안전한 검증 범위 |
| 지도 | `world-map`; 도시·필드 지도와 전투필드 검수 | 대화에서 지도 검수로 이동 | 선택·확대·연결, 로딩 오류, 초안과 그래픽 표시 |
| 게임 UI 정적 검수 | 전투 레이아웃 검수 HTML | 도구 목록에서 독립 문서로 이동 | 게시본과 소스의 일치, 확대·키보드·그래픽 렌더 |

[편집기 사용설명서와 협업 도구](../tools/README.md) · [보관 이력](../management-clients.md#보관-이력)
