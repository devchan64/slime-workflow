import test from "node:test";
import assert from "node:assert/strict";
import {filterReviewScreens,storyLabel,matchesStoryImage,reviewKind,productionRequest,choiceDisplay,changePictures,groups,displayScreenFor,screens,screenKey,screenLabel,reviewStep,playbackPath,followPlaybackPath} from "../../gui/ui/story/episode.mjs";

const row={scene:"CS-GARAM-SC0015",route:"DSL-01",screen:"step-04",asset:"a"};
test("같은 그림은 경로를 합치고 분기별 그림은 따로 보존한다",()=>{
  const result=screens([row,{...row,route:"DSL-02"},{...row,route:"DSL-03",asset:"b"}]);
  assert.equal(result.length,2);
  assert.deepEqual(result[0].routes,["DSL-01","DSL-02"]);
  assert.notEqual(screenKey(result[0]),screenKey(result[1]));
  assert.ok(result.every(x=>x.variant));
});
test("그림이 다시 등장하면 별도 구간으로 표시한다",()=>{
  const rows=[row,{...row,screen:"step-05"},{...row,screen:"step-06"}];
  assert.equal(groups(rows,{}).length,1);
  assert.equal(groups(rows,{[screenKey(rows[1])]:{asset:"b"}}).length,3);
});
test("교체안은 선택한 지문만 변경하고 다른 화 참조를 유지한다",()=>{
  const field={bindings:{illustrations:{screens:{"step-04":"a"},palette:{a:{ref:"art-001"}}},
    narration:{"step-04":[{op:"say"},{op:"say"}]}}};
  const asset="cs-garam-ep02-art-199-v1";
  const assets={[asset]:{frame:"장부"}};
  const change=screen=>({screen,asset});
  const next=changePictures(field,[change("step-04"),change("step-04.2")],"CS-GARAM-EP01",assets);
  const turns=next.bindings.narration["step-04"];
  assert.equal(turns[0].picture,"a");
  assert.equal(next.bindings.illustrations.palette[turns[1].picture].ref,"CS-GARAM-EP02/art-199");
  assert.equal(field.bindings.narration["step-04"][0].picture,undefined);
  assert.throws(()=>changePictures(field,[change("step-04.3")],"CS-GARAM-EP01",assets));
  assert.throws(()=>changePictures(field,[change("step-04")],"CS-GARAM-EP01",{}));
});

import {readNotes} from "../../gui/ui/story/episode.mjs";
test("등록되지 않은 교체안과 잘못된 기록은 적용하지 않는다",()=>{
  const key=screenKey(row);
  const read=note=>readNotes(JSON.stringify({[key]:note}),[row],{a:{}});
  assert.deepEqual(read({asset:"a",log:[{memo:"확인"}]})[key].asset,"a");
  assert.equal(read({asset:"unknown"}),null);
  assert.equal(read({asset:"constructor"}),null);
  assert.equal(read({log:[{asset:"unknown"}]}),null);
  assert.equal(read({memo:{}}),null);
  assert.equal(readNotes('{"__proto__":{}}',[row],{}),null);
});

test("장면 접근 안내와 EP02의 실제 approach 이동 단계를 구분한다",()=>{
  assert.equal(reviewStep({screen:"approach",actor:"접근"}),null);
  assert.equal(reviewStep({screen:"approach",actor:"이동"}),"approach");
  assert.equal(reviewStep({screen:"step-03.2"}),"step-03");
});

test("합류 지점에서 선택한 검수 경로를 복원하고 공통 구간을 재사용한다",async()=>{
  const rows=["choice","long.1","long","join","last"].map(screen=>({...row,screen}));
  rows.push({...row,screen:"short",route:"DSL-02"});
  const path=playbackPath(rows,row.scene,row.route,"last");
  assert.deepEqual(path.expected,["choice","long","join","last"]);
  const choice={step:"choice",event:"choice",value:"A"};
  const join={step:"join",event:"continue"};
  const initial={cursor:"last",steps:[{id:"choice",op:"choice",options:[{id:"B",next:"long"}]}],
    inputs:[choice,{step:"short",event:"continue"},join]};
  const cursors=["long","join","last"];
  const replay=await followPlaybackPath(initial,path,async inputs=>({inputs,cursor:cursors.shift()}),
    ()=>[["대사 확인","continue"]]);
  assert.equal(replay.cursor,"last");
  assert.deepEqual(replay.inputs.map(i=>i.step),["choice","long","join"]);
  assert.equal(replay.inputs[0].value,"B");
  assert.equal(initial.inputs[0].value,"A");
  await assert.rejects(followPlaybackPath({...initial,steps:[]},path,()=>assert.fail()),/분기 연결/);
});

