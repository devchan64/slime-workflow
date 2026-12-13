import React from "react";

export default function WriterWorkspaceHelp(){
  return <p>운영자에게 <code>.local/writer-agent/workspace.yaml</code>의 두 경로를 확인해 달라고 요청하세요.
    문서 폴더(<code>document_root</code>)에서 원문을 읽을 수 있어야 하며,
    기존 작업 이력을 열려면 상태 폴더(<code>state_root</code>)가 해당 기록이 있는 위치를 가리켜야 합니다.</p>;
}
