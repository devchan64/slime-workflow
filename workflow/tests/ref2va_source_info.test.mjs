import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readVideoInfo} from '../../gui/ref2vaVideoInfo.mjs';

function box(type,...parts){
  const data=Buffer.concat([Buffer.alloc(8),...parts]);
  data.writeUInt32BE(data.length);
  data.write(type,4);
  return data;
}

function sampleMovie(count){
  const header=Buffer.alloc(24),description=Buffer.alloc(44),timing=Buffer.alloc(16);
  header.writeUInt32BE(24000,12);
  description.writeUInt16BE(1024,40);
  description.writeUInt16BE(768,42);
  timing.writeUInt32BE(count,4);
  timing.writeUInt32BE(124,8);
  timing.writeUInt32BE(1000,12);
  const table=box('stbl',box('stsd',description),box('stts',timing));
  const media=box('mdia',box('mdhd',header),box('hdlr',Buffer.alloc(8),Buffer.from('vide')),box('minf',table));
  return Uint8Array.from(box('moov',box('trak',media))).buffer;
}

test('영상 트랙의 프레임 수와 시간 단위에서 평균 FPS를 계산한다',()=>{
  assert.deepEqual(readVideoInfo(sampleMovie(1)),{width:1024,height:768,frames:124,fps:24,seconds:'5.17'});
});

test('길이가 맞지 않는 시간표와 빈 파일에서 규격을 추정하지 않는다',()=>{
  assert.equal(readVideoInfo(sampleMovie(2)),null);
  assert.equal(readVideoInfo(new ArrayBuffer(0)),null);
});
