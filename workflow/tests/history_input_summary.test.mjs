import test from "node:test";
import assert from "node:assert/strict";
import {historyInputAdditionalSettings,historyInputDetails,historyInputSummary} from "../../gui/historyInputSummary.mjs";

test('저장 입력 상세는 이미지 데이터만 생략하고 경로와 설정을 유지한다',()=>{
  const request={prompt:'움직임',images:['iVBORw0KGgoAAAANSUhEUg==','data:image/png;base64,AAAA','reference-1.png','/saved/reference.png'],seed:42};
  const result=JSON.parse(historyInputDetails(request));
  assert.deepEqual(result,{prompt:'움직임',images:['[이미지 데이터 생략]','[이미지 데이터 생략]','reference-1.png','/saved/reference.png'],seed:42});
  assert.equal(historyInputDetails({text:'x'.repeat(10001)}).includes('[첨부 또는 긴 데이터 생략]'),true);
});

test('저장 입력 상세는 짧은 영상 데이터도 생략하고 저장 경로를 유지한다',()=>{
 const encoded='AAAA'.repeat(40),path='/management/assistant/minimax-h3-ref2va-input/2026-11-24_11-17-24-15f79014/edit_video';
 const detail=JSON.parse(historyInputDetails({edit_video:encoded,saved_path:path,prompt:'장면'}));
 assert.deepEqual(detail,{edit_video:'[영상 데이터 생략]',saved_path:path,prompt:'장면'});
 assert.deepEqual(historyInputAdditionalSettings({images:['reference-1.png'],edit_video:'/saved/source.mp4'}),{images:['reference-1.png'],edit_video:'/saved/source.mp4'});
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
  assert.deepEqual(historyInputSummary(request,"minimax-h3-i2v"),["832 × 480","1프레임","1스텝","시드 0","손 상세 포함"]);
});


test("MiniMax 이미지 이력의 샘플러와 미확인 상태를 구분한다",()=>{
  assert.deepEqual(historyInputSummary({},"minimax-h3-image"),["샘플러 확인 필요"]);
  assert.deepEqual(historyInputSummary({sampler:"euler"},"minimax-h3-image"),["Euler"]);
  assert.deepEqual(historyInputSummary({sampler:"lcm"},"minimax-h3-image"),["LCM · 실험"]);
  assert.deepEqual(historyInputSummary({sampler:"unknown"},"minimax-h3-image"),["샘플러 확인 필요"]);
  assert.deepEqual(historyInputAdditionalSettings({sampler:"unknown"},"minimax-h3-image"),{sampler:"unknown"});
  assert.deepEqual(historyInputAdditionalSettings({sampler:"euler"},"minimax-h3-image"),{});
});

test('MiniMax 음악 이력은 최소·최대 시간을 구분하고 가사와 반복 설정을 중복하지 않는다',()=>{
  const request={duration_seconds:120,min_duration_seconds:90,lyrics:'[Intro]',loop_request:true};
  const summary=historyInputSummary(request,'music-minimax');
  assert.ok(summary.includes('최소 시간 90초'));
  assert.ok(summary.includes('최대 출력 시간 120초'));
  assert.deepEqual(historyInputAdditionalSettings(request,'music-minimax'),{});
});

test('번역 이력에서 화면에 표시할 수 없는 언어 코드는 추가 설정에 남긴다', () => {
  for (const target_language of ['en', 'zh-CN']) {
    assert.deepEqual(historyInputAdditionalSettings({target_language}, 'prompt-translation'), {});
  }
  for (const target_language of ['unknown', 'constructor', ['en']]) {
    assert.deepEqual(historyInputAdditionalSettings({target_language}, 'prompt-translation'), {target_language});
  }
});

test("MiniMax 이미지 카드에 현재 태그만 표시한다", () => {
  const imageHistoryService = "minimax-h3-image";
  const originalImageRequest = {tag:"이슬온·첫빛탑·r1"};
  assert.deepEqual(historyInputSummary(originalImageRequest,imageHistoryService).filter(value=>value.startsWith("태그 ")),["태그 이슬온·첫빛탑·r1"]);
  assert.deepEqual(historyInputSummary({...originalImageRequest,history_tag:"수정"},imageHistoryService).filter(value=>value.startsWith("태그 ")),["태그 수정"]);
  assert.deepEqual(historyInputSummary({...originalImageRequest,history_tag:""},imageHistoryService).filter(value=>value.startsWith("태그 ")),[]);
});
