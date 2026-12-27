import { storyBattleResult, storyInput, storyStatus, storyTrigger, storyWorkspaceKind, storyWorkspaceAction, storyOp, storyScope } from './storyIds.mjs';

function eventApprovalLabel(view) {
  if (view.op === storyOp.complete) return "장면 종료";
  if (view.trigger === storyTrigger.exit) return "영역 이탈 승인";
  return view.op === storyOp.arrive ? "영역 도착 승인" : "승인 결과 입력";
}

// 수동 버튼과 경로 재생이 같은 [표시명, 이벤트, 선택값?]을 사용한다.
export function inputChoices(view) {
  switch (view.status) {
    case storyStatus.WAIT_CHOICE: return view.options.map(option=>[option.label,storyInput.choice,option.id]);
    case storyStatus.WAIT_INPUT: return [["대사 확인",storyInput.continue]];
    case storyStatus.WAIT_BATTLE: return [
      ["승리", storyInput.battle, storyBattleResult.victory],
      ["패배", storyInput.battle, storyBattleResult.defeat],
      ["도주", storyInput.battle, storyBattleResult.escape],
    ];
    case storyStatus.WAIT_EVENT: return [[eventApprovalLabel(view), storyInput.approved]];
    case storyStatus.WAIT_ANIMATION: return view.children?.map(child=>[child.id+" 완료",storyInput.child,child.id]) ?? [["연출 완료",storyInput.shown]];
    default: return [];
  }
}

// 자동 저장은 대사만 바꾸므로 열어 둔 장면의 마지막 내보내기에서 삽화 연결을 가져온다.
export function previewRevision(key, workspace) {
  const latest = workspace?.revisions?.[0];
  if (key?.kind !== storyWorkspaceKind.preview || latest?.direction !== storyWorkspaceAction.export) return undefined;
  return {sceneId:key.sceneId, revision:latest.revision, contentHash:latest.contentHash};
}

const openingSceneOption = {key:storyScope.opening,label:"오프닝",kind:"원본",sceneId:storyScope.opening};

export function buildStorySceneOptions(sceneCatalog, searchText) {
  const searchWords = searchText.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const sceneOptions = [openingSceneOption,...sceneCatalog.map(({sceneId,title,draft,rehearsal,facts})=>{
    const kind = rehearsal ? "게임 검수본" : draft ? "장면 초안" : "원본";
    const conditions = Object.entries(facts??{}).map(([name,value])=>`${name}=${value}`).join(", ");
    return {key:[sceneId,kind,conditions].filter(Boolean).join(":"),label:[sceneId,title,kind,conditions].filter(Boolean).join(" · "),kind,sceneId,draft,rehearsal,facts};
  })];
  return sceneOptions.filter(option=>searchWords.every(word=>`${option.sceneId} ${option.label} ${option.kind}`.toLowerCase().includes(word)));
}

export async function readStoryPreviewResult(previewResponse) {
  const responseData = await previewResponse.json().catch(()=>{
    throw new Error(`검수 응답을 읽을 수 없습니다 (HTTP ${previewResponse.status}).`);
  });
  if(!previewResponse.ok)throw new Error(responseData?.error||"검수 요청을 처리하지 못했습니다.");
  if(typeof responseData?.source!=="string"||typeof responseData.header?.sceneId!=="string"||
    !Array.isArray(responseData.steps)||typeof responseData.view?.status!=="string"){
    throw new Error("검수 응답에 대본 또는 실행 상태가 없습니다.");
  }
  return responseData;
}

// 명시된 시간이 없을 때만 검수 플레이어와 같은 기본 시간을 표시한다.
export const STORY_PREVIEW_DEFAULT_DURATION_MS = 500;

export function getStoryPreviewTiming(storyCommand) {
  const usesPreviewDefault = storyCommand.durationMs == null;
  const durationMs = storyCommand.durationMs ?? (storyCommand.op===storyOp.say
    ? Math.max(2000,Array.from(storyCommand.text??"").length*90):STORY_PREVIEW_DEFAULT_DURATION_MS);
  return {durationMs, label: `${durationMs} ms${usesPreviewDefault ? " (검수 기본값)" : " (대본 지정)"}`};
}

export function parseStoryPreviewFacts(factsText) {
  const parsedFacts = JSON.parse(factsText);
  if(!parsedFacts || typeof parsedFacts!=="object" || Array.isArray(parsedFacts)) throw new Error("검수 조건은 JSON 객체여야 합니다.");
  return parsedFacts;
}

