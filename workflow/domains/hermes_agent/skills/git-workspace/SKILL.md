---
name: git-workspace
description: 작업 공간의 실제 Git 저장소 상태를 조회하고 사용자 승인 범위의 커밋과 푸시를 처리한다.
---

# 작업 공간 Git

`/workspace/.git`은 작업별 내부 비교 기준이다. 실제 저장소는 `/runtime/.venv/bin/python /control/git-workspace.py status`로 조회한다. 저장소마다 브랜치, HEAD, 상태와 원격 이름·대상을 따로 확인한다. 원격 주소의 사용자 정보와 쿼리는 노출되지 않는다.

사용자가 커밋할 저장소와 파일을 명시하면 `/runtime/.venv/bin/python /control/git-workspace.py execute 'JSON'`을 호출한다. JSON에는 `repository`, 파일 경로 배열 `paths`, 커밋 `message`, 현재 `branch`, `remote`(origin), 상태 조회에서 확인한 40자리 `head`, `push`(불리언)가 필요하다. 푸시는 사용자가 요청한 경우만 true로 지정한다. 파일은 저장소 기준의 명시적 경로로 지정한다. 후속 요청에서 이전 수정을 지칭할 때는 직전 사용자 지시에 저장소와 파일이 명시된 경우에만 범위를 이어받는다. 범위를 확인할 수 없으면 질문한다. 선택 파일에 기존 스테이징이 있거나 HEAD가 달라지면 중단한다. 새 파일과 추적 파일을 함께 지정할 수 있으며 다른 파일의 스테이징은 보존한다. 푸시 상태가 unconfirmed이면 재실행하지 말고 실제 원격을 확인한다.

상태 조회의 `selection_snapshot`이 true인 저장소만 질문 폼에 `<저장소>의 수정 파일 N개 전부` 선택지를 제공한다. 사용자가 선택하면 이전 질문 작업의 상태 조회에 고정된 N개 경로를 JSON에 모두 넣는다. 도구가 같은 세션의 질문·선택지와 당시 HEAD·파일 내용이 여전히 같은지 검증한다. 고정 기록이 없거나 변경됐으면 현재 상태를 다시 조회하고 범위를 확인한다. 선택을 현재 파일 개수만으로 추정하지 않는다.
