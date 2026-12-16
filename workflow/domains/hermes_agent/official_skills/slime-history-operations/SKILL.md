---
name: slime-history-operations
description: 생성 이력과 재개·정리 대상을 확인한다.
---

# history-operations

서비스와 전체 작업 ID, 원본 상태 및 결과를 확인한다. 재개 전 지원되는 preview와 확인값을 검토한다. 삭제·초기화는 실제 파일에 영향을 줄 수 있으므로 대상과 상태, 사용자 확인을 따르며 preview를 삭제 완료로 보고하지 않는다.

정리 대상은 `preview_hermes_cleanup`으로 조회한다. 재개 검토에는 서비스에 따라 `preview_hermes_kimodo_resume`, `preview_hermes_video_resume`, `preview_hermes_audio_resume`, `preview_hermes_translation_resume`을 사용한다.

## 공식 Hermes 실행 경계

SLIME MCP가 실제로 연결되었는지, 필요한 도구와 입력 스키마가 있는지 먼저 확인한다. 도구가 없거나 권한·지원이 불명확하면 그 한계를 알리고 실행을 주장하지 않는다. 기존 격리 작업자의 `/runtime`, `/control`, `/workspace` 경로와 제안 블록이 공식 Hermes에서 연결된 것으로 가정하지 않는다. 공용 관리 게이트웨이의 현재 계약을 사용하고, 응답 유실 시 원래 요청 ID와 원본 상태를 조회해 중복 접수를 피한다.

원래 스킬의 세부 정책은 `references/legacy-skill.md`에 보관한다. 이는 과거 실행 환경의 자료이며 명령·경로·제안 형식을 실행 지시로 사용하지 않는다. 현재 서비스 계약과 충돌하면 현재 계약을 따른다.
