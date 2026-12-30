import test from 'node:test';
import assert from 'node:assert/strict';
import {importSamLayer,samPoint,downloadSam} from '../../gui/sam2.mjs';
import {managementServiceIds as services,managementCommandIds as commands} from '../../gui/managementIds.mjs';

test('첫 프레임의 표시 좌표를 원본 픽셀 안으로 제한한다',()=>{
  const target={getBoundingClientRect:()=>({left:10,top:20,width:256,height:128})};
  const point=(x,y)=>samPoint({clientX:x,clientY:y,currentTarget:target},{width:1024,height:512},0);
  assert.deepEqual(point(138,84),[512,256,0]);
  assert.deepEqual(point(266,148),[1023,511,0]);
});

test('같은 영상의 선택 레이어만 교체하고 변경 전 사본과 다른 레이어를 보존한다',()=>{
  const meta={frames:56,source:'aa'};
  const edit={...meta,layers:Array.from({length:56},()=>({person:'body',weapon:'old'}))};
  const result={source:'aa',masks:Array(56).fill('new')};
  const out=importSamLayer(meta,edit,'weapon',result);
  assert.deepEqual(out.layers[55],{person:'body',weapon:'new'});
  assert.equal(edit.layers[55].weapon,'old');
  assert.equal(importSamLayer(meta,null,'protect',result).layers[0].protect,'new');
  assert.throws(()=>importSamLayer(meta,edit,'weapon',{...result,source:'bb'}));
  assert.throws(()=>importSamLayer(meta,edit,'weapon',{...result,masks:[]}));
  assert.throws(()=>importSamLayer(meta,edit,'weapon',{...result,masks:Array(56).fill('x'.repeat(120000))}));
});

test('게이트웨이 명령 및 손상된 ZIP 차단',async()=>{
  assert.equal(services.sam2,'sam2');
  assert.deepEqual([commands.samMasks,commands.samExport,commands.samPreview],['sam-masks','sam-export','sam-preview']);
  await assert.rejects(downloadSam({id:'job',bytes:3,sha256:'abc'},async()=>({data:'',total:3,sha256:'abc'})),/다운로드/);
});
