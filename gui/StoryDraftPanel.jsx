import { storyWorkspaceAction } from './storyIds.mjs';
import React from "react";

export default function StoryDraftPanel({workspace,source,busy,timelineDirty,syncing,onRetry,onReload,onSync}){
  if(!workspace)return null;
  const unsavedSceneSource=workspace.savedSceneSource!==source;
  const syncReason=syncing||workspace.saving?"저장과 동기화가 끝나면 다시 시도하세요.":
    timelineDirty?"타임라인 변경을 적용하거나 수정 취소하세요.":
    busy?"검사나 재생이 끝난 뒤 동기화하세요.":
    workspace.saveErrorMessage?"저장 오류를 해결하고 다시 검사해 저장하세요.":
    unsavedSceneSource?"대본을 검사하고 DEV DB에 저장한 뒤 동기화하세요.":"";
  const blockWorkspaceSync=Boolean(syncReason);
  const currentSaveStatus=syncing?"원장 동기화 중":workspace.saving?"DEV DB 저장 중":
    workspace.saveErrorMessage?"저장 실패":unsavedSceneSource?"검사 후 자동 저장":"DEV DB 저장됨";
  return <div>
    <p role="status">{currentSaveStatus} · {workspace.managementId} · 기준 r{workspace.baseRevision} · 수정 {workspace.editVersion}
      {workspace.changed?" · 원장과 다름":" · 원장 기준과 일치"}</p>
    {workspace.saveErrorMessage&&<p role="alert">{workspace.saveErrorMessage} <button disabled={busy||timelineDirty||syncing} onClick={onRetry}>다시 검사하고 저장</button></p>}
    <div className="story-toolbar">
      <button disabled={busy||timelineDirty||syncing||workspace.saving} onClick={onReload}>DEV DB 다시 불러오기</button>
      <button disabled={blockWorkspaceSync} onClick={()=>onSync(storyWorkspaceAction.import)}>Git 원장 가져오기</button>
      <button disabled={blockWorkspaceSync||!workspace.changed} onClick={()=>onSync(storyWorkspaceAction.export)}>원장 리비전 내보내기</button>
    </div>
    {blockWorkspaceSync?<p>{syncReason}</p>:!workspace.changed&&<p>원장과 일치합니다. 변경을 저장하면 검수 후보를 내보낼 수 있습니다.</p>}
    <details><summary>원장 이력 · 최근 {workspace.revisions.length}건</summary>
      <p>검사와 저장이 끝난 뒤 원장 단위로 동기화합니다. 변경이 있을 때만 검수 후보를 내보냅니다. 게임에는 자동으로 반영되지 않습니다.</p>
      <ol>{workspace.revisions.map(item=><li key={item.revision}>r{item.revision} · {item.direction===storyWorkspaceAction.export?"검수 후보":"가져오기"} · {item.author} · {new Date(item.createdAt).toLocaleString()}</li>)}</ol>
    </details>
  </div>;
}
