# 기본 캐릭터 기준 자료

동작별 베이스라인은 [스프라이트 시트 폴더](sprite-sheets/)에 보관한다. PNG 원본은 이 폴더에 두고 프레임 좌표와 재생 설정은 [플레이어 베이스라인 원장](../../../ledger/baselines/player-default.yaml)에서 함께 관리한다.

버클러가 포함된 자세 자료는 과거 생성 기록으로 보존하며 현행 전투 에셋의 기준으로 사용하지 않는다.

- 중성형 6.4등신 마네킨 기준 정식 채택본 · [전신 8방향](default-eight-directions-v1.png) · [기본복장 4방향](default-outfit-four-directions-v1.png)
- [양손 장검 경계 자세](default-longsword-combat-side-v1.png) · [생성 기록](default-longsword-combat-side-v1.yaml) · 기본 캐릭터 양손 장검 자세, 정식 채택본
- 양손 장검 전투 준비 영상용 768×768 시작 이미지 · [이미지](default-longsword-combat-side-768x768-v1.png) · [출처와 변환](default-longsword-combat-side-768x768-v1.yaml)
- 기본복장 오른쪽 앞 제자리 대기 · 12fps, 28프레임 · [대기 시트](sprite-sheets/idle-front-right-28frames-v1.png)
- 기본복장 오른쪽 앞 제자리 걷기 · 12fps, 13프레임 반복, 5열 · [걷기 시트](sprite-sheets/default-walk-front-right-13frames-v1.png)
- [라이트아머 걷기 v1](sprite-sheets/default-light-armor-walk-front-right-6frames-v1.png) · 오른쪽 앞, 6fps 파생 시트, 6프레임 반복, 3열 × 2행, 1024×1024 셀. 공통 앵커는 접지 검수 전 임시값이다.
- [복싱 원투 v1](sprite-sheets/default-boxing-one-two-right-12fps-v1.png) · 오른쪽 방향, 20프레임, 12fps·1배속, 4열×5행.
- 기본 캐릭터 롱소드 전투 준비 v1 · 12fps, 28프레임 반복, 768×768 · [준비 시트](sprite-sheets/default-longsword-ready-right-28frames-v1.png)
- 기본 캐릭터 롱소드 전진·베기·복귀 v1 · 12fps, 36프레임, 1024×1024 공통 크롭 · [베기 시트](sprite-sheets/default-longsword-slash-return-left-36frames-v1.png). 이전 4쪽 시트는 작업 트리에서 삭제했으며 기존 게임 에셋의 출처는 Git 이력으로 보존한다.
- [휴식 60프레임 v1](sprite-sheets/default-rest-front-right-60frames-v1.png) · [재생 설정](../../../ledger/baselines/player-default.yaml) · 384×512px, 4열, 12fps로 앉기·정지·일어서기를 재생합니다.
- [쇼트소드 전투 기본자세 · 오른쪽 방향 480p v1](480p-combat/default-shortsword-combat-right-480p-v1.png) · [생성 기록](480p-combat/default-shortsword-combat-right-480p-v1.yaml): 현행 기준. 왼손에 쇼트소드를 들고 화면 오른쪽의 허수아비를 바라보는 자세다.
- [쇼트소드 허수아비 한손 내려베기와 복귀 · 12fps 프레임 시트](480p-combat/default-shortsword-dummy-downward-slash-return-480p-12fps-sheet-v1.png) · [배치 기록](480p-combat/default-shortsword-dummy-downward-slash-return-480p-12fps-sheet-v1.yaml): 24fps 생성 영상에서 일정 간격으로 추출한 46프레임을 8열×6행으로 배치했다.
- [라이트아머 쇼트소드와 허수아비 대치 · 480p](480p-combat/default-shortsword-light-armor-combat-right-480p-v1.png) · [생성 기록](480p-combat/default-shortsword-light-armor-combat-right-480p-v1.yaml): 기본복장 허수아비 배치를 참조한 라이트아머 기준 자료.
- [정면 대화 초상화](default-face-front-v1.png) · [생성 기록](default-face-front-v1.yaml): 채택된 8방향 시트의 정면 얼굴을 기준으로 생성했다.
- [라이트아머 4방향 복장](default-light-armor-four-directions-v1.png) · [등록 기록](default-light-armor-four-directions-v1.yaml): 가슴·복부 가죽 갑옷, 셔츠, 긴바지, 가죽 건틀릿과 부츠를 갖춘 사용자 지정 복장 기준. 체형 비율의 정밀 검수는 필요하다.
- [풀플레이트 아머 4방향 복장](default-full-plate-armor-four-directions-v1.png) · [등록 기록](default-full-plate-armor-four-directions-v1.yaml): 가죽 속갑옷 위에 성형 가죽 보호판을 겹치고 금속 버클로 결합한 사용자 지정 복장 기준. 헬멧·끈 결합은 제외하며 원본 체형 일치와 동작 시 관절 간섭은 정밀 검수가 필요하다.

기준 자료 등록은 생성기의 기본 입력이나 게임 에셋을 자동으로 변경하지 않는다.

