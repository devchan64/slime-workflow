import assert from "node:assert/strict";
import test from "node:test";
import {storyNavigationOptions,storyPreviewPage,buildStorySceneOptions,findStoryErrorLocation,findStorySourceLocation,getStoryPreviewTiming,parseStoryPreviewFacts,readStoryPreviewResult} from "../../gui/storyEditorState.mjs";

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

const sampleSceneCatalog = [{sceneId:"MS-SC0036",draft:true},{sceneId:"MS-SC0036",rehearsal:true},{sceneId:"MS-SC0069",draft:false}];

test("같은 장면의 이전 선택별 검수 조건을 구분하고 검색 결과에 보존한다",()=>{
  const catalog=["upper","lower"].map(route=>({sceneId:"MS-SC0229",draft:true,facts:{"MS-SC0228":route}}));
  const options=buildStorySceneOptions(catalog,"0229");
  assert.equal(new Set(options.map(option=>option.key)).size,2);
  assert.deepEqual(buildStorySceneOptions(catalog,"0229 lower").map(option=>option.facts),[{"MS-SC0228":"lower"}]);
});

test("장면 검색은 같은 ID의 초안과 게임 검수본을 구분한다",()=>{
  assert.equal(new Set(buildStorySceneOptions(sampleSceneCatalog,"").map(sceneOption=>sceneOption.key)).size,4);
  assert.equal(buildStorySceneOptions(sampleSceneCatalog,"ms-sc0036 검수본")[0].rehearsal,true);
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
