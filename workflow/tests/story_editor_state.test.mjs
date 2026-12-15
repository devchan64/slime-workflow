import assert from "node:assert/strict";
import test from "node:test";
import {buildStorySceneOptions,findStoryErrorLocation,findStorySourceLocation,getStoryPreviewTiming,parseStoryPreviewFacts,readStoryPreviewResult} from "../../gui/storyEditorState.mjs";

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
