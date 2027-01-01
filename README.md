# slime-workflow

문서 버전: main

로컬 GPU 기반 이미지·모션·음향 제작과 게임 에셋 검수를 위한 워크플로를 제공한다. 생성 결과는 후보이며 검수와 명시적인 채택을 거쳐 에셋 저장소에 등록한다.

## 시작하기

### 1. 워크플로 설치

맵 검증용 Python 엔진은 이 저장소의 `vendor/`에서 설치한다. 처음 설치하거나 엔진이 변경되면 아래 설치 명령을 실행한다. `./scripts/workflow.sh setup --scope management --plan`은 설치할 엔진 경로를 `engine_wheel`에 표시한다. 파일이 없거나 체크섬·설치 경로가 맞지 않으면 `missing_requirements`에 원인이 표시된다. 설치는 가상환경을 준비하기 전에 이 오류를 거부하고, 설치 후 배포 파일과 설치된 모듈을 대조한다.

`./scripts/workflow.sh doctor`는 관리 및 UI 환경에서 엔진을 불러오지 않고 설치 버전·경로·Python 소스와 배포본을 대조한다. 차이가 있으면 `engine_mismatch`와 원인을 표시하고 실패로 종료한다. 같은 버전의 엔진 소스가 누락되거나 변경됐다면 워크플로 설치를 다시 실행한다. 설치기는 검증한 로컬 Wheel만 사용해 엔진을 한 번 재설치하고 결과를 확인한다. 배포본에 없는 Python 파일은 삭제하지 않고 오류로 보고한다.

수동 검사는 저장소 루트에서 `.venv/bin/python -I -m slime_engine.verify_install vendor`로 실행한다.

엔진을 갱신할 때는 엔진 빌드 결과의 Wheel, `SHA256SUMS`, `engine_distribution.py`로 `vendor/`의 세 파일을 교체하고 루트 `requirements.txt`의 파일명을 함께 갱신한다. Docker 검수도 같은 파일을 사용한다.

Linux에서 Git, Bash, curl, Python 3.12 이상의 venv·pip, Node.js 22와 npm을 준비한다. 각 명령은 slime-workflow 루트에서 실행한다. 같은 상위 폴더의 slime-frontend와 slime-assets를 사용한다. 기본 맵 잠금은 인접한 slime-server에서 읽는다.

```bash
./scripts/workflow.sh setup --scope management
./scripts/workflow.sh setup --scope hermes-mcp
. .venv/bin/activate
python3 -c 'from yaml import CSafeLoader'
npm ci --prefix ../slime-frontend
```

TUI의 gateway·gui Setup은 첫 번째 명령만 실행한다. 게이트웨이는 Agent Hub도 함께 시작하므로 두 번째 명령으로 `.local/hermes-mcp/bin/python`을 준비한다. 로컬 포트 8770부터 8773까지 비어 있어야 한다. 별도 MCP 클라이언트 등록, 모델 설치와 생성용 GPU는 기본 워크플로 화면 기동 검사에 필요하지 않다.

### 2. 렌더러 설치

1.1.0부터 배포 번호의 기준은 `slime-engine/package.json`이다. 갱신하려면 인접한 게임과 엔진 각각에서 Node.js 22로 `npm ci`를 실행하고, 최신 에셋 잠금과 등록 원본을 준비한다. 게임 경로는 `FRONTEND_REPOSITORY_PATH`, 엔진 경로는 `ENGINE_REPOSITORY_PATH`로 변경할 수 있다. 이 저장소에서 다음 명령을 실행한다. 첫 명령은 읽기 전용 검사이고 두 번째 명령은 갱신이 필요한 경우에만 필드·마을과 전투의 버전 갱신, 빌드, 검증과 로컬 설치를 진행한다.

```bash
.venv/bin/python -m workflow.maintenance.sync_renderers
.venv/bin/python -m workflow.maintenance.sync_renderers --apply
```

입력 또는 좌표맵이 바뀌면 임시 작업본에서 엔진 테스트와 패키징을 실행하고, 새 압축 파일을 오프라인 설치한 뒤 두 번들을 검증한다. 1.1.x 범위에서 엔진 버전을 이미 올렸다면 그 번호를 채택한다. 현재 번호가 같으면 패치를 한 번만 올린다. 게임 어댑터 밖의 모듈이나 번역만 변경한 경우 `--apply --rebuild`로 공통 번호를 올린다. 변경이 없으면 빌드를 생략한다. 설치 파일만 누락되면 보관본을 우선 사용하고 보관본이 없을 때만 다시 빌드한다. 두 경로 모두 채택된 버전과 해시가 일치해야 복원한다. 이전 배포로 복귀한 뒤에는 이미 보관된 번호보다 높은 버전을 엔진에 지정한다.

엔진의 패키지와 잠금, 생성 상수, 게임의 `vendor/` 압축 파일·npm 잠금·세 어댑터·`packages/renderer-release.lock.json`, 워크플로의 두 매니페스트를 함께 관리한다. 보관 경로는 엔진의 `releases/<버전>/`과 게임의 `.tmp/renderer-releases/<배포 잠금 SHA-256>/`이다. 장기 보존하려면 두 디렉터리를 같은 시점의 소스와 함께 별도 저장한다.

예외가 발생하면 설치 대상의 기존 내용을 복원한다. 빌드 중 원장이나 소스가 바뀌면 채택 전에 중단한다. 중단 후 입력을 대조하고 다시 실행한다. 강제 종료 또는 과거 버전 복구 시 세 저장소를 해당 시점으로 맞추고 게임에서 `npm ci` 후 이곳에서 `.venv/bin/python -m workflow.renderer_release --source <보관 경로>`를 실행한다. 해당 경로는 두 렌더러 폴더가 있는 게임 보관본이다. 구형 배포본은 원래 매니페스트를 함께 사용한다.

아래 명령은 빌드 없이 패키지·npm 잠금, 엔진 압축 파일, Phaser, 표면, 두 어댑터와 배포 파일 해시를 검사한다. 파일 누락 또는 불일치가 있으면 종료 코드 1을 반환한다.

