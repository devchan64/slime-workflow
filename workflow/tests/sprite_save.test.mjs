import test from 'node:test';
import assert from 'node:assert/strict';
import {toggleMarker,readSavedSheet,sameMarkers,sheetThumbnailUrl,refreshSheetHash,frameSizeLabel} from '../../gui/spriteSave.mjs';

const clip='attack.down_right';
const markers=toggleMarker([],clip,7,'hit',true);
const saved={expectedMarkers:markers,metadataSha256:'new',previousHash:'old'};
const signal=new AbortController().signal;
const immediate=async()=>{};
test('명중 8번, 다중 선택과 해제, 피격 시작 단일 선택',()=>{
  assert.deepEqual(markers,[{clipId:clip,frameIndex:7,type:'hit'}]);
  const two=toggleMarker(markers,clip,9,'hit',true);
  assert.ok(sameMarkers(two,[...two].reverse()));
  assert.deepEqual(toggleMarker(two,clip,9,'hit',false),markers);
  const hurt=toggleMarker(two,'hurt',0,'hurtStart',true);
  assert.deepEqual(toggleMarker(hurt,'hurt',1,'hurtStart',true),[...two,{clipId:'hurt',frameIndex:1,type:'hurtStart'}]);
});
test('이전 원장을 읽으면 해시와 마커가 모두 일치할 때까지 조회만 반복한다',async()=>{
  const results=[{metadataSha256:'old',animation:{markers}},{metadataSha256:'new',animation:{}},{metadataSha256:'new',animation:{markers}}];
  const result=await readSavedSheet(async()=>results.shift(),saved,signal,immediate);
  assert.equal(results.length,0);
  assert.equal(result.animation.markers[0].frameIndex,7);
});
test('발행 미완료와 마커 삭제 미반영은 성공으로 표시하지 않는다',async()=>{
  await assert.rejects(readSavedSheet(async()=>({metadataSha256:'new',animation:{markers}}),{...saved,expectedMarkers:[]},signal,immediate),/원장 반영/);
});

test('최적화 직후 해시가 다르면 발행 중에만 다시 읽고 마커까지 확인한다',async()=>{
  let reads=0,waiting=0;
  const result=await readSavedSheet(async()=>{
    if(++reads<=4)throw Error('등록부와 스프라이트 해시가 다릅니다.');
    return {metadataSha256:'new',animation:{markers}};
  },saved,signal,immediate,{status:async()=>({tableLedger:{pending_transactions:1}}),onWait:()=>waiting++});
  assert.equal(result.metadataSha256,'new');
  assert.equal(waiting,4);
  assert.equal(reads,5);
});

test('전투 미리보기는 원장 충돌과 지속적인 파일 불일치를 구분한다',async()=>{
  const load=async()=>{throw Error('등록부와 스프라이트 해시가 다릅니다.');};
  await assert.rejects(readSavedSheet(load,null,signal,immediate,{
    status:async()=>({tableLedger:{last_error:'LedgerMergeConflict'}})
  }),/원장 변경 충돌/);
  await assert.rejects(readSavedSheet(load,null,signal,immediate,{
    status:async()=>({tableLedger:{pending_transactions:0}})
  }),/스프라이트 해시/);
});

test('공격자 전환으로 조회를 취소하면 이전 응답을 재요청하지 않는다',async()=>{
  const controller=new AbortController();
  let reads=0;
  await assert.rejects(readSavedSheet(async()=>{
    reads++;
    throw Error('미레의 등록 정보와 시트가 다릅니다.');
  },null,controller.signal,async()=>controller.abort(),{
    status:async()=>({tableLedger:{pending_transactions:1}})
  }),{name:'AbortError'});
  assert.equal(reads,1);
});

test('검색 조건이 같아도 다시 검색하면 썸네일을 갱신한다',()=>{
  const row={path:'assets/병사 #1/sheet.png',sha256:'old'};
  const url=sheetThumbnailUrl('assets',row,1);
  assert.ok(url.includes('/assets/'+encodeURIComponent('병사 #1')+'/sheet.png?'));
  assert.notEqual(url,sheetThumbnailUrl('assets',row,2));
  assert.equal(url,sheetThumbnailUrl('assets',{...row,label:'수정'},1));
});

test('저장 후 원본 종류와 경로가 같은 카드만 최신 해시를 사용한다',()=>{
  const row={path:'sheet.png',sheetSource:'assets',sha256:'old',displayLabel:'병사'};
  const rows=[row,{...row,sheetSource:'baseline'},{...row,path:'other.png'}];
  const next=refreshSheetHash(rows,'assets',{path:row.path,imageSha256:'new'});
  assert.deepEqual(next[0],{...row,sha256:'new'});
  assert.notEqual(sheetThumbnailUrl('assets',row,1),sheetThumbnailUrl('assets',next[0],1));
  assert.equal(next[1],rows[1]);
  assert.equal(next[2],rows[2]);
});

test('카드 크기는 저장한 프레임 기준으로 중복을 빼고 갱신한다',()=>{
  const row={path:'sheet.png',sheetSource:'assets',frameSizes:[[256,256]]};
  assert.equal(frameSizeLabel(row.frameSizes),'프레임 256 × 256 px');
  const frames=[195,195,128].map(width=>({rect:{width,height:256}}));
  const [next]=refreshSheetHash([row],'assets',{path:row.path,imageSha256:'new',animation:{frames}});
  assert.equal(frameSizeLabel(next.frameSizes),'프레임 195 × 256 px 외 1종');
  assert.equal(frameSizeLabel([]),'프레임 크기 미확인');
});

test('카드 GIF는 재검색 때 재사용하고 좌표만 바뀌어도 교체한다',()=>{
  const row={path:'sheet.png',sheetSource:'assets',sha256:'same',previewKey:'one'};
  const url=sheetThumbnailUrl('assets',row,1);
  assert.equal(url,sheetThumbnailUrl('assets',row,2));
  const [updated]=refreshSheetHash([row],'assets',{path:row.path,imageSha256:'same',previewKey:'two'});
  assert.notEqual(url,sheetThumbnailUrl('assets',updated,2));
});