test("화면 없는 연출은 허용하고 목표 단계 이후의 화면은 제외한다",async()=>{
  const rows=["first","second.1","second","third"].map(screen=>({...row,screen}));
  const path=playbackPath(rows,row.scene,row.route,"second");
  const result={cursor:"second",inputs:[{step:"first"},{step:"camera"}]};
  assert.equal(await followPlaybackPath(result,path,()=>assert.fail()),result);
  assert.throws(()=>playbackPath(rows,row.scene,row.route,"missing"),/찾지 못했습니다/);
});

import {storySelection,storySelectionUrl} from "../../gui/ui/story/episode.mjs";

test("에피소드 선택 주소는 번들과 해시를 보존하고 탐색 모드를 복원한다",()=>{
  for(const key of ["CS-GARAM-EP00","CS-GARAM-EP02","opening","all","special"]){
    const url=new URL(storySelectionUrl("https://example.org/management/frame/story-editor/?storyBundle=123&episode=opening#review",key));
    assert.equal(url.searchParams.get("storyBundle"),"123");
    assert.equal(url.hash,"#review");
    assert.deepEqual(url.searchParams.getAll("episode"),[key]);
    const state=storySelection(url.search);
    assert.equal(state.scope==="episode"?state.episode:state.scope,key);
    assert.equal(state.mode,["all","special"].includes(key)?"edit":"review");
    assert.equal(state.scene,key==="opening"?key:"");
  }
});
test("주소에 에피소드가 없거나 형식이 잘못되면 기본 검수 화면을 연다",()=>{
  for(const query of ["","?episode=../test","?episode=CS-GARAM-EP02%2Ftest"]){
    assert.deepEqual(storySelection(query),{scope:"episode",episode:"CS-GARAM-EP01",mode:"review",scene:""});
  }
});

test("이전 삽화 교체안과 취소 기록은 등록된 같은 번호의 main만 따른다",()=>{
  const id="cs-garam-ep00-art-010", key=screenKey(row);
  const note={asset:id+"-v2",memo:"확인",log:[{asset:id+"-v1"}]};
  const read=assets=>readNotes(JSON.stringify({[key]:note}),[row],assets);
  const assets={[id+"-main"]:{}};
  assert.deepEqual(read(assets)[key],{asset:id+"-main",memo:"확인",log:[{asset:id+"-main"}]});
  assert.equal(read({...assets,[note.asset]:{}})[key].asset,note.asset);
  assert.equal(read({"cs-garam-ep01-art-010-main":{}}),null);
});

test("분기 대사를 모두 표시한 뒤 공통 진행으로 한 번만 합류한다",()=>{
  const path=(route,steps)=>steps.map(screen=>({...row,route,screen}));
  const merged=screens([...path("A",["start","a","a2","end"]),...path("B",["start","b","end"])]);
  assert.deepEqual(merged.map(x=>x.screen),["start","a","a2","b","end"]);
  assert.deepEqual(merged.at(-1).routes,["A","B"]);
});

test("선택지 번호는 경로 순서와 무관하게 같은 장면의 선택 ID에 연결한다",()=>{
  const choice={...row,actor:"선택",text:"어디로?\n`B` 오른쪽\n`A` 왼쪽"};
  const bare={...choice,screen:"step-05",text:"`C` 계속"};
  const plain={...choice,text:"질문만 있는 경우"};
  const {questions,branchNumber}=choiceDisplay([choice,bare,plain]);
  assert.equal(questions.get(choice).prompt,"어디로?");
  assert.equal(questions.get(choice).options[1].text,"왼쪽");
  assert.equal(questions.get(bare).prompt,"");
  assert.equal(questions.has(plain),false);
  assert.equal(branchNumber({...row,screen:"step-04-A-2.1"}),2);
  assert.equal(branchNumber({...row,scene:"other",screen:"step-04-A-2"}),undefined);
});

test("과거 권고는 현재 판정과 제작 요청서의 앞뒤 화면에 포함하지 않는다",()=>{
  const prior={kind:"재생성",reason:"이전 의견"};
  const selected={...row,prior};
  const context=[{...selected,screen:"step-03"},selected,{...selected,screen:"step-05"}];
  assert.equal(reviewKind(undefined),"");
  assert.equal(reviewKind({status:"보류"}),"");
  const request=productionRequest("ep",selected,{},context,"");
  assert.equal(request.kind,"");
  assert.equal(request.instructions,"");
  assert.deepEqual(request.context,[{...row,screen:"step-03"},row,{...row,screen:"step-05"}]);
  assert.equal(selected.prior,prior);
  const note={kind:"유지 확인",memo:"현재 의견"};
  assert.deepEqual(productionRequest("ep",selected,note,context,"b"),
    {...request,kind:note.kind,instructions:note.memo,proposal:"b"});
});

