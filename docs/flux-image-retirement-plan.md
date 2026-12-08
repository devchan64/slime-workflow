# FLUX 이미지 생성기 아카이브

2026-12-08에 남은 FLUX 이미지 생성기 8종을 폐기했다. 이전에 폐기한 마네킨을 포함해 9종의 생성기 화면을 삭제했다. 기존 URL은 서비스별 이력으로 이동하며 작업 ID와 세션을 유지한다. 기존 작업·참조·결과 파일은 보존한다. 공용 이력 주소는 `/management/frame/flux-image-history/?service=flux-image`이며 service에 아래 기존 서비스 ID를 지정한다.

FLUX Klein과 프롬프트 확장 모델의 로컬 설치본, 모델 준비기, 추론·번역 작업자, 전용 생성 입력폼을 삭제했다. 이력 조회와 MiniMax 건물 가이드 API는 계속 제공한다. 별도 보고서 시각 모델은 이미지 생성 모델 삭제 범위에서 제외했다.

## MiniMax H3 대체 경로와 검수 항목

관리 화면의 **이미지 생성** 메뉴에서 용도별 MiniMax H3 생성기를 연다. 아래 페이지는 모두 공용 `minimax-h3-image` 서비스에 접수하며 같은 생성 이력을 조회한다. FLUX 작업 ID는 기존 FLUX 이력에서 찾는다.

| 기존 서비스 | 대체 관리 화면 | 전환 전에 확인할 항목 |
| --- | --- | --- |
| `flux-image` | `/management/frame/minimax-h3-image-generator/` | 같은 제작 지시에서 공용 화풍, 참조 순서, 출력 크기 확인 |
| `flux-character` | `/management/frame/minimax-h3-character-generator/` | FLUX 갤러리의 기준 이미지를 MiniMax에 첨부하는 동선과 전신 비율 확인 |
| `flux-expression` | `/management/frame/minimax-h3-expression-generator/` | 얼굴 참조와 표정 지시를 적용한 뒤 인물 동일성 확인 |
| `flux-prop` | `/management/frame/minimax-h3-prop-generator/` | 소품의 투영 방향과 바닥 접점 확인 |
| `flux-vegetation` | `/management/frame/minimax-h3-vegetation-generator/` | 식생의 실루엣, 지면 접점과 배경 분리 확인 |
| `flux-billboard` | `/management/frame/minimax-h3-billboard-generator/` | 첫 참조 슬롯에 배치 가이드 PNG를 넣고 결과의 점유 범위 확인 |
| `flux-building` | `/management/frame/minimax-h3-building-generator/` | 가이드 선택·적용, 건물 배치와 검수 페이지 전달 확인 |
| `flux-seamless` | `/management/frame/minimax-h3-seamless-generator/` | MiniMax가 생성한 원본을 3×3으로 반복해 좌우·상하 경계 확인. MiniMax의 디코더 실험과 제작 전환 기준은 [네 변 연결성 검수](minimax-h3-seamless-vae-evaluation.md)를 따른다. |

MiniMax 신규 6종은 데스크톱과 좁은 화면에서 입력폼·이력 이동을 확인했다. 공용 모델의 과거 실행 시간 자료도 있다. 신규 6종의 대표 입력별 GPU 출력 품질은 미검증이다. 전환 판단 시 각 용도의 참조, 프롬프트, 시드, 결과 ID와 검수 의견을 함께 기록한다.

## 실행 전 의존성

- **건물 가이드**. MiniMax 건물 입력폼은 목록을 `/management/assistant/flux-defaults/flux-building`에서, 이미지를 `/management/assistant/flux-building-guide/{id}`에서 읽는다. 해당 읽기 경로를 보존하거나 공용 경로로 옮긴 후 목록·미리보기·첫 참조 적용을 검사한다. [MiniMax 건물 입력 구현](../gui/MiniMaxH3ImagePage.jsx)
- **접수 경로**. GUI, CLI, 게이트웨이, 작업 서비스, Hermes 신규·저장 제안, 번역 대기 작업과 재개 경로를 함께 점검한다. 기존 제안의 모델을 자동으로 바꾸면 참조·프롬프트 계약이 달라진다. 기존 제안에는 대체 입력 화면을 안내하고 새 요청으로 검토받는다. [게이트웨이](../workflow/common/management_gateway.py)
- **기존 결과**. 생성기별 이력 인덱스, 작업 ID, 입력·참조 사본, 상태, 로그, 결과 PNG, 심리스 비교 이미지, Hermes 보고서와 대화 링크를 보존한다. 모델 준비 명령과 설치 파일 정리는 과거 기록 조회 및 다른 소비자 의존성을 확인한 뒤 별도 결정한다. [FLUX 운영 문서](flux-image-generators.md)

## 전환 계획 원문과 검증 기준

1. 용도별 MiniMax 결과를 검수하고 대체 가능한 용도와 남은 차이를 기록한다. 미해결 용도는 기존 진입점을 유지한다.
2. 전환할 서비스별로 대기·실행·번역·후속 보고 상태를 조회한다. 신규 접수의 종료 시점을 정하고, 접수된 작업과 보고서의 처리 결과를 확인한다.
3. 게이트웨이와 작업 서비스에서 해당 FLUX의 신규 생성·재개를 차단한다. 관리 메뉴와 기존 URL에 폐기 상태, MiniMax 입력폼, 기존 FLUX 이력 링크를 제공한다. 관련 CLI 도움말과 Hermes 제안 목록을 맞춘다.
4. GUI·CLI·Hermes·직접 서비스 호출에서 신규 작업 ID가 발급되지 않는지 검사한다. 전환 전에 기록한 기존 ID로 입력·로그·결과 다운로드·보고 링크를 다시 열고, MiniMax의 생성 요청 검토와 건물 가이드도 점검한다.
5. 각 서비스의 전환일, 확인한 기존 ID, 검증 결과를 해당 변경 기록에 남긴다. 기존 이력 접근이나 MiniMax 입력이 깨지면 다음 서비스의 전환을 보류하고 해당 라우팅을 복구한다.

## 2026-12-08 후속 폐기

FLUX Klein 접근·로그인 안내, 전용 UI 보조 함수, Hermes의 FLUX 보고서 등록·감시와 검수 스킬 9종을 제거했다. 기존 결과는 공용 이력에서, 저장된 보고서는 원본 상태에 연결된 Hermes 작업에서 조회한다. 공용 스킬은 이 조회 경로를 안내한다.

작업 저장소의 보고서 6건 중 5건은 완료됐고 1건은 취소로 종료되어 재시도 대기 건은 없었다. 원본 PNG와 보고서 기록을 보존했다. MiniMax 이미지·영상은 전용 보고서 감시기를 계속 사용하며 기존 영수증 ID 계산과 SmolVLM 검수 모델은 유지한다.
