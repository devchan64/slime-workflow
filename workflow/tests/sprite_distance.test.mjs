import test from 'node:test';
import assert from 'node:assert/strict';
import {battleFrontGuide} from '../../gui/battleFrontGuide.mjs';
import {silhouetteReference} from '../../gui/spriteSilhouette.mjs';

test('automatic distances, manual edits and mirrored approach',()=>{
  const guide=(inputs,start=0,end=200)=>battleFrontGuide(start,end,100,[30,40],inputs);
  assert.equal(guide([]).travel,100);
  assert.equal(guide(['',undefined]).travel,100);
  assert.deepEqual(guide(['40','35']),{shifts:[10,5],travel:95});
  assert.deepEqual(guide(['40','35'],200,0),{shifts:[-10,-5],travel:95});
  assert.equal(guide([300,40]).travel,0);
  assert.equal(guide([-200,40]).travel,200);
});
test('alpha silhouette uses the feet and excludes faint residue and solid cells',()=>{
  const pixels=new Uint8ClampedArray(8*16*4);
  const measure=()=>silhouetteReference(pixels,8,16);
  assert.equal(measure(),null);
  for(const [x,y] of [[0,2],[1,12],[4,13]])pixels[(y*8+x)*4+3]=255;
  pixels[pixels.length-1]=8;
  assert.deepEqual(measure(),{anchor:{x:3,y:13},headY:2});
  pixels.fill(255);
  assert.equal(measure(),null);
});