export function findStorySourceLocation(sourceText, stepId, reportedLine, reportedColumn) {
  const sourceLines=sourceText.split("\n");
  const lineIndex=reportedLine===undefined
    ? sourceLines.findIndex(lineText=>/^\s*(?:-\s*)?id:\s*(.+?)\s*(?:\s+#.*)?$/.exec(lineText)?.[1].replace(/^(['"])(.*)\1$/,"$2")===stepId)
    : reportedLine-1;
  if(lineIndex<0||lineIndex>=sourceLines.length)return null;
  const lineOffset=sourceLines.slice(0,lineIndex).reduce((totalLength,lineText)=>totalLength+lineText.length+1,0);
  const lineLength=sourceLines[lineIndex].length;
  return {start:lineOffset+(reportedColumn===undefined?0:Math.min(lineLength,Math.max(0,reportedColumn-1))),end:lineOffset+lineLength};
}

export function findStoryErrorLocation(errorMessage) {
  const errorPosition=/\bline\s+(\d+)(?:,\s*column\s+(\d+))?/gi;
  const reportedPosition=[...errorMessage.matchAll(errorPosition)].at(-1);
  return reportedPosition ? {line:Number(reportedPosition[1]),column:reportedPosition[2]?Number(reportedPosition[2]):undefined} : null;
}

// 대본의 화자 키는 유지하고 검수용 이름만 변환한다.
export const storySpeakerName = actor => actor === "주인공" ? "가람" : actor;

// 지문에 별도 그림이 없으면 해당 단계의 기본 그림으로 돌아간다.
export function storyPreviewPage(view, index) {
  const turn = view.readingTurns?.[index];
  const picture = turn?.propImage ?? view.propImage;
  const asset = picture?.asset ?? (view.op === storyOp.show ? view.asset : null);
  return {
    asset, alt: picture?.alt ?? asset,
    text: turn ? (turn.speaker === "지문" ? turn.line : storySpeakerName(turn.speaker) + " · " + turn.line)
               : view.text || view.objective || view.asset
  };
}

export function storyNavigationOptions(catalog,scenes,scope,searchText){
  if(scope===storyScope.opening)return [openingSceneOption];
  if(scope===storyScope.all)return buildStorySceneOptions(catalog,searchText);
  if(scope===storyScope.special)return buildStorySceneOptions(catalog,searchText)
    .filter(o=>o.sceneId===storyScope.opening||o.rehearsal||o.draft);
  const options=buildStorySceneOptions(catalog,"");
  const words=searchText.trim().toLowerCase().split(/\s+/);
  return Object.entries(scenes??{}).flatMap(([sceneId,title])=>{
    // 게임 검수본은 같은 장면 ID라도 경로표와 단계 구성이 다를 수 있다.
    const matches=options.filter(o=>o.sceneId===sceneId&&!o.rehearsal);
    const name=title.startsWith(sceneId)?title:sceneId+" "+title;
    if(!matches.length)return [{key:sceneId,sceneId,missing:true,label:name}];
    return matches.map(o=>({...o,label:[name,...o.label.split(" · ").slice(1).filter(part=>!name.endsWith(" "+part))].join(" · ")}));
  }).filter(o=>words.every(word=>o.label.toLowerCase().includes(word)));
}

// 이전 검수본의 초상만 복원 시 갱신한다. 브라우저에 저장한 원문은 그대로 둔다.
export function restoreStoryPortraits(source) {
  return source.replace(/^([ \t]*(?:-[ \t]+)?(?:\{[^{}\n]*?,[ \t]*)?portrait:[ \t]+)(["']?)raon-face-v2\2(?=[ \t]*(?:[,}#]|\r?$))/gm,
    "$1$2raon-face-v1$2");
}

// 오프닝은 경로표 대신 대본의 진입점과 다음 단계 연결을 따른다.
export function openingRows({header,steps}){
  const remaining=new Map(steps.map(step=>[step.id,step]));
  const rows=[];
  let id=header.entry;
  while(remaining.has(id)){
    const step=remaining.get(id);
    remaining.delete(id);
    const pages=Array.from({length:step.readingTurns?.length||1},(_,index)=>{
      const page=storyPreviewPage(step,index);
      if(!step.readingTurns?.length&&!step.text&&!step.objective)page.text="";
      return page;
    });
    rows.push({step,pages});
    id=step.next;
  }
  return rows;
}
