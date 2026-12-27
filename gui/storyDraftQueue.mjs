import { storyWorkspaceAction } from './storyIds.mjs';
// 같은 장면의 요청은 직렬화한다. 저장 중 입력한 여러 초안은 마지막 검증본만 보낸다.
export function createStoryDraftQueue(sceneWorkspaceKey,initialWorkspaceData,sendWorkspaceCommand,onWorkspaceChange){
  let currentWorkspaceData=initialWorkspaceData;
  let savedSceneSource=initialWorkspaceData.source;
  let pendingSceneSource=null;
  let activeSaveRequest=null;
  let failedSaveRequest=null;
  const notifyEditorState=(saveErrorMessage="")=>onWorkspaceChange({
    ...currentWorkspaceData,savedSceneSource,saving:!!activeSaveRequest,saveErrorMessage,
  });
  async function drainDraftChanges(){
    if(activeSaveRequest||pendingSceneSource===null)return;
    const nextSceneSource=pendingSceneSource;
    pendingSceneSource=null;
    if(nextSceneSource===savedSceneSource&&!failedSaveRequest){notifyEditorState();return;}
    const {baseRevision,editVersion}=currentWorkspaceData;
    activeSaveRequest=failedSaveRequest?.source===nextSceneSource?failedSaveRequest:{
      ...sceneWorkspaceKey,action:storyWorkspaceAction.save,source:nextSceneSource,baseRevision,editVersion,requestId:crypto.randomUUID(),
    };
    notifyEditorState();
    let saveErrorMessage="";
    try{
      const nextWorkspaceData=await sendWorkspaceCommand(activeSaveRequest);
      if(nextWorkspaceData.editVersion!==editVersion+1)throw Error("수정 번호가 변경됐습니다. DEV DB를 다시 불러오세요.");
      currentWorkspaceData=nextWorkspaceData;
      savedSceneSource=nextSceneSource;
      failedSaveRequest=null;
    }catch(currentSaveError){
      failedSaveRequest=activeSaveRequest;
      saveErrorMessage=currentSaveError.message;
    }
    activeSaveRequest=null;
    if(pendingSceneSource!==null&&(!saveErrorMessage||pendingSceneSource!==nextSceneSource)){
      return drainDraftChanges();
    }
    pendingSceneSource=null;
    notifyEditorState(saveErrorMessage);
  }
  return {
    submit(nextSceneSource){pendingSceneSource=nextSceneSource;return drainDraftChanges();},
  };
}