```bash
.venv/bin/python -m workflow.renderer_release --check-versions ../slime-frontend
```

GUI 빌드 전에는 같은 엔진으로 만든 필드와 전투 번들이 모두 필요하다. 두 채택 매니페스트의 engine_version이 다르면 일괄 설치가 거부된다. 이 경우 아래 설치 명령으로 버전 차이를 해결할 수 없다. 먼저 같은 엔진으로 두 번들을 새 버전으로 빌드해 함께 채택한다.

<details>
<summary>과거 조합 재현용 · 필드 1.0.293 및 전투 1.0.91</summary>

**과거 배포본 빌드** — 최신 게임용 소스와 에셋으로 빌드하면 버전이 같아도 town-renderer.mjs와 battle-renderer.mjs의 해시가 달라질 수 있다. 아래 명령은 두 저장소의 Git 이력에서 검증한 조합을 별도 폴더에 추출한다. 실행 중인 클라이언트나 에셋 저장소의 브랜치와 파일은 유지된다. 얕은 복제에 해당 커밋이 없다면 전체 이력이 있는 복제본이나 아래 배포 디렉터리를 사용한다.

```bash
(
  set -eo pipefail
  . .venv/bin/activate
  mkdir -p .tmp
  build_root=$(mktemp -d "$PWD/.tmp/renderer.XXXXXXXX")
  mkdir "$build_root/slime-frontend" "$build_root/slime-assets"
  git -C ../slime-frontend archive b23e066cde6ffff60156885850768882566ff5d0 | tar -xf - -C "$build_root/slime-frontend"
  git -C ../slime-assets archive e7d9f83ee6fc1cea2235a6c64659b4c86b932b00 | tar -xf - -C "$build_root/slime-assets"
  npm ci --prefix "$build_root/slime-frontend"
  npm --prefix "$build_root/slime-frontend" run build:field-renderer
  npm --prefix "$build_root/slime-frontend" run build:battle-renderer
  echo "$build_root/slime-frontend/.tmp"
)
```

</details>

**준비된 배포본 설치** — `/path/to/bundles`를 `field-renderer/<버전>/`과 `battle-renderer/<버전>/`이 들어 있는 상위 폴더로 바꾼다. 각 폴더에는 manifest.yaml과 명시된 배포 파일이 필요하다.

```bash
SLIME_RENDERER_RELEASE_PATH=/path/to/bundles ./scripts/workflow.sh setup --scope renderer
```

**인접 저장소에서 직접 빌드** — 현재 프론트엔드와 에셋이 채택된 렌더러의 입력과 일치하는 경우에만 사용한다. 매니페스트 불일치가 나오면 배포 입력과 채택된 버전을 다시 확인한다.

```bash
./scripts/workflow.sh setup --scope renderer
```

### 3. GUI 빌드와 에셋 연결

```bash
npm ci --prefix gui
npm run build --prefix gui
./scripts/workflow.sh doctor
```

파일 조회만 할 때는 연결 파일을 생략한다. 비공개 통합 개발에서는 먼저 독립 콘텐츠 편집 서비스와 인증 파일을 준비한다. 게이트웨이를 처음 시작하기 전에 아래 명령으로 `.local/content/connection.yaml`을 만든다. 기존 파일이 있으면 경로와 포트만 대조한다. 인증 파일의 내용은 설정에 넣지 않는다.

```bash
(
  set -eu
  mkdir -p .local/content
  test -s ../.private/content-studio/.local/studio-secret
  test ! -e .local/content/connection.yaml
  cat > .local/content/connection.yaml <<EOF
serviceOrigin: http://127.0.0.1:8791
assetRoot: "$(realpath ../slime-assets)"
gatewayOrigin: http://127.0.0.1:8771
gameServiceOrigin: http://127.0.0.1:18083
gameSecretFile: "$(realpath ../.private/content-studio/.local/studio-secret)"
EOF
)
```

