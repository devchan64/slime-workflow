import assert from "node:assert/strict";
import test from "node:test";
import {inputChoices,previewRevision,storySpeakerName,openingRows,restoreStoryPortraits,storyNavigationOptions,storyPreviewPage,buildStorySceneOptions,findStoryErrorLocation,findStorySourceLocation,getStoryPreviewTiming,parseStoryPreviewFacts,readStoryPreviewResult} from "../../gui/storyEditorState.mjs";

test("장면 교체 응답은 오류와 필수 데이터 누락을 반영 전에 거부한다",async()=>{
  const validPreviewResult={source:"sceneId: opening",header:{sceneId:"opening"},steps:[],view:{status:"COMPLETED"}};
  assert.deepEqual(await readStoryPreviewResult(Response.json(validPreviewResult)),validPreviewResult);
  await assert.rejects(readStoryPreviewResult(Response.json({error:"장면을 찾을 수 없습니다."},{status:404})),/장면을 찾을 수 없습니다/);
  await assert.rejects(readStoryPreviewResult(Response.json({...validPreviewResult,view:null})),/대본 또는 실행 상태/);
  await assert.rejects(readStoryPreviewResult(new Response("<html>")),/검수 응답을 읽을 수 없습니다/);
});

test("같은 길이여도 대본 지정 시간과 검수 기본 시간을 구분한다",()=>{
  assert.deepEqual(getStoryPreviewTiming({durationMs:500}),{durationMs:500,label:"500 ms (대본 지정)"});
  assert.deepEqual(getStoryPreviewTiming({}),{durationMs:500,label:"500 ms (검수 기본값)"});
});

const sampleSceneCatalog = [{sceneId:"CS-GARAM-SC0036",draft:true},{sceneId:"CS-GARAM-SC0036",rehearsal:true},{sceneId:"CS-GARAM-SC0069",draft:false}];

test("같은 장면의 이전 선택별 검수 조건을 구분하고 검색 결과에 보존한다",()=>{
  const catalog=["upper","lower"].map(route=>({sceneId:"CS-GARAM-SC0229",draft:true,facts:{"CS-GARAM-SC0228":route}}));
  const options=buildStorySceneOptions(catalog,"0229");
  assert.equal(new Set(options.map(option=>option.key)).size,2);
  assert.deepEqual(buildStorySceneOptions(catalog,"0229 lower").map(option=>option.facts),[{"CS-GARAM-SC0228":"lower"}]);
});

test("장면 검색은 같은 ID의 초안과 게임 검수본을 구분한다",()=>{
  assert.equal(new Set(buildStorySceneOptions(sampleSceneCatalog,"").map(sceneOption=>sceneOption.key)).size,4);
  assert.equal(buildStorySceneOptions(sampleSceneCatalog,"cs-garam-sc0036 검수본")[0].rehearsal,true);
  assert.equal(buildStorySceneOptions(sampleSceneCatalog,"0036 초안")[0].draft,true);
  assert.deepEqual(buildStorySceneOptions(sampleSceneCatalog,"없는 장면"),[]);
  assert.equal(buildStorySceneOptions([],"오프닝")[0].sceneId,"opening");
});

test("검수 조건은 문법이 맞는 JSON 객체만 지원한다",()=>{
  assert.deepEqual(parseStoryPreviewFacts('{"openingPending":true}'),{openingPending:true});
  assert.throws(()=>parseStoryPreviewFacts("{"),SyntaxError);
  for(const invalidFactsText of ["[]","null","true"])assert.throws(()=>parseStoryPreviewFacts(invalidFactsText),/JSON 객체/);
});

test("단계 이동은 ID가 정확히 일치하는 YAML 행을 선택한다",()=>{
  const storySourceText="steps:\n- id: start_more\n- id: 'start' # 시작\n  next: end";
  const sourceLocation=findStorySourceLocation(storySourceText,"start");
  assert.equal(storySourceText.slice(sourceLocation.start,sourceLocation.end),"- id: 'start' # 시작");
  assert.equal(findStorySourceLocation(storySourceText,"sta"),null);
});

