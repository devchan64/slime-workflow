# 워크플로 재사용 자산

문서 버전: main

## 채택본과 비공개 검수 이력

- `baseline/`에는 채택 원화·시트와 공개 원장·색인만 둔다. 기존 채택본의 고정 파일명과 버전은 유지한다. 인물 전신·확대본, 공용 엑스트라, 마네킨, 필드 원화에도 적용한다.
- 제작 전에 출력 위치를 작업공간의 `.qa/baseline-revisions/<작업 시각>/slime-workflow/baseline/<분류>/<ID>/`로 정한다. 생성기 자체의 비공개 작업 이력도 그대로 보존한다. 후보 그림, 비교표, 입력 프롬프트, `manifest-rYY.N.yaml`은 처음부터 비공개로 둔다. 추적 폴더에 임시로 생성하거나 승인 시 폴더를 통째로 복사하지 않는다.
- 비공개 이력과 기존 채택 기록·Git 이력에서 같은 자료의 올해 최대 리비전을 확인한 뒤 다음 번호를 쓴다. 재채택 전에 기존 원본과 해시를 보존한다. 승인된 파일만 `main`으로 복사하고 SHA-256을 대조한다.
- 공개 원장에는 실제 채택 경로·해시, 출처, 승인 근거와 리비전 번호를 남긴다. `adopted_from`은 승인 번호(예: `r3`), `private_revision`은 과거 입력의 식별자다. 비공개 기록은 해시로 대조하고 로컬 경로나 내부 프롬프트는 싣지 않는다. 색인은 현재 파일에만 링크한다.
- 저장 직후와 커밋 전에 `.venv/bin/python -m unittest workflow.tests.test_baseline_source_paths`를 실행한다. 무시된 파일도 검사하므로 잘못 생성했다면 원본과 기록을 비공개 위치에 보존하고 해시와 참조를 확인한 뒤 정리한다.

## 실명 인물과 엑스트라