`serviceOrigin`은 에셋 API, `gameServiceOrigin`은 게임 콘텐츠 편집 API다. `assetRoot`는 ledger와 assets가 들어 있는 저장소 루트다. 별도 맵 소비자를 쓰는 경우 [필드 원장 편집과 동기화](#필드-원장-편집과-동기화) 절차도 확인한다.

### 4. 실행과 확인

새 터미널에서 시작할 때는 먼저 `. .venv/bin/activate`를 실행해 프론트엔드 검수 빌드에서 LibYAML 지원 Python을 사용한다. 통합 실행과 개별 실행 중 하나를 선택한다.

```bash
./scripts/workflow.sh start
```

워크스페이스 `slime.sh`는 아래 감시 명령을 gateway와 gui로 각각 실행한다. TUI에서는 `l`로 로그를 확인하고 gui부터 종료한다. 별도 터미널에서는 Ctrl+C로 종료한다.

`start`는 두 포트가 비어 있을 때 게이트웨이와 GUI를 독립 실행한다. GUI 변경 감시가 필요하거나 두 서비스를 각각 운영하려면 통합 시작 대신 별도 터미널에서 실행한다.

```bash
# 터미널 1: 명령 게이트웨이와 작업 서비스
./scripts/workflow.sh gateway --watch

# 터미널 2: 워크플로 GUI
./scripts/workflow.sh gui --watch --external-review

# 터미널 3에서 검수 서비스 실행
./scripts/workflow.sh review --watch
```

작업공간의 `./slime.sh`에서도 `review`를 독립 실행한다. [검수 모니터](http://127.0.0.1:8770/management/frame/review-monitor/)와 [상태 JSON](http://127.0.0.1:8786/management/review-health)에서 진행률·라벨 누락 수·마지막 성공 시각을 확인한다. HTTP 200은 서비스 응답을 뜻하며 게시 성공은 `state=ready`로 확인한다. 실패하면 이전 발행본을 유지하고 입력 변경 또는 60초 후에 재시도한다. 빌드 중 변경은 다음 빌드에 모은다. `--watch` 없이 review를 실행하면 한 번만 빌드한다.

GUI의 `--external-review`는 첫 발행 전에도 기본 메뉴를 제공하며 프런트엔드 소스 감시와 검수 빌드를 생략한다. 기존 통합 빌드 방식과 독립 검수를 동시에 실행하지 않는다. GUI 로그에 Application startup complete가 표시된 뒤 아래 명령으로 최종 HTTP 200을 확인한다.

```bash
curl -fsSL -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8770/
```

에셋 API를 연결했다면 slime-assets의 `dev start`가 8791 포트에서 수신을 시작한 뒤 다른 터미널에서 아래 명령을 실행한다. `database-status`도 빈 JSON 객체를 담은 파일이 필요하다. 최초 동기화가 끝나면 generation과 snapshotGeneration이 같고 pending은 false, consumerDelivery.state는 waiting이다.

```bash
mkdir -p .tmp
payload=$(mktemp "$PWD/.tmp/status.XXXXXXXX")
printf '{}\n' > "$payload"
./scripts/workflow.sh command map-assets database-status --payload-file "$payload"
```

워크플로 주소는 [http://127.0.0.1:8770/](http://127.0.0.1:8770/)이며 게이트웨이는 기본적으로 `127.0.0.1:8771`을 사용한다. 게이트웨이를 먼저 실행하고 `curl -fsS http://127.0.0.1:8771/management/health`로 응답을 확인한다. GUI 없이도 게이트웨이를 통해 통합 CLI를 사용할 수 있다. `gui --help`, `gateway --help`, `test --help`, 검사 목록과 `help <서비스> [명령]`은 관리 가상환경을 설치하기 전에도 확인할 수 있다. 설치 전 서비스 도움말에서 음악 기본값과 표정 프리셋 목록은 생략되며, 관리 환경을 준비한 뒤 다시 확인할 수 있다.

```bash
./scripts/workflow.sh command kimodo history
./scripts/workflow.sh gateway --help
./scripts/workflow.sh gui --help
```

GUI와 CLI는 공용 명령 게이트웨이, 작업 서비스, GPU 대기열과 이력을 공유한다. GUI를 종료해도 독립 작업과 기록은 유지된다. 접수 중 연결이 끊기면 중복 요청 전에 이력을 확인한다. 포트·환경 변수·변경 감시·로그와 명령별 사용법은 [워크플로 클라이언트 가이드](docs/management-clients.md)를 따른다. GUI 기본 실행에는 인접 `slime-frontend`와 npm 환경이 필요할 수 있다. 렌더러를 새로 준비할 때는 프론트엔드 저장소에서 잠금 파일 기준 `npm ci`를 먼저 실행한다.

[정적 빌보드 그림자 검수 개선안](docs/billboard-shadow-review-r27.1.md)에서 접지점 측정과 저장 전후 회귀 기준을 검토한다.

공통 구성과 책임, GPU 인계 및 미완료 기능의 구현·검증 기준은 [워크플로 실행 아키텍처](docs/workflow-execution-architecture.md)를 참고한다.

전체 명령은 저장소 루트에서 `./scripts/workflow.sh --help`로 확인한다. `scripts/` 안에서는 `./workflow.sh start`로 시작한다.

## 개인 스킬 등록과 연결 검사

Codex, Hermes, Antigravity의 개인 스킬을 관리할 때만 Python 3.10 이상, PyYAML이 필요하다. 게이트웨이와 GUI를 시작하지 않고 실행할 수 있다.

```bash
./scripts/workflow.sh skills                 # 읽기 전용 검사. skills check와 동일
./scripts/workflow.sh skills check --target codex --skill hermes-instruct
./scripts/workflow.sh skills setup           # 누락된 외부 경로와 링크 등록
./scripts/workflow.sh skills setup --target codex
```

세 도구의 스킬은 이 저장소의 [skills/](skills/)에서 직접 편집한다. Codex에 새 스킬을 추가한 경우에만 스킬별 링크를 만든다. Hermes와 Antigravity는 폴더 단위로 등록하므로 경로를 추가할 때 `--target hermes` 또는 `--target antigravity`를 사용하고 `--skill`은 생략한다.

종료 코드는 정상 0, 누락·충돌 1, 입력·처리 오류 2다. 기존 파일이나 잘못된 링크는 자동으로 교체하지 않는다. 공통·전용 폴더 선택과 복구 절차는 [스킬 관리 안내](skills/README.md)를 참고한다.

## 화면과 명령 구조

GUI는 작업과 검수 화면을 제공한다. 게이트웨이가 작업 요청을 처리하고 CLI와 MCP는 각 클라이언트에서 명령을 전달한다. `/management/`는 기존 호환 URL이다. 소스 위치와 공통 모듈은 [도메인 구조](workflow/README.md)를 따른다.

워크플로 GUI 소스는 [gui/](gui)에 있다. [app.jsx](gui/app.jsx)가 헤르메스 대화와 생성기·검수 화면의 진입점이다. `gui/dist/`는 Git에서 관리하지 않는 빌드 산출물이다. GUI 소스를 수정한 뒤에는 `npm run build --prefix gui`로 번들을 갱신한다. `./scripts/workflow.sh gui --watch`는 시작할 때 자동으로 빌드한다.

## 주요 기능

- **관리 환경**은 [환경 진단과 선택 준비](#환경-진단과-선택-준비)에서 시작한다. Hermes 작업은 [접수와 복구](docs/management-clients.md#hermes-작업-검토와-접수-복구), [이력과 GPU 대기열](generators/hermes_agent/README.md#작업-이력과-gpu-대기열)에서 확인한다.
- **제작 산출물**은 [검증·등록과 셀 애니메이션](docs/asset-artifacts.md)을 따른다. 골격 간 모션 전달은 [위치 기반 리타깃 설계안](docs/position-based-retargeting.md)에서 다룬다.
- **이미지** 생성은 MiniMax H3를 사용한다.
- **캐릭터 스토리 삽화**는 [미등록 장면 재검수](docs/story-editor/illustration-main.md#미등록-장면-재검수), [제작 순서와 채택](docs/story-illustration-rules.md), [이미지 검수](docs/story-image-review.md), [편집기에서 화면 확인](docs/tools/story-editor/README.md#에피소드-검수) 순으로 찾아본다.
- **모션**: [Kimodo 사용 설명](generators/kimodo/README.md)은 텍스트 모션 생성과 SOMA 렌더·포즈 출력을 설명한다. [리그·포즈 제작과 검수](docs/character-animation.md)에서 프레임 보정·시트 검증, 모션 재사용 기준과 리타깃 설계안을 확인한다. 외형 생성은 [이미지젠 사용 정책](docs/imagegen-usage-policy.md)을 따른다.
- **음악·효과음·영상**: `generators/`의 해당 생성기별 README와 워크플로 화면에서 준비 및 실행 조건을 확인한다.
- **검수·편집**: [공통 검수 절차](docs/tools/asset-review.md)와 [워크플로 소스 구조](workflow/README.md)를 참고한다. 맵·타일은 에셋 저장소의 등록 원본을 검증해 직접 읽는다.
- **작가 AI·프롬프트 번역**: [작가 AI 실행 안내](docs/writer-agent.md)와 [워크플로 클라이언트 가이드](docs/management-clients.md)를 참고한다. 번역 결과는 의미와 수치를 검토한다.

## 필드 원장 편집과 동기화

야외·도시의 DB 편집은 `SLIME_CONTENT_STORAGE=database`, `SLIME_ASSETS_ROOT`, `SLIME_CONTENT_SERVICE_ORIGIN`을 설정하고 해당 에셋 저장소의 맵별 원장을 발행하는 API에 연결한다. 토큰 인증을 사용하는 경우 `SLIME_CONTENT_SERVICE_SECRET_FILE`도 지정한다. 공개 에셋만 사용하는 환경의 파일 조회에는 DB 연결이 필요 없다.

게임 실행 데이터 검사는 인접한 `slime-server`에서 `.venv/bin/python -m app.content_release`를 실행한다. 먼저 서버 루트에서 `python3 -m venv .venv`와 `.venv/bin/python -m pip install -r requirements.txt`로 서버용 엔진을 준비한다. 워크플로는 공개 배포본을 검증하고 편집 DB를 변경하지 않는다. 기존 비공개 설계 문서 검사는 해당 저장소가 있을 때 별도로 실행한다.

맵 조회와 편집은 등록부와 소비자의 맵 잠금 목록을 대조한다. 별도 소비자 저장소를 사용하는 환경에서는 `SLIME_MAP_CONSUMER_LOCK`에 해당 소비자의 `map-data.lock.yaml` 절대 경로를 지정한다. 파일은 기존 `schema_version: 1`, `repository: slime-assets`, `files`의 경로·SHA-256 계약을 따라야 하며 실제 에셋 원본 및 등록부와 일치해야 한다. 설정하지 않으면 공식 개발 환경의 인접 `slime-server/map-data.lock.yaml`을 사용한다. 경로가 잘못됐거나 잠금이 없으면 검증을 생략하지 않고 실패한다.

새 공개 소비자의 최초 잠금은 워크플로 루트에서 아래처럼 생성한다. 기존 파일은 덮어쓰지 않으며, 이후 변경은 소비자의 원장 발행·잠금 갱신 절차로 관리한다.

```bash
mkdir -p .local/map-consumer
.venv/bin/python -m workflow.maintenance.create_map_consumer_lock --asset-root ../slime-assets --output "$PWD/.local/map-consumer/map-data.lock.yaml"
export SLIME_MAP_CONSUMER_LOCK="$PWD/.local/map-consumer/map-data.lock.yaml"
```

1. `map-edit-load` 또는 `city-edit-load`로 읽고 같은 세대의 초안을 미리 검증한다. 편집기는 DB 문서, 발행된 맵 원장, 실행 파일, 등록부와 서버 잠금을 대조한다.
2. 미리보기 토큰과 동일한 초안을 `map-edit-save` 또는 `city-edit-save`에 전달한다. DB 접수 후 원장 발행과 실행 파일 반영이 확인되어야 저장 완료가 반환된다. 조우는 야외 ID별 원장을 공용 조우 문서에 합친다. 등록되지 않은 보존 전장은 실행 파일로 만들지 않는다.
3. 저장 응답을 받지 못하면 같은 변경을 다시 보내기 전에 `database-status`의 세대와 `tableLedger`를 확인한다. DB 접수 후 실행 파일만 미반영된 경우 변경 범위를 검토한 뒤 `database-sync`로 동기화한다. 원장 해시나 세대가 다르면 먼저 두 변경을 대조한다.

공용 표시 속성 변경 시 에셋 등록부, 서버의 `map-data.lock.yaml`, 인접 프런트엔드에서 해당 속성을 채택한 `sprite-assets.lock.yaml`을 함께 갱신한다. 프런트엔드 저장소의 `bash ../slime-workflow/gui/game-review/scripts/build_ui_review.sh`로 소비자 잠금과 검수 번들을 확인할 수 있다.

## 헤르메스 작업 공간

헤르메스가 여러 저장소가 있는 작업 공간을 사용하도록 하려면 `slime-workflow` 루트에 `.env` 파일을 만들고 다음 줄을 작성한다.

```dotenv
SLIME_HERMES_WORKSPACE=~/ws_slime
```

`.env`는 Git에서 무시하는 로컬 설정이다. 파일이나 작업 공간 값이 없으면 헤르메스는 `slime-workflow` 루트를 사용한다. 기본 설치와 로컬 모델에는 OpenAI 키가 필요 없다. 외부 대화 모델을 선택할 때만 공식 프로필의 `~/.hermes/.env`에 `OPENAI_API_KEY`를 설정한다. legacy 모드에서만 저장소 루트의 `.env`를 사용한다. 키 파일은 본인 소유의 일반 파일로 권한을 `600`으로 제한한다. 직접 수정의 범위와 동작은 [헤르메스 안내](generators/hermes_agent/README.md)를 참고한다.

Git으로 관리하는 설정 예시는 [.env.local.example](.env.local.example)이다. 새 환경에서는 `cp .env.local.example .env`로 시작하고 `chmod 600 .env`를 실행한다. 기존 `.env`는 덮어쓰지 말고 필요한 값만 확인한다. `.env`와 이전 방식의 `.open-api-key`는 개인 로컬 파일이며 커밋하지 않는다.

## 환경 진단과 선택 준비

### 관리 명령과 호환성

`./scripts/workflow.sh --help`에서 명령을 찾고 하위 명령의 도움말로 대상 환경과 변경 범위를 확인한다. GUI와 CLI는 공용 게이트웨이와 서비스의 작업 ID·기록을 공유한다. 다른 저장소의 준비·배포 절차는 각 저장소의 실행기가 관리한다.

- **설치 전** — `doctor`로 현재 상태를 조회하고 `setup --scope <범위> --plan`으로 준비 대상을 확인한다. 설치·빌드·모델 다운로드는 필요한 범위를 명시해 실행한다. 생성기별로 충돌하는 GPU 의존성은 분리한다.
- **공유 환경 변경 전** — 활성 예약과 실행 중인 작업, 대기열 밖에서 시작한 프로세스를 확인한다. 포트가 점유돼 있으면 기존 서비스와 작업을 확인한 뒤 시작 방법을 선택한다. GUI와 게이트웨이는 독립적으로 운영한다.
- **명령 변경 시** — 기존 래퍼의 호출자와 CI를 확인하고 인자 전달, 종료 코드, 로그 위치와 종료 신호 처리를 검증한다. 대체 경로와 호환성이 확인된 뒤 이전 명령을 정리한다. 도움말 검사, 실제 설치, 모델 실행, 선택 회귀와 전체 회귀의 결과는 구분해 기록한다.

### 진단 범위와 실행 예시

새 공용 진입점은 기존 실행기와 회귀 실행기를 재사용한다. 진단은 Python 실행 파일·일부 핵심 패키지의 발견 여부, 설정된 로컬 포트 접속 여부와 기존 AMD GPU 상태 조회 결과를 표시하며 패키지 전체 동작·모델 해시·GPU 호환성을 보증하지 않는다. 점유된 관리 포트는 로컬 상태 응답의 역할과 PID를 자체 보고값으로 표시할 수 있으며 실제 소유권 증명은 아니다. GPU 정보를 읽을 수 없으면 유휴 대신 확인 불가로 표시한다. 시스템 RAM의 총량·사용 가능량과 스왑 사용량도 별도로 관측하며 실행 가능 여부를 보장하지 않는다. Python 경로 설정의 실행문은 실행하지 않으며, 실행문 때문에 누락 여부를 확정할 수 없으면 확인 불가로 표시한다. Kimodo는 전용 실행환경 및 경로 설정 대상의 존재를 별도로 확인한다. 이미지 작업자는 관리 Python 경로 설정과 별개인 고정 `.venv`의 핵심 패키지 발견 여부를 표시한다. `--dependencies`는 격리 Python에서 pip 검사기를 사용해 이미지·Kimodo·공용 ROCm·Demucs·효과음 환경의 설치 메타데이터를 확인하며, site 실행문·읽지 못한 설정·누락 경로가 있으면 결과를 확인 불가로 표시한다. 자체 pip가 없는 환경은 관리 환경의 pip 검사기를 재사용하되 관리 패키지를 대상에 섞지 않는다. Hermes 소스는 고정 리비전·변경 여부를 확인하고 모델은 이전 해시 검증 마커와 파일 속성만 확인한다. 작가 서버 파일은 존재만 확인하며 전체 해시와 GPU 구동은 별도다. `--inventory`는 기존 모델 인벤토리를 재사용해 서비스별 파일 수와 용량을 읽으며, 파일 존재는 다운로드 완료나 해시 검증을 뜻하지 않는다.

```bash
./scripts/workflow.sh doctor
./scripts/workflow.sh doctor --inventory          # 등록 모델의 파일 수·용량 조회
./scripts/workflow.sh doctor --dependencies       # 생성기별 설치 패키지 의존성 검사
./scripts/workflow.sh start                      # 빈 포트에서 게이트웨이·GUI 독립 실행
./scripts/workflow.sh setup --scope writer-runtime --plan # 설치 없이 변경 대상·다운로드 확인
./scripts/workflow.sh setup --scope management  # 관리 Python·FastAPI 서버 의존성 준비
./scripts/workflow.sh setup --scope renderer    # 인접 프론트엔드 렌더러 빌드·설치
./scripts/workflow.sh setup --scope image       # 이미지 처리 ROCm 런타임 준비
./scripts/workflow.sh setup --scope shared-rocm  # MiniMax·DWPose 공용 ROCm 환경 준비
./scripts/workflow.sh setup --scope sfx-runtime      # 효과음 전용 ROCm 환경만 준비
./scripts/workflow.sh setup --scope kimodo-runtime   # 빈 Kimodo 전용 ROCm 환경 준비
./scripts/workflow.sh setup --scope demucs-runtime # MiniMax 공용 .venv에서 MR 분리 환경과 모델 준비
./scripts/workflow.sh setup --scope writer-runtime  # 작가·Hermes 공용 ROCm 서버와 작가 모델
./scripts/workflow.sh setup --scope hermes-runtime  # Hermes 고정 소스와 의존성
./scripts/workflow.sh setup --scope hermes-mcp      # 게이트웨이의 Agent Hub와 Codex MCP용 환경
./scripts/workflow.sh model list                  # 등록 서비스별 상태·준비 명령 확인
./scripts/workflow.sh model status hermes-model   # 기존 게이트웨이로 상태 조회
./scripts/workflow.sh model prepare hermes-model  # 기존 준비 명령 접수
./scripts/workflow.sh model prepare dwpose        # DWPose 포즈 모델만 준비
./scripts/workflow.sh help hermes-model          # 서비스별 상세 도움말
./scripts/workflow.sh test --list-all            # 등록된 전체 관리 회귀 모듈 확인
./scripts/workflow.sh test --list-group hermes   # 실행 전 모듈 확인
./scripts/workflow.sh test --group hermes        # 등록된 Hermes 관련 회귀만 실행
./scripts/workflow.sh test --group management
./scripts/workflow.sh test --group gpu
```

관리 검사 영역에는 실행기·게이트웨이·단일 포트 외에도 실행 설정, 기존 게이트웨이 인계, GUI·게이트웨이 변경 감시와 시작 검사가 포함된다. `--list-group management`로 실행 전 목록을 확인한다. 영역은 등록된 일부 검사이며 전체 저장소 검사나 실제 GPU·브라우저 검증을 뜻하지 않는다. `--all`은 `--list-all`에 나온 등록 모듈 전체를 뜻하며 Python 모듈과 Node 스크립트의 수집 범위 및 별도 검사는 [검사 안내](workflow/README.md#변경-범위에-맞춘-워크플로-회귀-검사)에서 확인한다.

`model list`의 `retired`는 사용이 중단된 서비스를 나타낸다. 해당 서비스는 상태·기존 기록 조회를 유지하지만 모델 준비는 제공하지 않는다. 등록된 다른 준비 명령도 실제 사용 가능 여부는 각 서비스 상태에서 확인한다.

`start`는 게이트웨이와 GUI를 독립 세션으로 시작하고 HTTP 응답 및 각 로그 경로를 표시한다. 두 포트 중 하나라도 이미 점유되어 있으면 기존 프로세스를 종료하지 않고 시작을 거부한다. 기동 시 생성한 각 식별값과 서비스 역할을 응답에서 대조하므로 다른 프로세스의 응답을 성공으로 간주하지 않는다. 부분 시작이나 응답 시간 초과 시 이미 시작된 프로세스는 자동 종료하지 않으므로 표시된 로그와 상태를 확인한다. GUI HTTP 응답은 화면 전체 기능 검증을 의미하지 않는다.

공유 `.venv`를 변경하는 설치는 공용 GPU 작업 예약이 남아 있으면 시작을 거절하고, 설치 중에는 별도 예약으로 대기 작업의 시작을 막는다. 대기 작업 취소와 우선순위 변경은 계속 가능하다. 설치 프로세스가 비정상 종료되면 자식 설치 프로세스가 남아 있을 수 있으므로 예약을 자동 삭제하지 않는다. `doctor`에서 예약을 확인하고 호스트의 프로세스·자식 상태를 조사해야 한다. 대기열 밖 작업이나 다른 경로를 통한 수동 설치는 이 보호 범위 밖이다.

설치 중단 후 복구할 때는 출력된 로그와 `.tmp/management-launcher-logs/`의 해당 실행 로그를 먼저 확인한다. `workflow.sh doctor`의 `gpu_reservations`에서 `management-setup` 예약 파일명과 PID를 확인하고 `.tmp/gpu-queue/active/`의 해당 기록을 대조한다. `not_seen_check_host`는 자식 설치 프로세스까지 종료됐다는 뜻이 아니다. 호스트의 설치·빌드 프로세스와 GPU 작업을 확인하고, 모두 종료된 것이 확실할 때만 `.tmp/gpu-queue/execution.lock`에 배타 잠금을 잡은 상태에서 해당 예약 기록을 별도 보존해 해제한다. 다른 예약은 건드리지 않는다. 확인이 불가능하면 예약을 유지한다. 이후 `doctor`와 `setup --scope <범위> --plan`으로 상태를 다시 확인하고 오류 원인을 해결한 뒤 재시도한다. Kimodo 등 기존 전용 환경을 거부하는 범위는 남은 디렉터리를 검토·별도 보존해야 새로 준비할 수 있다.

`management` 준비는 모델·GPU 런타임이나 프론트엔드를 설치하지 않는다. GUI 전체와 개별 생성기의 사용 가능 여부는 따로 확인해야 한다. 인자 없는 `workflow.sh setup`은 이전처럼 이미지 환경·관리 환경·렌더러를 함께 준비한다. `image`는 Linux x86_64 Python 3.14, gfx1151과 ROCm 등 기존 제한을 적용하며 이미지 처리 패키지의 import를 확인한다. 모델 명령은 기존 서비스의 `prepare` 또는 `download-model`을 호출하며 서비스에 따라 준비 범위가 다르다. 목록은 등록된 명령을 표시할 뿐 실제 사용 가능성을 보장하지 않는다. `prepare: null`을 확인하고, 다른 서비스의 중단·제한과 모델 상태·실행 환경 준비는 해당 안내에서 확인한다. Hermes 실행에는 별도의 모델과 작가 AI ROCm 서버 준비도 필요하다. 생성기별 모델 준비는 기존 모델 관리·해당 사용 안내를 따른다. `gui`와 `gateway`는 통합 진입점의 하위 명령이며 서비스 수명은 유지된다. `--module`과 명시적 `--all`도 기존 검사 실행기에 전달된다.

## Docker 전체 회귀

저장소 루트에서 `./scripts/workflow.sh test --all`을 실행하면 전체 회귀 작업을 접수하고 JSON으로 `run_id`와 `report_path`를 즉시 반환한다. Docker 이미지 준비와 테스트는 호출 터미널과 독립적으로 실행된다. 첫 이미지 준비에는 Docker 데몬과 패키지 레지스트리 연결이 필요하다.

`./scripts/workflow.sh test result <run_id>`로 상태를 확인한다. `queued`와 `running`은 진행 중, `passed`와 `failed`는 테스트 완료, `error`는 실행 또는 집계 오류다. 완료된 작업을 조회하면 테스트 종료 코드를 반환한다. 실행별 `.tmp/test/docker-audit/<run_id>/`에 최종 보고서와 Docker 로그를 보존하고, 테스트가 집계되면 `artifacts/`에 JUnit, 상세 로그, 요약과 종료 코드를 남긴다.

전체 검사는 등록된 테스트를 아래 환경에 나누어 한 번씩 실행한다. 호스트에는 워크플로 `.venv`와 사용자 네임스페이스를 생성할 수 있는 Bubblewrap(`bwrap`)이 필요하다. Docker는 일반 사용자 UID로 실행한다.

| 보고서 그룹 | 실행 환경 |
|---|---|
| `host-hermes` | 호스트에서 실제 Bubblewrap 클라이언트와 네트워크 격리, 설치한 공식·독립 Hermes 런타임을 검증한다. |
| `base` | 외부 네트워크가 차단된 컨테이너에서 고정 렌더러를 검증하고 GUI를 빌드한 뒤 기본 검사를 실행한다. |
| `maps`, `render`, `mcp`, `story` | 컨테이너에서 맵 원본, 렌더링·원본 대조, MCP 전송, 작가 복구 모듈을 각각 별도 Python 프로세스로 실행한다. |
| `asset-http`, `asset-ledger` | 같은 컨테이너에 임시 PostgreSQL을 생성하고 에셋 저장소의 HTTP·원장 검사를 통해 워크플로 테스트를 호출한다. |

추가 검사 환경이 준비된 경우 아래 변수를 `./scripts/workflow.sh test --all` 앞에 지정한다. 실행 목록은 호스트와 컨테이너가 공유하며, 각 검사는 한 번만 실행한다. 환경이 없는 검사는 기존 건너뜀 판정을 유지한다.

- `H3_ROCM_TEST=1`은 호스트의 ROCm 지원 PyTorch와 실제 GPU로 MiniMax 수치 검사를 실행한다. 컨테이너에는 GPU 장치를 연결하지 않는다.
- `SLIME_AUDIT_WORKSPACE=1`은 본편 원고와 독립 Hermes 설치본이 필요한 모듈을 호스트로 옮긴다. 두 옵션의 결과는 `host-hermes`에 합산한다.
- `ASSET_TEST_LEGACY_BACKEND_ROOT`에 신뢰할 수 있는 기존 콘텐츠 API의 루트 절대 경로를 지정하면 `asset-legacy` 그룹을 추가한다. 하위 `app/content_internal_api.py`가 필요하다. 컨테이너가 `app`만 읽기 전용으로 연결하고 격리된 DB에서 웨이포인트 등록과 교체를 검증한다.

호스트의 사용 가능 CPU가 6개 이상이고 가용 메모리가 8GiB 이상이면 호스트 검사와 Docker 검사를 동시에 실행한다. 컨테이너 안에서는 GUI 빌드와 수집을 마친 뒤 기본 검사와 별도 모듈을 병렬 실행한다. 컨테이너의 기본 검사와 별도 모듈이 모두 종료되면 선택한 DB 검사 그룹을 순서대로 실행한다. 자원이 부족하거나 직렬 실행과 비교하려면 `SLIME_AUDIT_SERIAL=1 ./scripts/workflow.sh test --all`을 사용한다.

컨테이너는 `slime-workflow`, `slime-assets`, `slime-frontend`, `slime-server`의 Git 추적 파일과 무시되지 않은 신규 파일을 복사해 사용한다. 비공개 문서 검사는 호스트에서 별도로 실행한다. 필드·전투 렌더러 배포본은 manifest 해시를 확인해 추가한다. 호스트의 모델 캐시와 가상환경은 복사하지 않는다. DB는 컨테이너 내부 루프백에만 열고 검사 후 폐기한다.

전체 소요 시간은 `report.json`의 `elapsed_seconds`에서 확인한다. `artifacts/stages.json`에는 접수 후 단계별 시작 시점과 경과 시간(초)을 기록한다. `container`에는 하위 단계가 포함되고 호스트와 실행 시간이 겹칠 수 있다. `artifacts/cases.csv`와 `artifacts/modules.csv`는 실행 시간 내림차순이다. 개별 시간은 unittest의 테스트별 준비와 정리를 포함하고 모듈·클래스 공통 준비와 Docker 준비는 제외한다. 모듈별 합계를 전체 경과 시간으로 사용하지 않는다.

`artifacts/inventory.json`에 등록 목록을, `artifacts/<그룹>/executed.json`에 실제 실행 목록을 저장한다. 누락·중복이나 집계 불일치는 오류로 처리하며 건너뛴 테스트가 있어도 성공으로 판정하지 않는다. API 준비 실패는 해당 그룹의 `fixture.log`와 실행별 `runner.log`에서 확인한다. 선별 검사는 기존 `test --module`과 `test --group`을 사용한다.

## 저장소 구성과 에셋 소유권

[에셋 제작과 산출물 검증](docs/asset-artifacts.md)에서 생성 후보의 검수·등록, 셀 애니메이션과 공개 팩 설계 범위를 확인한다.

| 경로 | 용도 |
| --- | --- |
| `generators/` | 생성기별 구현·설정·사용 설명·변경 기록 |
| `gui/`, `gateway/`, `cli/`, `mcp/` | 워크플로 화면, HTTP 게이트웨이, 명령행 및 MCP 인터페이스 |
| `workflow/` | 도메인 간 공용 코드, 서비스 및 통합 테스트 |
| `scripts/` | 관리 환경 준비 및 서버 실행 |
| `docs/` | 작업 절차, 운영 기준과 검증 기록 |
| `prompts/` | 사용자 지시로 이전한 제작 프롬프트 |
| `baseline/` | 승인된 제작 기준 자료와 출처 |
| `.model/` | 로컬 모델과 캐시 |
| `.tmp/`, `.local/` | 로컬 후보·작업 기록 및 실행 데이터 |

채택된 에셋과 런타임 맵의 관리 원본은 인접 `slime-assets` 저장소다. 캐릭터는 `assets/characters/`, 몬스터는 `assets/sprites/`, 건물은 `assets/buildings/`, 빌보드는 `assets/billboards/`, 지형 타일은 `assets/tiles/terrain/`, 맵은 `assets/maps/`에서 관리한다. 등록부의 ID·버전·출처·해시를 보존하고 소비자 잠금 목록을 함께 갱신한다. 생성 후보·모델·로그는 에셋 등록부에 넣지 않는다.

빌보드 등록, 공용 표시 속성 또는 맵 배치를 변경한 경우 인접 저장소의 `slime-assets/assets/billboards/README.md`에 따라 카탈로그를 동기화하고 검증한다. 생성기 구조와 UI 기준은 [생성기 구성 가이드](docs/generator-structure.md), [워크플로 UI 가이드](docs/management-ui.md)를 따른다.

준비 명령은 실행 전에 변경 대상과 다운로드 범위를 출력한다. `--plan`은 로그·예약·설치 없이 계획만 표시한다. 계획은 워크플로 저장소의 남은 공간도 표시하지만 별도 모델·캐시 경로의 공간까지 보장하지 않는다. 예상 다운로드 크기는 패키지와 기존 파일 상태에 따라 달라 확인 불가로 표시하며, 모델 및 GPU 상태를 완전히 검증하는 기능은 아니다. 설치 실패 후에는 출력된 로그와 기존 파일을 확인하고, 불완전한 전용 환경은 자동 삭제하지 않으므로 원인을 해결하거나 별도 보존한 뒤 재시도한다.

## AI 모델 라이선스

생성기를 사용하는 사람은 실행 전에 선택한 기본 모델·체크포인트·LoRA 각각의 모델 ID와 버전을 확인하고, 배포자가 해당 버전에 제공한 라이선스를 직접 확인하고 준수해야 한다. 내려받기·추론·수정·가중치 재배포 중 자신의 용도에 해당하는 조건을 확인한다. 외부 API로 생성하는 경우에는 제공자의 서비스 약관도 확인한다. 생성물을 게임에 포함하거나 배포할 때는 생성물에 적용되는 조건과 필수 고지를 별도로 확인한다.

확인할 때는 생성기 설정에서 실제 로드하는 모델 ID와 리비전을 찾아 원 배포처의 해당 버전 모델 카드·라이선스 원문과 대조한다. 생성물을 에셋으로 등록할 때는 사용한 모델·LoRA 버전, 확인한 약관 링크, 생성물에 필요한 저작자 표시를 출처 기록에 남긴다. 게임 코드와 에셋의 비영리 이용허락만으로 모델의 사용·재배포 권한을 판단할 수 없다.


### 건물 등록과 이미지 일괄 변경

에셋 서비스와 워크플로를 함께 갱신한다. 워크플로는 카탈로그를 읽은 프로세스가 돌려준 매니페스트 SHA-256과 조회 전후의 원장 세대가 일치할 때만 결과를 캐시에 넣는다. 조회 중 세대가 바뀌면 다음 동기화에서 다시 읽는다.

건물 등록이 DB 커밋 전에 명시적으로 거절되면 이번 요청에서 만든 PNG의 파일 식별자와 내용을 확인해 그대로인 경우에만 제거한다. 같은 ID로 재시도할 수 있다. 기존 파일이나 외부에서 수정·교체한 파일은 보존한다. 이미지 등록 후 건물 속성 저장을 확인하지 못한 경우에는 같은 요청 ID와 이미지로 재시도한다.

에셋 서비스 연결과 소비자 저장소를 확인한 뒤 워크플로 저장소에서 일괄 변경을 실행한다.

```bash
.venv/bin/python -m workflow.maintenance.resize_map_sprite_sources --asset-root ../slime-assets --frontend-root ../slime-frontend
```

도구는 공용 등록 원장과 현재 PNG의 SHA-256을 비교하고 변경 대상과 연결된 스프라이트·맵 잠금을 검사한다. 폐기한 항목은 건너뛴다. 불변 이미지의 크기를 바꿔야 하면 출력된 경로를 확인해 별도 버전으로 등록한다. 그 외 이미지와 잠금은 함께 교체하고 변경 행을 한 번에 전달한다. 쓰기 실패나 커밋 전 거절 시 이번 작업이 쓴 파일만 복원한다. 외부 변경 때문에 복원할 수 없는 경로는 오류에 표시한다. 커밋 여부가 불명확하거나 발행이 지연되면 파일과 전달 기록을 유지한다.

### 등록 변경 중 연결이 끊긴 경우

등록을 바꾸는 편집과 동기화는 에셋 저장소의 `.local/content-ledger/registration.lock`을 공유한다. 편집기는 원본·실행 파일·소비자 잠금을 교체하기 전에 대기 요청부터 처리한다. 연결 장애가 계속되면 새 편집은 파일을 쓰기 전에 중단된다. 등록 요청을 보내기 전에 변경 전후 행과 원장 해시를 `.local/content-ledger/registration-pending.json`에 기록한다.

서비스 연결을 복구하고 `database-status`로 원장 발행 오류를 확인한 뒤 `database-sync`를 실행한다. 다음 동기화 주기나 편집 시작 시에도 같은 검사를 수행한다.

- 대상 경로와 관리 ID·버전이 모두 변경 후 상태이면 재전송 없이 전달 기록을 정리한다.
- 모두 변경 전 상태이고 다른 작업으로 원장만 바뀌었으면 최신 매니페스트 해시를 기록한 뒤 해당 변경만 다시 보낸다. 비교 중 세대가 바뀌면 다음 동기화까지 기다린다.
- 일부만 반영됐거나 다른 내용으로 바뀌었으면 편집을 중단한다. 표시된 경로의 DB 행과 원장, 원본, 소비자 잠금을 전달 기록의 `before`·`after`와 대조한다. 충돌한 변경의 채택 여부를 확인하고 대상 전체가 동일한 상태가 된 뒤 다시 동기화한다. 전달 기록을 삭제하거나 잠금만 되돌리지 않는다.