test("YAML 파서의 마지막 오류 위치를 원문의 선택 범위로 바꾼다",()=>{
  const storySourceText="steps:\n- id: start\n  next: [";
  const errorLocation=findStoryErrorLocation('while parsing, line 1, column 1\nfound error at line 3, column 9');
  assert.deepEqual(errorLocation,{line:3,column:9});
  const sourceLocation=findStorySourceLocation(storySourceText,undefined,errorLocation.line,errorLocation.column);
  assert.equal(storySourceText.slice(sourceLocation.start,sourceLocation.end),"[");
  assert.equal(findStoryErrorLocation("검수 요청에 실패했습니다."),null);
});

test("영역 이동은 셀 간격을 보존하고 시설과 배우는 같은 맵의 바인딩만 변경한다",async()=>{
  const {moveStoryReference,bindStoryContact,placeStoryActor}=await import("../../gui/storyMapViews.mjs");
  const position={mapId:"town",column:1,row:2};
  const field={bindings:{regions:{gate:{position,cells:[{column:1,row:2},{column:2,row:2}]}},positions:{desk:position}}};
  const view={mapId:"town",references:{gate:["regions","gate","position"],desk:["positions","desk"]}};
  const moved=moveStoryReference(field,view,"gate",[3,5]);
  assert.deepEqual(moved.bindings.regions.gate.cells,[{column:3,row:5},{column:4,row:5}]);
  assert.deepEqual(field.bindings.regions.gate.position,position);
  const step={id:"read",op:"interact",at:"desk"};
  const facility={facilityId:"guild",entrance:{column:5,row:6},npcs:[{id:"clerk"}]};
  assert.throws(()=>bindStoryContact(moved,view,step,facility,"unknown"));
  const bound=bindStoryContact(moved,view,step,facility,"clerk");
  assert.deepEqual(bound.bindings.positions.desk,{mapId:"town",column:5,row:6});
  const placed=placeStoryActor(bound,view,"미레","left",[6,6],[{id:"go",op:"moveActor",actor:"미레",at:"desk"}]);
  assert.deepEqual(placed.bindings.stages.town.paths.go,[]);
  assert.throws(()=>placeStoryActor(placed,view,"라온","right",[6,6],[]),/겹칩니다/);
});

test("현재 지문, 기본 삽화, 직접 표시 명령 순으로 그림을 선택한다",()=>{
  const view={op:"say",text:"본문",propImage:{asset:"base"},readingTurns:[
    {speaker:"지문",line:"문 앞",propImage:{asset:"door",alt:"닫힌 문"}},
    {speaker:"미레",line:"가요."}
  ]};
  assert.deepEqual(storyPreviewPage(view,0),{asset:"door",alt:"닫힌 문",text:"문 앞"});
  assert.equal(storyPreviewPage(view,1).asset,"base");
  assert.equal(storyPreviewPage(view,2).text,"본문");
  assert.equal(storyPreviewPage({op:"show",asset:"opening"},0).asset,"opening");
  assert.equal(storyPreviewPage({status:"COMPLETED"},0).asset,null);
});

test("공통 탐색은 에피소드 순서와 검수 조건을 보존하고 미등록 대본을 구분한다",()=>{
  const catalog=[{sceneId:"a"},{sceneId:"b",draft:true,facts:{x:1}},{sceneId:"b",draft:true,facts:{x:2}},{sceneId:"c",rehearsal:true}];
  const scenes={b:"b 두 번째",a:"a 첫 번째",d:"d 미등록"};
  const options=storyNavigationOptions(catalog,scenes,"episode","");
  assert.deepEqual(options.map(o=>o.sceneId),["b","b","a","d"]);
  assert.notEqual(options[0].key,options[1].key);
  assert.equal(options[3].missing,true);
  assert.equal(storyNavigationOptions(catalog,scenes,"episode","두 x=2")[0].facts.x,2);
  assert.deepEqual(storyNavigationOptions(catalog,scenes,"special","").map(o=>o.sceneId),["opening","b","b","c"]);
  assert.deepEqual(storyNavigationOptions(catalog,scenes,"all","검수본").map(o=>o.sceneId),["c"]);
});

