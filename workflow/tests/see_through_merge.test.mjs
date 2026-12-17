import test from "node:test";
import assert from "node:assert/strict";
import {mergeIndices,composePixels,pairLayers} from "../../gui/seeThroughMerge.mjs";

test("full merge includes hidden layers across pages and preserves selection",()=>{
  const visible=Array.from({length:14},(_,i)=>i===2 || i===13);
  const all=Array.from(visible.keys());
  assert.deepEqual(mergeIndices(visible,"all"),all);
  assert.deepEqual(mergeIndices(visible,"selected"),[2,13]);
  assert.deepEqual(mergeIndices(visible.map(()=>false),"all"),all);
  assert.deepEqual(mergeIndices(visible.map(()=>true),"selected"),all);
});

const layer=(rgb,z,x=0)=>({
  x,y:0,width:z.length,height:1,opacity:1,
  rgba:z.flatMap(()=>[...rgb,255]),depth:z.flatMap(v=>[v,v,v,255])
});

test("nearer pixels win locally, ties use PSD order and selection retains offsets",()=>{
  const layers=[layer([255,0,0],[20,190,100]),layer([0,0,255],[180,10,100])];
  assert.deepEqual([...composePixels(3,1,layers,[1,0])],[255,0,0,255, 0,0,255,255, 0,0,255,255]);
  assert.deepEqual([...composePixels(3,1,layers,[0,1],true)],[20,20,20,255, 10,10,10,255, 100,100,100,255]);
  layers.push(layer([0,255,0],[0],1));
  assert.deepEqual([...composePixels(3,1,layers,[2])],[0,0,0,0, 0,255,0,255, 0,0,0,0]);
});

test("color alpha masks depth rectangles and foreground opacity reveals background",()=>{
  const near=layer([255,0,0],[0,0]),far=layer([0,0,255],[200,200]);
  near.rgba[3]=0;
  near.opacity=0.5;
  assert.deepEqual([...composePixels(2,1,[near,far],[0,1])],[0,0,255,255,128,0,128,255]);
  assert.deepEqual([...composePixels(2,1,[near,far],[0],true)],[0,0,0,0,0,0,0,128]);
});

test("depth matching checks names and bounds, independent of file order",()=>{
  const color={width:2,height:1,layers:[{name:"arm",x:0,y:0,width:1,height:1},{name:"leg",x:1,y:0,width:1,height:1}]};
  const depth={...color,layers:color.layers.map(l=>({...l,png:l.name})).reverse()};
  assert.deepEqual(pairLayers(color,depth).map(l=>l.depthPng),["arm","leg"]);
  depth.layers[0].x=0;
  assert.throws(()=>pairLayers(color,depth));
});
