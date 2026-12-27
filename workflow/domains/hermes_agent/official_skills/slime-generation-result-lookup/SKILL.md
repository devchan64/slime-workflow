---
name: slime-generation-result-lookup
description: 생성 작업의 상태, 결과 및 검수 보고서를 조회한다.
---

# generation-result-lookup

“다음 에셋” 조회는 `docs/management-clients.md`의 ‘다음 에셋 선별’을 따른다. 원본 서비스와 전체 작업 ID로 팔레트의 `sourceJob`과 `parentJob`, 베이스라인, 등록 원장을 대조한다. 마커나 임시 폴더만으로 판단하지 않는다. 신규 후보가 없으면 조회 범위와 미확인 건을 보고하고 종료한다.

서비스와 전체 작업 ID를 확인하고 원본 이력·상태·결과와 보고서를 별도로 조회한다. 페이징 snapshot을 유지하고 결과 링크는 확인된 실제 경로만 제시한다. 생성 성공, 파일 존재, 시각 검수와 품질 승인을 혼동하지 않는다.

원본 ID를 찾을 때는 `list_hermes_generator_source_history` 또는 `list_hermes_audio_source_history`의 서비스 범위를 확인한다. MiniMax H3 이미지에는 `read_hermes_image_source_status`, 영상·동작에는 `read_hermes_video_source_status`, 음악·효과음에는 `read_hermes_audio_source_status`를 사용한다. 이미지 비교 보고서는 `slime-report-minimax-h3-image`, 첫 프레임 기반 영상 보고서는 `slime-report-minimax-h3-i2v`의 기준을 따른다.

## 공식 Hermes 실행 경계

SLIME MCP가 실제로 연결되었는지, 필요한 도구와 입력 스키마가 있는지 먼저 확인한다. 도구가 없거나 권한·지원이 불명확하면 그 한계를 알리고 실행을 주장하지 않는다. 기존 격리 작업자의 `/runtime`, `/control`, `/workspace` 경로와 제안 블록이 공식 Hermes에서 연결된 것으로 가정하지 않는다. 공용 워크플로 게이트웨이의 현재 계약을 사용하고, 응답 유실 시 원래 요청 ID와 원본 상태를 조회해 중복 접수를 피한다.

현재 서비스 계약과 충돌하면 현재 계약을 따른다.