[NPC 경로 색인](npc-main.md#제작-원본-경로)에서 분류를 찾고 `baseline/npc-<분류>/<경로명>/`에 원본을 둔다. [조연 원본](npc-supporting/README.md)은 오픈월드와 모든 캐릭터 스토리에서 동일한 인물 ID로 참조한다. 등장 지역이나 작품이 달라져도 원본을 복제하지 않는다.

[트레이스편 조연 4명](npc-supporting/README.md#트레이스편)의 삽화용 전신은 아래 가람편 집계에서 제외한다.

[공용 엑스트라 원본](npc-extras-main.md)은 `baseline/npc-extras-<유형>/`에서 관리한다. 가람편 조연과 실명 단역 74명의 원화와 제작 기록은 아래 등급별 목록에서 관리한다. 전용 채택본과 공개 원장은 등급별 인물 폴더에서 관리한다. 태경과 은찬의 야외 원화는 각 인물의 `field/`에 둔다. 가람편 배정표와 검수본은 NPC 원본 파일을 직접 참조한다.

| 가람편 서사 등급 | 전용 원화 | 공통 원화 | 인원 |
|---|---:|---:|---:|
| [조연](npc-supporting/README.md) | 14 | 0 | 14 |
| [실명 단역](npc-minor-main.md) | 60 ([지역 고정 24명](npc-minor-main.md#지역-고정-단역) 포함) | 0 | 60 |

새녘편에서 추가한 [일반 단역 19명](npc-minor/README.md#새녘편-전용-원화)은 모두 전용 원화를 쓴다.

페인편의 삽화 전용 NPC 15명은 [주요 사건 인물 2명](npc-key-figures/README.md#페인편), [조연 8명](npc-supporting/README.md#페인편), [일반 단역 5명](npc-minor/README.md#페인편-전용-원화)이다. 페인·만월·갈피를 함께 그릴 때는 [세 사람의 키 비교](height-comparison/feinn-height-main.png)를 따른다.

[유형·용도별 채택본](npc-catalog/extras-main.md)에서 기존 외형을 먼저 찾는다. [재사용 정책과 이름 규칙](npc-catalog/README.md)을 따른다.

## 자료 버전 규칙

신규 채택본은 `main`, 리비전은 `rYY.1`, `rYY.2` 순으로 표기한다. 기존 채택본도 수정 저장 또는 재채택 시 `main`으로 변경하고 새 리비전은 같은 자료의 올해 최대 순번에서 이어간다. 검수 중에는 현재 확정본을 유지한다. 교체 전에는 기존 파일을 이력에서 복구할 수 있는지 확인하고, 확정 후에는 파일명·문서 링크·해시가 선택한 결과와 일치하는지 확인한다. 등록부의 불변 버전과 기존 제작 기록은 보존한다.

베이스라인은 대상별 디렉터리에 개별 원본 파일로 보관한다. ZIP 등 압축 묶음을 만들지 않고 문서와 원장에서 각 파일을 직접 참조한다.

## 애니메이션 시트

PNG는 이 디렉터리에 보관한다. 재생 설정과 좌표는 [대상별 YAML 원장](../ledger/baselines/)에서 관리한다. 가람의 여러 동작은 [player-garam.yaml](../ledger/baselines/player-garam.yaml) 하나에 들어 있다. 시트마다 좌표 JSON이나 설정 YAML을 추가하지 않는다.

편집과 복원은 [스프라이트 시트 편집기 안내](../docs/tools/sprite-sheet-editor/README.md#스프라이트-원장)를 따른다. 외형 참조와 마네킨 등 일반 제작 자료는 각 디렉터리의 기존 관리 방식을 유지한다.

### 프레임 수가 달라지는 교체 채택

1. 사용자가 선택한 검수본의 해시와 원본 프레임 번호를 대조한다. 원본의 FPS와 시트의 재생 FPS를 구분하고, 단발 공격의 타점·복귀와 검끝 보정이 남아 있는지 확인한다.
2. 기존 시트와 원장 기록의 복구 위치를 남긴다. 채택한 셀 순서에 맞춰 행·열, 크기, 프레임 ID, 앵커, 머리 기준, 재생 순서를 다시 계산한다. 파일명에 프레임 수가 있으면 새 셀 수를 반영한다.
3. [원장 편집 스킬](../skills/shared/slime-ledger-edit/SKILL.md)에 따라 베이스라인 DB 저장 경로로 교체한다. 기존 리비전은 비공개로 보존하고, 원장과 각 목록의 참조를 새 채택본에 맞춘다.
4. 발행된 원장과 DB의 이미지 해시·경로를 비교한다. 편집기에서 새 경로를 다시 불러와 셀 수와 재생 설정을 확인한다. 게임 등록은 별도 요청이 있을 때 진행한다.

## 제작 자료

이 경로는 승인된 제작 자산을 식별자·버전·출처·해시와 함께 보관한다. 생성 후보와 게임 런타임 채택은 구분한다.

- [페인편 대련 무기 비례](props/feinn-weapons-main.png) · `baseline.props.feinn-weapons` · `main` · ImageGen · `feinn-equipment-continuity-r3/feinn-weapons` · SHA-256 `6e062e468ed4c1ebfa5450b82112d2347dc1e0d33ea954b76663be9ef2303fe8`
  - 페인 신장 175cm 기준으로 왼쪽부터 페인 장창 약 188cm, 만월 장창 약 181cm, 장봉 약 156cm, 양손 연습검 약 127cm다. 머리카락을 포함한 그림에서 환산한 작화 참고값이다. 가슴 보호구는 아래 판정 장비 원화를 따른다.
- [페인편 대련 판정 장비](props/feinn-judging-main.png) · `baseline.props.feinn-judging` · `main` · ImageGen · `feinn-equipment-continuity-r1/feinn-judging` · SHA-256 `2d054ede98d84f46ec8b941a44da7a9d1864ba90df53e48c4a6b28281e8f248a`
  - 가슴 유효 면에 닫힌 원과 옆끈의 열린 잔광을 구분한다. 판정석은 한 쌍이다. 57.12~58.02는 뒷덮개의 절개와 실 위치만 참조한다. 60.03의 옆끈은 교체한 덮개와 별개다.
- [페인편 갈대나루 섬유 짐](props/feinn-fiber-main.png) · `baseline.props.feinn-fiber` · `main` · ImageGen · `feinn-recurring-props-01-r1/feinn-fiber` · SHA-256 `f0fe378857012e3e673c7a8c9320d4b5c7184bd8535104747b7e58868e5b350c`
  - 01·09·56장. 널청에서는 젖은 천을 길게 펴고 하역 중에는 접은 짐을 주고받는다.
- [페인편 두 교관의 국그릇과 숟가락](props/feinn-tableware-main.png) · `baseline.props.feinn-tableware` · `main` · ImageGen · `feinn-recurring-props-01-r2/feinn-tableware` · SHA-256 `8b72c94dfdd7268dbd036122054eefabf1af7c673db1fd3867696c9be1f67204`
  - 01·08·32·50·61장. 두 교관의 식기는 갈색 테가 있는 국그릇과 붉은 나무 숟가락이다. 인물보다 눈에 띄는 잔금·반점·반사광을 줄이고 갈색 테와 접촉 그림자는 남긴다.
- [페인편 도장 연결문과 새집의 열쇠](props/feinn-keys-main.png) · `baseline.props.feinn-keys` · `main` · ImageGen · `feinn-recurring-props-01-r1/feinn-keys` · SHA-256 `a60834cb8ef5cc4c774020320f1d6149882e66a4e49650547678f1ec27c1f293`
  - 07장 연결문은 둥근 철제 열쇠 하나, 30~31장 새집은 같은 모양의 황동 열쇠 둘이다. 50장 겨울 집 열쇠와 섞지 않는다.
- [페인편 가새의 매달린 연습 인형](props/feinn-dummy-main.png) · `baseline.props.feinn-dummy` · `main` · ImageGen · `feinn-recurring-props-01-r1/feinn-dummy` · SHA-256 `17c36cb17058a81be00a8b5891a24b745cfa1b6a082768ad10eb715c984f276e`
  - 16장. 윗고리에서 분리되는 천 인형으로 발이 따로 흔들린다. 켠이 내린 뒤 가새가 벽에 걸어 둔다.
- [페인편 비껴의 장창 미끄럼끈](props/feinn-grip-main.png) · `baseline.props.feinn-grip` · `main` · ImageGen · `feinn-recurring-props-01-r1/feinn-grip` · SHA-256 `018c5f97bf05811da16ef8ece19d1ecb481f7046f6a2de4036c4277515d4beeb`
  - 43.05~47.03. 비껴의 창에만 묶인 미끄럼끈이다. 조정 뒤 두 손가락 길이만 남긴다. 만월의 뒷덮개 실과 구분한다.
- [페인편 살랑의 여섯째 결승 부채](props/feinn-handfan-main.png) · `baseline.props.feinn-handfan` · `main` · ImageGen · `feinn-recurring-props-02-r1/feinn-handfan` · SHA-256 `de909187c82944c995129f2efbdbd481550ab07c79072588698ba321e2b632e9`
  - 03장. 여섯째 결승 기념품이다. 배에서 난간과 겹쳐 보면 만월의 낮은 뒷손부터 가려진다. 판정 자료로 쓰지 않는다.
- [페인편 살랑의 양면 둥근 부채](props/feinn-fan-main.png) · `baseline.props.feinn-fan` · `main` · ImageGen · `feinn-recurring-props-02-r1/feinn-fan` · SHA-256 `7b4449345f1d4cec25080ebd96aa511df9728b276912415b4a985ba44c0478d0`
  - 06장. 둥근 부채 한 자루의 앞면은 해, 뒷면은 물에 비친 빛이다. 테와 손잡이를 유지한다.
- [페인편 길드 창구에서 보이는 증서 겉면](props/feinn-credential-main.png) · `baseline.props.feinn-credential` · `main` · ImageGen · `feinn-recurring-props-02-r1/feinn-credential` · SHA-256 `9db77dbd3e3940488e4a5d02ea823770bbb045bf4c7baffcd8f8bcf5963be3f0`
  - 10·12·30·59·65장. 닫힌 증서의 겉면만 보인다. 신원과 잔액을 가리고 59장에서는 사비 대련의 보증금 반환 때만 쓴다.
- [페인편 두 교관의 얼굴이 맞닿는 부채](props/feinn-splitfan-main.png) · `baseline.props.feinn-splitfan` · `main` · ImageGen · `feinn-recurring-props-02-r1/feinn-splitfan` · SHA-256 `915cff0a448a3f33d47b0883ca2c8acd3bf0f0ee16e4e84ea2b9df5317c9b891`
  - 29·38장. 접부채를 펼치면 왼쪽 페인과 오른쪽 만월의 얼굴이 중앙 주름에서 맞닿는다. 응원 상품에만 쓴다.
- [페인편 간판 고정 못 두 개와 공용 옷걸이](props/feinn-nails-main.png) · `baseline.props.feinn-nails` · `main` · ImageGen · `feinn-recurring-props-02-r1/feinn-nails` · SHA-256 `ad394aa53e2b45b0d729864551f441336b02c37e1496c532eb1b9b26df0b6389`
  - 38장 경유 시 관리인이 간판에서 뺀 못 두 개를 공구함에 보관했다가 61장에 공용 옷걸이를 고정하는 데 쓴다. 두 판의 구멍 간격을 맞춘다.
- [목재 기중기 4면 정투상도](props/quarry-wooden-derrick-orthographic-main.jpg) · 깨진 채석장과 돌온재의 공용 소품 외형 기준. `baseline.props.quarry-wooden-derrick-orthographic` · `main` · Antigravity 제작, 회전판 위에 권양기를 배치한 정투상도 r4 채택 · 1024×1024 JPG · SHA-256 `f0093caa9239fcdcac77bafa130dc478b31d16f7ac1a5feb1e49a0b5d1a34418`
- [목재 기중기 쿼터뷰](props/quarry-wooden-derrick-quarter-main.jpg) · 깨진 채석장과 돌온재의 공용 소품 사선 외형 기준. `baseline.props.quarry-wooden-derrick-quarter` · `main` · Antigravity 제작, 정투상도 r4 기반 쿼터뷰 r13 채택 · 1024×1024 JPG · SHA-256 `0920cb88a522773456cb490c3d8c095ea882d4a4eb3dcd5afd7f0d63b5a90281`
- [흰마루 게시판](props/whiteridge-notice-board-main.png) · `baseline.props.whiteridge-notice-board` · `main` · MiniMax H3 `2026-12-31_12-34-23-4b5f510b` · SHA-256 `4a23911b9f0534c96236be401d421f373fdb40490dddb451149551883c3d09e8`
- [바람매듭 게시판](props/windknot-notice-board-main.png) · `baseline.props.windknot-notice-board` · `main` · MiniMax H3 `2026-12-31_12-34-23-9740aa49` · SHA-256 `0343db6b1bded45f2286ba4a3a8239f256215cecb7ed7c0affe805b346c22854`
- [재울 게시판](props/jaeul-notice-board-main.png) · `baseline.props.jaeul-notice-board` · `main` · MiniMax H3 `2026-12-31_12-34-24-e7234b34` · SHA-256 `1425d3bf74919ac96a5c1ed2538431f3896fcd49c2cf7201ae33f39fb1345ce6`
- [이슬온 게시판](props/iseulon-notice-board-main.png) · `baseline.props.iseulon-notice-board` · `main` · MiniMax H3 `2026-12-31_12-34-25-8f76c048` · SHA-256 `33e02acbc3c5985175400ae2a87ad219cbc5d3c39b8f9e95baa9123ae7294ec6`
- [돌온재 게시판](props/stonewarm-notice-board-main.png) · `baseline.props.stonewarm-notice-board` · `main` · MiniMax H3 `2026-12-31_12-34-25-fe0ab437` · SHA-256 `053dd5148e1120e66a5a7a98d19bca8e1bfe1818ec0e44230ba14a5f25a3ff5e`
- [별우물 별등](props/starwell-star-lantern-main.png) · `baseline.props.starwell-star-lantern` · `main` · MiniMax H3 `2026-12-31_13-11-49-f757501d` · SHA-256 `248910303b14f4bcac64e47b3e62c5ab37aef18a65df2b1acc2dc8bcbafb86df`
- [가람](player/garam/README.md)의 외형과 전투 시작 프레임, 동작은 `player/garam/`에 보관한다.
- [가람 기준 키 비교 PNG](height-comparison/) · [키 설정과 검수 기준](../docs/character-baseline-body-first.md#가람-기준-키-비교)
- [NPC 목록](npc-main.md)에서 인물별 `npc-<분류>/<경로명>/manifest.yaml`을 확인한다. 개명한 인물은 현재 이름에 맞춘 경로명을 사용한다. 등록 ID와 원화 참조 ID는 제작 기록의 값을 유지한다.
- [마네킨 베이스라인](mannequin/README.md): 현재 신체·피부·얼굴 기준의 원본과 생성기 참조 목록.
- [익명 적 NPC 원화](npc-enemy-extras/README.md): [적 NPC 전체 분류](npc-enemy-main.md)에서 실명 단역과 주요 인물도 확인한다.

채택된 캐릭터·몬스터 스프라이트와 애니메이션·앵커 메타데이터의 관리 원본은 `slime-assets/assets/sprites/`다. 워크플로의 모션·리그·중간 결과와 구분하고 사용자 채택 후 명시적으로 전달한다.

과거 실행 기록의 입력 경로는 당시 출처로 보존한다. 공개 자산에 비공개 설계·인증정보를 포함하지 않는다.

## 캐릭터 스토리 주요 사물

주요 사물의 원화와 제작 기록은 `baseline/character-story/` 아래 해당 스토리 폴더에 보관한다. 도시나 필드에 등장하는 주요 사물도 캐릭터 스토리로 분류한다. 지역 문서에서 사물의 외형이나 상태를 설명할 때는 캐릭터 스토리 원본을 링크한다.

## 가람편 프롤로그 포로

[저장고 포로 4방향 v1](npc-extras-villager/prisoner/prisoner-four-directions-v1.png) · [제작 정보](npc-extras-villager/prisoner/manifest.yaml) · 검토 대기. 062 재생성본 오른쪽 인물의 외형과 복장 기준이다. 배경과 조명은 장면별 원화를 따른다.

## 캐릭터 스토리 가람편 프롤로그 운송대 제작 기준

| 대상 | 참조 원화 | 장면에서 대조할 부분 |
|---|---|---|
| 나귀 | [회색 나귀 v1](character-story/garam/animals/gray-draft-donkey/gray-draft-donkey-v1.png) | 긴 귀, 밝은 주둥이, 짧은 갈기, 앞발을 든 보행 자세와 갈색 가죽 마구 |
| 짐수레 | [네 바퀴 짐수레 v1](character-story/garam/vehicles/freight-wagon/freight-wagon-v1.png) | 낮은 판자 짐칸, 앞뒤 차축, 작은 앞바퀴와 큰 뒷바퀴, 앞차축 쪽에서 뻗는 두 끌채 |

운송대 장면을 그릴 때 두 원화를 각각 입력한다. 결착 상태의 배치와 비례, 앞차대와 마구의 형태는 채택된 [나귀와 짐수레 결착도 v1](character-story/garam/vehicles/freight-wagon/donkey-hitched-wagon-v1.png)을 참조한다. 나귀는 앞바퀴보다 앞에 서고 두 끌채는 몸 양옆을 지난다. 화물 고정줄은 상자에서 짐칸의 고리로 이어진다. 인물의 자세와 짐의 배치는 해당 장면 대본에서 가져온다.

## 베이스라인 스프라이트 시트

[전투 영상과 게임용 시트](../docs/character-baseline-body-first.md#전투-영상과-게임용-시트)에서 무기 여백, 피격 효과 제외, 게임용 6fps 추출과 등록 검증을 확인한다.

영상 생성 기준은 **24fps**, 제작용 베이스라인 시트의 재생 기준은 **12fps**다. 원본 영상의 FPS는 유지하고 시트 재생 설정 YAML에는 `animation.fps: 12`를 기록한다. 24fps 원본에서 1배속은 2프레임 간격(0, 2, 4, …), 2배속은 4프레임 간격(0, 4, 8, …)으로 추출한다. 출처에 선정한 프레임 번호를 기록하고 지정 배속의 재생 시간과 대조한다. 게임용 6fps 시트는 원본 영상에서 직접 만드는 별도 파생본이다.

**베이스라인 시트는 배경을 정리하지 않는다.** 선택한 원본 프레임의 배경색과 발밑 그림자를 그대로 둔다. 흰색 통일, 투명화, 그림자 제거와 잔색 보정은 게임용 시트 제작 단계에서 진행한다. 검수 시 원본 프레임과 해당 셀의 배경과 접지부를 대조한다. 기존에 별도 보정한 채택본은 후속 제작의 기준으로 삼지 않는다.

**베이스라인 스프라이트는 원본 프레임의 크기와 크롭 영역을 변경하지 않는다.** 영상에서 선택한 프레임 전체를 원본 해상도 그대로 한 칸에 배치한다. 기존 시트를 교체할 때도 새 원본의 크기를 따른다. 예를 들어 512×768 영상에서 추출한 프레임은 기존 시트의 칸이 384×512여도 512×768로 유지한다.

사용자 승인 예외: `2026-12-15_07-03-43-4f2f63a2` 롱소드 베기 v1은 모든 프레임에 동일한 `(0, 180, 1024, 1024)` 공통 크롭을 적용한다. 다른 베이스라인에는 위 원본 유지 규칙을 적용한다.

[새녘 야외 휴식 main](player/mimyeong/sprite-sheets/saenyeok-rest-front-right-56frames-main.png)은 기본 복장 r27.1 시트 56프레임을 12fps로 한 번 재생한다.

[새녘 야외 걷기 main](player/mimyeong/sprite-sheets/saenyeok-walk-front-right-20frames-main.png)은 기본 복장 r27.1 시트 20프레임을 12fps로 반복한다.

[새녘 야외 대기 main](player/mimyeong/README.md#코스튬용-공통-동작)은 기본 복장 r27.1 시트 28프레임을 채택했다.

[트레이스 야외 동작 main](player/trace/README.md#야외-동작-시트)은 r27.3 기본 복장 대기 28프레임, 걷기 20프레임, 휴식 48프레임을 채택했다.

[가람 롱소드 흘리기 main](player/garam/sprite-sheets/garam-longsword-parry-left-28frames-main.png)은 r20 보정 영상에서 추출한 r1을 채택했다. 왼쪽 방향의 1024×1024px 셀 28개를 7열×4행으로 배치하고 12fps로 약 2.33초간 단발 재생한다.

[가람 롱소드 피격 main](player/garam/sprite-sheets/garam-longsword-hurt-right-12frames-main.png)은 r4 개선본을 채택했다. 768×768px 셀 12개를 4열×3행으로 배치하고 12fps로 1초간 단발 재생한다.

[가람 롱소드 강격 main](player/garam/sprite-sheets/garam-longsword-strong-strike-right-42frames-main.png)은 r1 최적화본을 채택했다. 기존 107프레임 중 11~93번을 두 프레임 간격으로 추출해 42프레임, 12fps, 3.50초 단발로 재생한다.

사용자 승인 예외로 `2026-12-17_07-19-52-bf966ef0` 롱소드 강격 v1은 107프레임 전체에 공통 크롭 (51, 0, 1024, 974)을 적용하고 상단 경계를 50px 연장해 1024×1024 칸 중앙에 모션 영역을 맞춘다.

[가람 롱소드 강베기 main](player/garam/sprite-sheets/garam-longsword-heavy-slash-right-28frames-main.png)은 r1 압축본을 채택한 28프레임 단발 동작이다. 1024×1024px 셀을 7열×4행으로 배치하고 12fps로 재생한다. 원본 19·20번의 검끝 보정은 채택본 7·8번에 남아 있다.

기존 강베기 v1(`2026-12-17_07-17-58-0a4aac57`)은 사용자 승인에 따라 73프레임에 공통 크롭 (26, 0, 1024, 951)을 적용하고 상단에 73px을 추가해 모션 영역을 중앙에 맞췄다. 19·20번 프레임에서 잘린 검끝은 AI로 추정 복원했다.

롱소드 틈새 찌르기 v1(`2026-12-19_16-05-15-a00323fd`)은 사용자 승인에 따라 56프레임에 공통 크롭 (0, 264, 1007, 760)을 적용하고 왼쪽 17px과 하단 8px을 연장해 1024×768 칸 중앙에 모션 영역을 맞췄다.

- 모든 칸의 너비와 높이를 원본 프레임과 같게 하고 모든 행의 높이를 통일한다. 셀 안에서 이미지를 확대·축소하거나 이동하지 않는다.
- 원본 여백을 그대로 보존한다. 20px 여백을 맞추기 위한 패딩, 자동 크롭, 수동 크롭은 적용하지 않는다. 게임용 크기 최적화는 별도 파생본에서 진행한다.
- 앵커는 원본 좌표계에서 지정한다. 등록 전 시트를 다시 분할해 각 칸의 크기와 픽셀이 선택한 원본 프레임과 일치하는지 확인하고 좌표맵과 재생 설정의 프레임 크기도 대조한다.

## 도시·야외 필드 배경 원화

도시와 필드의 베이스라인은 지형과 시설을 보여 주며 인물을 포함하지 않는다. [배경 원화 기준](map-compositions.md#배경-원화-기준)을 따른다.

[구도별 비교](map-compositions.md)에서 도시 7곳·야외 필드 25곳의 월드맵 전경, 높은 사선 원경, 눈높이·낮은 사선 장면과 국소 원화를 함께 찾을 수 있다. 지역별 전체 원화와 출처는 [도시 목록](city/README.md)과 [필드 목록](field/README.md)을 따른다.

## 캐릭터 스토리 인물

[조연](npc-supporting/README.md) · [실명 단역](npc-minor-main.md) · 인물별 채택본과 제작 기록
