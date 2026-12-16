import test from "node:test";
import assert from "node:assert/strict";
import {historyInputAdditionalSettings,historyInputDetails,historyInputSummary,layeredHistoryInputFields} from "../../gui/historyInputSummary.mjs";

test('레이어 분리 입력은 과거 스텝, 시드 0, 꺼진 옵션을 그대로 표시한다',()=>{
  const {summary,settings}=layeredHistoryInputFields({width:512,height:768,steps:20,seed:0,engine:'diffusers',layers:4,merge_edges:false});
  assert.deepEqual(Object.fromEntries(summary),{'원본 크기':'512×768','레이어':'4개','스텝':'20','시드':'0'});
  assert.deepEqual(Object.fromEntries(settings),{'엔진':'Diffusers','전신 경계 병합':'꺼짐','밝은 연결 배경 정리':'기록 없음'});
  assert.equal(Object.fromEntries(layeredHistoryInputFields({engine:'unknown'}).settings).엔진,'확인 불가');
});

test('저장 입력 상세는 이미지 데이터만 생략하고 경로와 설정을 유지한다',()=>{
  const request={prompt:'움직임',images:['iVBORw0KGgoAAAANSUhEUg==','data:image/png;base64,AAAA','reference-1.png','/saved/reference.png'],seed:42};
  const result=JSON.parse(historyInputDetails(request));
  assert.deepEqual(result,{prompt:'움직임',images:['[이미지 데이터 생략]','[이미지 데이터 생략]','reference-1.png','/saved/reference.png'],seed:42});
  assert.equal(historyInputDetails({text:'x'.repeat(10001)}).includes('[첨부 또는 긴 데이터 생략]'),true);
});

test('저장 입력 상세는 짧은 영상 데이터도 생략하고 저장 경로를 유지한다',()=>{
 const encoded='AAAA'.repeat(40),path='/management/assistant/vace-input/2026-11-24_11-17-24-15f79014/edit_video';
 const detail=JSON.parse(historyInputDetails({edit_video:encoded,pose_video:path,prompt:'장면'}));
 assert.deepEqual(detail,{edit_video:'[영상 데이터 생략]',pose_video:path,prompt:'장면'});
 assert.deepEqual(historyInputAdditionalSettings({images:['reference-1.png'],edit_video:'/saved/source.mp4'}),{images:['reference-1.png'],edit_video:'/saved/source.mp4'});
});

test("Wan 2.1 저장 입력의 동작 LoRA 선택을 구분한다",()=>{
  assert.deepEqual(historyInputSummary({action_lora:true,action_variant:"attack_high",action_strength:0.45},"wan21-i2v"),["동작 LoRA Attack Sprite high · 강도 0.45"]);
  assert.deepEqual(historyInputSummary({action_lora:true,action_strength:1},"wan21-t2v"),["동작 LoRA KXSR · 강도 1"]);
  assert.deepEqual(historyInputSummary({action_lora:false},"wan21-i2v"),["동작 LoRA 사용 안 함"]);
  assert.deepEqual(historyInputSummary({action_lora:true,action_variant:"unknown"},"wan21-i2v"),["동작 LoRA 종류 확인 필요"]);
});

test("summarizes supported saved fields without inventing missing values",()=>{
  assert.deepEqual(historyInputSummary({tag:" test ",width:832,height:480,frames:21,steps:20,seed:0,prompt:"private"}),["태그 test","832 × 480","21프레임","20스텝","시드 0"]);
  assert.deepEqual(historyInputSummary({history_tag:"유나·걷기",tag:"minimax-h3-i2v",width:512,height:768},"minimax-h3-i2v"),["태그 유나·걷기","512 × 768"]);
  assert.deepEqual(historyInputSummary({tag:"minimax-h3-i2v",width:512,height:768},"minimax-h3-i2v"),["512 × 768"]);
  assert.deepEqual(historyInputSummary({width:832,frames:-1,seed:"42"}),[]);
  assert.deepEqual(historyInputSummary(null),[]);
});

 test("audio summary shows only verified output and finite duration",()=>{
  assert.deepEqual(historyInputSummary({duration_seconds:12.5,audio_available:true}),["길이 12.5초","WAV 오디오 결과"]);
  assert.deepEqual(historyInputSummary({duration_seconds:Infinity,audio_available:false}),[]);
});

test("pose options distinguish excluded values from unavailable settings",()=>{
  assert.deepEqual(historyInputSummary({pose_include_hands:true,pose_include_face:false}),["손 상세 포함","얼굴 상세 제외"]);
  assert.deepEqual(historyInputSummary({pose_include_hands:"false"}),[]);
});

test("DWPose omits fixed generation parameters while other generators retain them",()=>{
  const request={width:832,height:480,frames:1,steps:1,seed:0,pose_include_hands:true};
  assert.deepEqual(historyInputSummary(request,"dwpose"),["832 × 480","손 상세 포함"]);
  assert.deepEqual(historyInputSummary(request,"wan22-fun-control"),["832 × 480","1프레임","1스텝","시드 0","손 상세 포함"]);
});


test("MiniMax 이미지 이력의 샘플러와 미확인 상태를 구분한다",()=>{
  assert.deepEqual(historyInputSummary({},"minimax-h3-image"),["샘플러 확인 필요"]);
  assert.deepEqual(historyInputSummary({sampler:"euler"},"minimax-h3-image"),["Euler"]);
  assert.deepEqual(historyInputSummary({sampler:"lcm"},"minimax-h3-image"),["LCM · 실험"]);
  assert.deepEqual(historyInputSummary({sampler:"unknown"},"minimax-h3-image"),["샘플러 확인 필요"]);
  assert.deepEqual(historyInputAdditionalSettings({sampler:"unknown"},"minimax-h3-image"),{sampler:"unknown"});
  assert.deepEqual(historyInputAdditionalSettings({sampler:"euler"},"minimax-h3-image"),{});
});