test("에피소드 경로표는 같은 ID의 게임 검수본을 사용하지 않는다",()=>{
  const catalog=[{sceneId:"a",rehearsal:true},{sceneId:"a",draft:true}];
  const choices=storyNavigationOptions(catalog,{a:"a 장면"},"episode","");
  assert.equal(choices.length,1);
  assert.equal(choices[0].draft,true);
  assert.equal(storyNavigationOptions(catalog,{},"special","검수본")[0].rehearsal,true);
});

import {createStoryDraftQueue} from "../../gui/storyDraftQueue.mjs";

test("연속 편집은 진행 중인 요청 다음에 마지막 대사만 새 수정 번호로 저장한다",async()=>{
  const sentSaveRequests=[],reportedSaveStates=[];
  const firstSaveResult=Promise.withResolvers();
  const currentDraftQueue=createStoryDraftQueue({sceneId:"CS-GARAM-SC0037",kind:"preview"},
    {source:"원문",baseRevision:1,editVersion:4},currentSaveRequest=>{
      sentSaveRequests.push(currentSaveRequest);
      return sentSaveRequests.length===1?firstSaveResult.promise:{baseRevision:1,editVersion:6};
    },currentSaveState=>reportedSaveStates.push(currentSaveState));
  await currentDraftQueue.submit("원문");
  assert.equal(sentSaveRequests.length,0);
  const pendingSaveLoop=currentDraftQueue.submit("첫 수정");
  currentDraftQueue.submit("중간");
  currentDraftQueue.submit("마지막 수정");
  assert.equal(sentSaveRequests.length,1);
  firstSaveResult.resolve({baseRevision:1,editVersion:5});
  await pendingSaveLoop;
  assert.deepEqual(sentSaveRequests.map(({editVersion,source})=>[editVersion,source]),[[4,"첫 수정"],[5,"마지막 수정"]]);
  assert.equal(reportedSaveStates.at(-1).savedSceneSource,"마지막 수정");
  assert.equal(reportedSaveStates.at(-1).saving,false);
});

test("저장 응답이 끊겨도 같은 초안 재시도는 같은 요청 ID를 보낸다",async()=>{
  const sentSaveRequests=[],reportedSaveStates=[];
  const currentDraftQueue=createStoryDraftQueue({sceneId:"CS-GARAM-SC0037",kind:"rehearsal"},
    {source:"원문",baseRevision:2,editVersion:1},currentSaveRequest=>{
      sentSaveRequests.push(currentSaveRequest);
      if(sentSaveRequests.length===1)throw Error("응답 중단");
      return {baseRevision:2,editVersion:2};
    },currentSaveState=>reportedSaveStates.push(currentSaveState));
  await currentDraftQueue.submit("수정");
  assert.equal(reportedSaveStates.at(-1).saveErrorMessage,"응답 중단");
  assert.equal(reportedSaveStates.at(-1).savedSceneSource,"원문");
  await currentDraftQueue.submit("수정");
  assert.equal(sentSaveRequests[0].requestId,sentSaveRequests[1].requestId);
  assert.equal(reportedSaveStates.at(-1).savedSceneSource,"수정");
});

test("브라우저 초안의 라온 초상은 갱신하고 대사와 다른 ID는 보존한다",()=>{
  const source = '  portrait: "raon-face-v2"\n  text: raon-face-v2\n  - {id: clue, portrait: raon-face-v2, text: 라온}\n  portrait: raon-face-v20';
  const restored = restoreStoryPortraits(source);
  assert.equal(restored,'  portrait: "raon-face-v1"\n  text: raon-face-v2\n  - {id: clue, portrait: raon-face-v1, text: 라온}\n  portrait: raon-face-v20');
  assert.equal(restoreStoryPortraits(restored),restored);
});

