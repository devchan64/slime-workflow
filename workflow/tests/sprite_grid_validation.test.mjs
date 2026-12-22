import {test} from 'node:test';
import assert from 'node:assert/strict';
import {canReuseBaselineImage,markedGifRange,invalidSpriteGrid,invalidSpriteGridCount,invalidSpriteFrameRange,spriteFrameIssue,spriteFrameFieldIssues,spriteOutputSizeIssues,alignedSpriteSizeExceeded,packedSpriteColumnCount} from '../../gui/spriteGridValidation.mjs';

test('분할 행과 열은 양의 정수이며 셀과 전체 프레임 제한을 지킨다',()=>{
 for(const value of ['',null,0,1.5,129])assert.equal(invalidSpriteGridCount(value),true);
 for(const value of [1,'4',128])assert.equal(invalidSpriteGridCount(value),false);
 assert.equal(invalidSpriteGrid('16','8',{width:16,height:8}),false);
 assert.equal(invalidSpriteGrid('17','8',{width:17,height:8}),true);
 assert.equal(invalidSpriteGrid('5','2',{width:4,height:2}),true);
 assert.equal(invalidSpriteGrid('4','2',null),true);
});

test('출력 시트와 GIF는 각각 서버의 픽셀 제한을 따른다',()=>{
 const frame=(width,height,anchorX=0,anchorY=0)=>({x:0,y:0,width,height,anchorX,anchorY});
 assert.deepEqual(spriteOutputSizeIssues([frame(8192,6144)],1),[]);
 assert.equal(spriteOutputSizeIssues([frame(8192,6145)],1).length,1);
 assert.equal(spriteOutputSizeIssues([frame(3000,1000),frame(1000,3000),frame(1000,1000)],2).length,0);
 assert.equal(spriteOutputSizeIssues([frame(5000,3000),frame(3000,5000),frame(3000,4000)],2).length,1);
 assert.equal(alignedSpriteSizeExceeded([frame(8192,6144)],128),false);
 assert.equal(alignedSpriteSizeExceeded([frame(8192,6145)],1),true);
 const padded=[frame(3000,3000),frame(3000,3000,2999,2999)];
 assert.deepEqual(spriteOutputSizeIssues(padded,2),[]);
 assert.equal(alignedSpriteSizeExceeded(padded,2),true);
 const frames=Array.from({length:4},()=>frame(4000,4000,0,0));
 assert.equal(spriteOutputSizeIssues(frames,4,true).length,1);
 assert.equal(spriteOutputSizeIssues(frames.slice(0,1),4,true).length,0);
 const aligned=[frame(5200,5000,0,0),frame(5200,5000,5199,4999)];
 assert.equal(spriteOutputSizeIssues(aligned,4,true).length,2);
});


test('GIF 범위는 1부터 전체 프레임까지의 순서 있는 정수다',()=>{
 for(const pair of [['',8],[1,''],[0,8],[1,9],[5,4],[1.5,8]])assert.equal(invalidSpriteFrameRange(...pair,8),true);
 for(const pair of [[1,8],['4','4']])assert.equal(invalidSpriteFrameRange(...pair,8),false);
 assert.equal(invalidSpriteFrameRange(1,1,0),true);
});


test('프레임 크롭과 앵커는 서버가 허용하는 형식과 범위를 따른다',()=>{
 const frame={x:0,y:0,width:10,height:20,anchorX:5,anchorY:19};
 assert.equal(spriteFrameIssue(frame),'');
 for(const changed of [{width:0},{x:1.5},{anchorX:Infinity},{anchorY:16777217},{height:''}])assert.ok(spriteFrameIssue({...frame,...changed}));
});


test('크기 오류는 관련 없는 좌표를 표시하지 않고 유효한 크기에서 앵커 범위를 검사한다',()=>{
 const row={x:0,y:0,width:10,height:20,anchorX:5,anchorY:19};
 assert.deepEqual(Object.keys(spriteFrameFieldIssues({...row,width:0})),['width']);
 assert.deepEqual(Object.keys(spriteFrameFieldIssues({...row,width:5})),[]);
 assert.deepEqual(Object.keys(spriteFrameFieldIssues({...row,x:1.5,anchorY:20})),['x']);
 assert.equal(spriteFrameIssue({...row,anchorX:-5,anchorY:30}),'');
});

test('원본 패킹의 열 수는 마지막 줄이 짧아도 복원하고 불규칙한 배치는 제외한다',()=>{
 const rect=(x,y,width,height)=>({rect:{x,y,width,height}});
 const frames=[rect(0,0,3,2),rect(3,0,4,5),rect(0,5,2,1)];
 assert.equal(packedSpriteColumnCount(frames),2);
 assert.equal(packedSpriteColumnCount(frames.slice(0,2)),2);
 assert.equal(packedSpriteColumnCount([...frames.slice(0,2),rect(1,5,2,1)]),undefined);
 assert.equal(packedSpriteColumnCount([rect(0,1,1,1)]),undefined);
});

test('정지 프레임으로 GIF 양 끝을 지정하고 잘못된 범위는 한 프레임으로 복구한다',()=>{
  assert.deepEqual(markedGifRange("1","16",16,"first",2),[2,16]);
  assert.deepEqual(markedGifRange("2","16",16,"last",3),[2,3]);
  assert.deepEqual(markedGifRange(2,3,16,"first",4),[4,4]);
  assert.deepEqual(markedGifRange(2,3,16,"last",1),[1,1]);
  assert.deepEqual(markedGifRange("",3,16,"last",2),[2,2]);
  assert.deepEqual(markedGifRange(3,3,16,"all"),[1,16]);
  assert.deepEqual(markedGifRange(1,1,1,"first",1),[1,1]);
});

test('73프레임 베이스라인의 앵커 변경은 출력 픽셀 한도와 독립적이다',()=>{
 const rows=Array.from({length:73},(_,i)=>({x:i%8*1024,y:Math.floor(i/8)*1024,width:1024,height:1024,anchorX:357,anchorY:956}));
 const original={source:"baseline",layout:{columns:8},animation:{frames:rows.map(rect=>({rect:{...rect}}))}};
 assert.ok(spriteOutputSizeIssues(rows,8).length);
 assert.equal(canReuseBaselineImage(original,rows,8),true);
 assert.equal(canReuseBaselineImage(original,rows,4),false);
 rows[64].x++;
 assert.equal(canReuseBaselineImage(original,rows,8),false);
});