test("가람편의 에피소드와 삽화는 표시명과 원래 ID 모두로 찾는다",()=>{
  const id="cs-garam-ep00-art-071-v4";
  assert.equal(storyLabel("CS-GARAM-EP00"),"가람편 EP00");
  assert.equal(storyLabel(id),"가람편 EP00 · 삽화 071 · v4");
  assert.equal(storyLabel("cs-garam-ep07-art-008-main"),"가람편 EP07 · 삽화 008 · main");
  assert.equal(storyLabel("CS-GARAM-SC0001"),"CS-GARAM-SC0001");
  for(const query of [storyLabel("CS-GARAM-EP00"),"삽화 071",id,"CS-GARAM-EP00","저장고"])
    assert.ok(matchesStoryImage(id,"저장고",query));
  assert.ok(!matchesStoryImage(id,"저장고","가람편 EP01"));
});

test("분기 화면의 접근성 이름에는 삽화 표시명을 사용한다",()=>{
  const variant={...row,variant:true,asset:"cs-garam-ep03-art-047-v1"};
  assert.equal(screenLabel(variant),"CS-GARAM-SC0015 · step-04 · 가람편 EP03 · 삽화 047 · v1");
  assert.equal(screenLabel(row),"CS-GARAM-SC0015 · step-04");
});

test("이전 검수 링크와 기록은 가람편 ID로 읽고 메모는 그대로 둔다",async()=>{
  const {storySelection,readNotes}=await import("../../gui/ui/story/episode.mjs");
  assert.equal(storySelection("?episode=MS-S01-EP00").episode,"CS-GARAM-EP00");
  const asset="cs-garam-ep00-art-071-main";
  const text=JSON.stringify({"MS-SC0015/step-04":{asset:"ms-s01-ep00-art-071-main",memo:"MS-01"}});
  assert.equal(readNotes(text,[row],{[asset]:{}})[screenKey(row)].asset,asset);
  assert.equal(readNotes(text,[row],{[asset]:{}})[screenKey(row)].memo,"MS-01");
});

import {readEpisodeResponse} from "../../gui/ui/story/episode.mjs";
test("문서 오류는 요청한 에피소드에 표시하고 미등록일 때만 최초 선택을 복구한다",async()=>{
  const episode="CS-GARAM-EP00";
  const failure=code=>({status:422,json:async()=>({code,error:"00-prologue.md 058"})});
  await assert.rejects(readEpisodeResponse(failure("invalid_frame"),episode,true),/EP00 · HTTP 422 · 00-prologue.md 058/);
  assert.equal(await readEpisodeResponse(failure("unknown_episode"),episode,true),null);
  await assert.rejects(readEpisodeResponse(failure("unknown_episode"),episode,false),/EP00/);
  await assert.rejects(readEpisodeResponse({status:502,json:async()=>{throw SyntaxError();}},episode,true),/HTTP 502/);
  const data={rows:[],scenes:{}};
  assert.equal(await readEpisodeResponse({ok:true,json:async()=>data},episode,false),data);
});

test("선행 지문 다음에 본 단계 번호를 표시하고 실제 ID와 다른 장면은 유지한다",()=>{
  const display=displayScreenFor(["step-04.1","step-04.2","step-04","step-04.1"].map(screen=>({...row,screen})));
  assert.equal(display(row),"step-04.3");
  assert.equal(display({...row,screen:"step-04.1"}),"step-04.1");
  assert.equal(display({...row,scene:"CS-GARAM-SC0016"}),"step-04");
  assert.equal(display({...row,screen:"step-04-HOLD-1"}),"step-04-HOLD-1");
  assert.equal(screenKey(row),"CS-GARAM-SC0015/step-04");
});

test("가람편 프롤로그는 077이 들어갈 화면만 제작 대기로 구분한다",()=>{
  const rows=["step-09.1","step-09.2","step-09.3"].map(screen=>({...row,asset:"",scene:"CS-GARAM-SC0014",screen}));
  const blocks=notes=>groups(rows,notes,"CS-GARAM-EP00");
  assert.deepEqual(blocks({}).map(b=>b.pending),[false,true,false]);
  assert.ok(!blocks({[screenKey(rows[1])]:{asset:"077"}}).some(b=>b.pending));
  assert.equal(groups(rows,{},"CS-GARAM-EP01")[0].pending,true);
});

test("판정 필터는 현재 탐색 범위에서 과거 권고와 처리 상태를 구분하고 해제하면 원래 순서를 유지한다",()=>{
  const prior={...row,prior:"재생성"};
  const checked={...row,screen:"step-05"};
  const scope=[prior,checked];
  const notes={
    [screenKey(checked)]:{kind:"연결 수정",status:"검수 완료"},
    [screenKey({...row,scene:"다른 장면"})]:{kind:"재생성"},
  };
  assert.deepEqual(filterReviewScreens(scope,notes,"판정만"),[checked]);
  assert.deepEqual(filterReviewScreens(scope,notes,"재생성"),[]);
  assert.deepEqual(filterReviewScreens(scope,notes,"연결 수정"),[checked]);
  assert.deepEqual(filterReviewScreens(scope,notes,"검수 완료"),[checked]);
  assert.deepEqual(filterReviewScreens(scope,notes,"미검토"),[prior]);
  assert.deepEqual(filterReviewScreens(scope,notes,""),[prior,checked]);
});