test("오프닝 검수는 대본 연결 순서로 삽화와 대사·지문을 표시한다",()=>{
  assert.deepEqual(storyNavigationOptions([],{},"opening","").map(o=>o.key),["opening"]);
  const rows=openingRows({header:{entry:"start"},steps:[
    {id:"end",op:"complete"},
    {id:"start",op:"show",asset:"town",next:"talk"},
    {id:"talk",op:"say",propImage:{asset:"hall"},readingTurns:[
      {speaker:"카일",line:"어서 와."},{speaker:"지문",line:"문이 열린다.",propImage:{asset:"door"}},
    ],next:"end"},
  ]});
  assert.deepEqual(rows.map(r=>r.step.id),["start","talk","end"]);
  assert.deepEqual(rows.flatMap(r=>r.pages.map(p=>[p.asset,p.text])),[
    ["town",""],["hall","카일 · 어서 와."],["door","문이 열린다."],[null,""],
  ]);
});

test("검수 화자 키 주인공만 가람으로 표시하고 본문과 원본을 보존한다",()=>{
  const turn={speaker:"주인공",line:"주인공은 누구야?"};
  assert.equal(storySpeakerName("주인공"),"가람");
  assert.equal(storySpeakerName("카일"),"카일");
  assert.equal(storyPreviewPage({readingTurns:[turn]},0).text,"가람 · 주인공은 누구야?");
  assert.equal(turn.speaker,"주인공");
});

test("장면 초안 재생만 열린 장면의 최신 내보내기 지문을 보낸다",()=>{
  const key={sceneId:"CS-GARAM-SC0123",kind:"preview"};
  const latest={revision:5,direction:"export",contentHash:"digest"};
  const workspace={revisions:[latest,{...latest,revision:4}]};
  assert.deepEqual(previewRevision(key,workspace),{sceneId:key.sceneId,revision:5,contentHash:"digest"});
  for(const kind of ["rehearsal","registered"])assert.equal(previewRevision({...key,kind},workspace),undefined);
  assert.equal(previewRevision(null,null),undefined);
  assert.equal(previewRevision(key,{revisions:[{direction:"import"},latest]}),undefined);
});

test("승인 버튼은 장면 종료, 영역 이탈, 도착 순으로 판정하고 동일한 승인 이벤트를 보낸다", () => {
  const choices = (op, trigger) => inputChoices({status:"WAIT_EVENT", op, trigger});
  assert.deepEqual(choices("complete", "exit"), [["장면 종료", "approved"]]);
  assert.deepEqual(choices("arrive", "exit"), [["영역 이탈 승인", "approved"]]);
  assert.deepEqual(choices("arrive", "enter"), [["영역 도착 승인", "approved"]]);
  assert.deepEqual(choices("unknown"), [["승인 결과 입력", "approved"]]);
  assert.deepEqual(inputChoices({status:"unknown"}), []);
});

test("자식 연출 대기에서는 완료할 대상을 보내고 단일 연출에서는 표시 완료를 보낸다", () => {
  const view = {status:"WAIT_ANIMATION"};
  assert.deepEqual(inputChoices(view), [["연출 완료", "shown"]]);
  assert.deepEqual(inputChoices({...view, children:[]}), []);
  assert.deepEqual(inputChoices({...view, children:[{id:"a"}]}), [["a 완료", "child", "a"]]);
});

test("전투 승리 후에만 복귀 지도의 지점을 사용하고 직접 선택한 지도는 유지한다", async () => {
  const {currentStoryMapView} = await import("../../gui/storyMapViews.mjs");
  const battle = {mapId:"battle", anchors:{"gate-encounterPosition":[1, 2]}};
  const home = {mapId:"home", anchors:{"gate-returnPosition":[3, 4]}};
  const result = {
    mapViews:[home, battle], header:{}, steps:[{id:"duel", op:"battle", encounter:"gate"}],
  };
  const history = value => [{step:"duel", value}];
  assert.equal(currentStoryMapView(result, history("victory")), home);
  assert.equal(currentStoryMapView(result, history("defeat")), battle);
  assert.equal(currentStoryMapView(result, history("unknown")), battle);
  assert.equal(currentStoryMapView(result, history("victory"), "battle"), battle);
});
