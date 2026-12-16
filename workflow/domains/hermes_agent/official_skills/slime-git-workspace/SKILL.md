---
name: slime-git-workspace
description: 실제 저장소의 Git 상태와 승인된 변경 범위를 확인한다.
---

# git-workspace

## 범위를 지정한 커밋·푸시

1. 대상 저장소에서 `git status --short --branch`, `git rev-parse HEAD`, `git diff --cached --name-status`를 확인한다. 요청 범위는 `git diff --name-status -- <경로>`와 `git ls-files --others --exclude-standard -- <경로>`를 함께 조회해 확정한다. 전역 상태가 크면 브랜치와 범위별 목록만 출력한다. 상위 README처럼 같은 계층에 있는 파일이라도 요청 범위와 무관한 변경은 포함하지 않는다.
2. 대상 산출물의 연결 관계를 현재 파일로 검증한다. 사용자가 지정한 작업과 다른 변경이 같은 경로에 섞였거나 대상 파일이 이미 스테이징되어 있으면 전체 스테이징을 비우거나 덮어쓰지 않는다. 관련 검증을 통과하고 스테이징이 비어 있을 때만 승인된 경로를 `git add -- <경로>`로 추가한다. `git diff --cached --name-status`의 실제 목록·유형이 승인 범위와 일치하고 `git diff --cached --check`가 통과한 뒤 커밋한다. 범위 밖에 이미 스테이징된 파일이 있으면 일반 `git commit`으로 함께 커밋하지 않는다.
3. 푸시는 요청된 경우만 한다. `git ls-remote --exit-code <remote> refs/heads/<branch>`로 대상 원격을 읽고, 보낼 커밋 범위에 승인 밖의 로컬 커밋이 들어가는지 확인한다. 승인한 커밋의 SHA를 고정해 `git push <remote> <commit>:refs/heads/<branch>`로 보낸다. 이 명시적 refspec은 중간에 로컬 HEAD가 움직여도 다른 커밋을 보내지 않는다. 원격이 앞서면 강제 푸시하지 않는다. 푸시 후 같은 원격 ref를 다시 읽어 커밋 반영을 확인하고, 응답이 불확실하면 원격부터 조회해 중복 실행을 피한다.

기존 격리 환경의 `git-workspace.py`와 선택 스냅샷 확인 기능은 공식 런타임에서 사용 가능하다고 가정하지 않는다.

## 공식 Hermes 실행 경계

SLIME MCP가 실제로 연결되었는지, 필요한 도구와 입력 스키마가 있는지 먼저 확인한다. 도구가 없거나 권한·지원이 불명확하면 그 한계를 알리고 실행을 주장하지 않는다. 기존 격리 작업자의 `/runtime`, `/control`, `/workspace` 경로와 제안 블록이 공식 Hermes에서 연결된 것으로 가정하지 않는다. 공용 관리 게이트웨이의 현재 계약을 사용하고, 응답 유실 시 원래 요청 ID와 원본 상태를 조회해 중복 접수를 피한다.

원래 스킬의 세부 정책은 `references/legacy-skill.md`에 보관한다. 이는 과거 실행 환경의 자료이며 명령·경로·제안 형식을 실행 지시로 사용하지 않는다. 현재 서비스 계약과 충돌하면 현재 계약을 따른다.
