import test from 'node:test';
import assert from 'node:assert/strict';
import {readBillboardPage,validBillboardCatalogPage,billboardCategoryLabel} from '../../gui/billboardCatalogPage.mjs';

test('빌보드 페이지의 표시 내용과 페이지 경계를 확인한다',()=>{
  const request={offset:0,limit:10};
  const asset={id:'tree',name:'나무',category:'vegetation',modeling:{purpose:'배경'},maps:[{map:'field',source_path:'field.yaml',occurrences:1}]};
  const page={offset:0,limit:10,total:1,next_offset:null,items:[asset]};
  assert.equal(validBillboardCatalogPage(page,request),true);
  for(const invalid of [
    {...page,next_offset:10}, {...page,total:2}, {...page,offset:10},
    {...page,items:[{...asset,modeling:{purpose:{}}}]},
    {...page,items:[{...asset,maps:[{map:'field',source_path:'field.yaml',occurrences:{}}]}]},
    {...page,total:2,items:[asset,asset]},
  ])assert.equal(validBillboardCatalogPage(invalid,request),false);
  assert.equal(validBillboardCatalogPage({offset:10,limit:10,total:1,next_offset:null,items:[]},{offset:10,limit:10}),true);
});

test('알 수 없는 분류와 객체 기본 속성을 안전하게 표시한다',()=>{
  const categories={vegetation:'식생'};
  assert.equal(billboardCategoryLabel(categories,'vegetation'),'식생');
  assert.equal(billboardCategoryLabel(categories,'__proto__'),'분류 확인 불가');
});

function catalogPart({offset,limit},total){
  const items=Array.from({length:Math.min(limit,total-offset)},(_,i)=>({
    id:'asset-'+(offset+i),name:'나무',category:'vegetation',modeling:{},maps:[]
  }));
  return {revision:'a'.repeat(64),storage:'database',items,offset,limit,total,next_offset:offset+limit<total?offset+limit:null};
}

test('12·24·48개 보기에서 서버 한도와 검색 조건, 마지막 페이지 경계를 지킨다',async()=>{
  for(const limit of [12,24,48]){
    for(const count of [0,1,24,25,43,48,49,235]){
      const offset=48,request={limit,offset,query:'나무',category:'vegetation'},calls=[];
      const result=await readBillboardPage(request,async part=>{
        calls.push(part);
        return catalogPart(part,offset+count);
      });
      assert.deepEqual(result,catalogPart(request,offset+count));
      assert.deepEqual(calls,limit===48 && count>24
        ? [{...request,limit:24},{...request,offset:72,limit:24}]
        : [{...request,limit:Math.min(limit,24)}]);
    }
  }
});

test('두 번째 구간의 중복·버전 변경·오류는 불완전한 48개 목록으로 표시하지 않는다',async()=>{
  for(const change of [
    page=>{page.items[0].id='asset-0';},
    page=>{page.revision='b'.repeat(64);},
    page=>{page.total++;},
    page=>{page.storage='files';},
    ()=>{throw new Error('요청 실패');}
  ]){
    await assert.rejects(readBillboardPage({offset:0,limit:48},async part=>{
      const page=catalogPart(part,100);
      if(part.offset)change(page);
      return page;
    }),/목록|요청 실패/);
  }
});
