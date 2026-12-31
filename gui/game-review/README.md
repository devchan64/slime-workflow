# 전장과 스토리 검수 모듈

문서 버전 main

8770의 gui/serve.py가 검수 소스와 프론트 게임 입력을 해시로 비교한다. 전장 조작·모의 경로·대상 선택·Phaser 수명과 번들 조립은 이 디렉터리에서 관리한다. 빌드 시 프론트의 공개 게임 상태와 에셋 서비스가 발행한 샘플 지형을 결합한다. 공식 검수에서는 워크플로가 전달한 전장으로 교체한다.

프론트 저장소 루트에서 `bash ../slime-workflow/gui/game-review/scripts/build_ui_review.sh --test`로 모의 전장과 번들 보관을 확인한다. 같은 명령에서 --test를 빼면 설치된 게임 의존성과 어댑터를 임시 빌드 경로에 연결하고 원본 잠금을 검증한 후 .tmp 아래에 번들을 만든다. 실행 시에는 검증된 스냅샷만 제공한다.

manifest v2의 battlefield-layout 모듈은 mountReviewPage로 연결하고 dispose로 해제한다. 스토리 연출은 assets/story-director.js에서 불러오며 계약 모듈과 배우 청크도 같은 manifest에 포함한다. 이 경로를 바꿀 때는 StoryStage.jsx와 game_native_loader.js를 함께 확인한다.
