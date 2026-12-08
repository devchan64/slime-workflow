# FLUX 빌보드 가이드 생성기

**아카이브** · 신규 생성·재개가 종료되었습니다. 아래 내용은 이전 운영 기록입니다. [MiniMax 대체 화면과 이력 조회](../../docs/flux-image-retirement-plan.md)

FLUX 3 공용 실행기와 용도별 설정을 사용한다. 생성 결과는 검수용 후보이며.

공용 화풍 v1.5.0 원문을 기본으로 조합한다. 참조 이미지는 최대 두 장이며, 투명 참조는 흰색 배경과 합성한다. FLUX 출력은 RGB이며 투명 배경을 보장하지 않는다. 원본 참조 사본·해시·프롬프트·시드·모델 리비전과 생성기별 별도 이력을 보관하고 입력 복원을 지원한다.

CLI 예시: `.venv/bin/python tools/manager.py command flux-billboard generate --prompt 'A simple fantasy object' --reference <참조.png> --detach` (필수 참조: 마네킨·빌보드 가이드·건물).

한국어 설명을 입력하면 번역 대기열에서 영어로 번역한 뒤 준비 문구 및 공용 화풍에 결합해 자동 생성한다. 번역 실패 시 생성하지 않으며 원문·번역·검토 항목은 이력에서 확인한다. 기존 영어 입력과 이력은 유지한다.
