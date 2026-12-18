import test from "node:test";
import assert from "node:assert/strict";
import {zoomOffset,dragPoint,stepDraft,insertPoint,pathMask,restoreLayer,updateRestore} from "../../gui/seeThroughPath.mjs";
import {composePixels} from "../../gui/seeThroughMerge.mjs";

const node=(x,y)=>[x,y,x,y,x,y];
const box=(a,b,subtract=false)=>({subtract,points:[node(a,a),node(b,a),node(b,b),node(a,b)]});
const patch={dx:0,dy:0,feather:0,white:false,paths:[box(1,7),box(3,5,true)]};

test("union, inner hole and feather never write outside the mask",()=>{
  const paths=[...patch.paths,box(0,2)];
  const mask=pathMask(8,8,paths,0);
  assert.equal(mask[0],1);
  assert.equal(mask[7],0);
  assert.equal(mask[9],1);
  assert.equal(mask[27],0);
  assert.equal(mask.reduce((a,b)=>a+b),35);
  const soft=pathMask(8,8,paths,2);
  assert.ok(soft[0]>0 && soft[0]<1);
  assert.equal(soft[27],0);
  assert.equal(soft[7],0);
});

test("cubic subdivision retains curve and antialiasing",()=>{
  const points=box(1,7).points;
  points[0][5]=6;points[1][3]=6;
  const changed=insertPoint(points,0,4,5);
  assert.equal(changed.length,5);
  const a=pathMask(8,8,[{points}],0),b=pathMask(8,8,[{points:changed}],0);
  assert.ok(a.some(v=>v>0 && v<1));
  assert.ok(a.every((v,i)=>Math.abs(v-b[i])<.05));
});

test("copied RGBA moves independently, respects holes, depth, visibility and order brush",()=>{
  const src=new Uint8ClampedArray(8*8*4).fill(255);
  const restored=restoreLayer(src,8,8,{...patch,dx:1},0);
  assert.equal(restored.x,2);
  assert.equal(restored.y,1);
  const base=z=>({width:8,height:8,x:0,y:0,rgba:new Uint8ClampedArray(64*4).fill(z),depth:new Uint8Array(256).fill(z),opacity:1});
  const layers=[base(12),base(50),restored];
  for(const l of layers.slice(0,2))for(let i=3;i<256;i+=4)l.rgba[i]=255;
  const stack={order:[2,1,0],manual:[]};
  const render=(s,ids=[0,1,2])=>composePixels(8,8,layers,ids,false,s);
  assert.equal(render(stack)[40],255);
  assert.equal(render(stack)[112],12);
  assert.equal(render(stack,[0,1])[40],12);
  assert.equal(render({...stack,strokes:[{points:[[2,1]],radius:2,value:-3}]})[40],12);
  assert.equal(src[0],255);
});

test("delete remaps references and keeps legacy patterns intact",()=>{
  const stack={order:[2,1,0],manual:[1,2],restores:[patch,patch],patterns:[{}],strokes:[{value:-3},{value:2},{value:1}]};
  const next=updateRestore(stack,[true,true,false],0,null);
  assert.deepEqual(next.visible,[true,false]);
  assert.deepEqual(next.stack.order,[1,0]);
  assert.deepEqual(next.stack.manual,[1]);
  assert.deepEqual(next.stack.strokes,[{value:-2},{value:1}]);
  assert.equal(next.stack.patterns,stack.patterns);
  assert.equal(stack.restores.length,2);
});

test("undo closing resumes the pen, redo restores the closed path",()=>{
  const open={paths:[{...box(1,7),open:true}]},undo=[open],redo=[];
  assert.deepEqual(stepDraft(undo,redo,patch),{next:open,mode:"pen"});
  assert.deepEqual(stepDraft(redo,undo,open),{next:patch,mode:"edit"});
  assert.equal(stepDraft(redo,undo,patch),null);
});

test("zoom preserves the anchor after panning and handles move independently with Alt",()=>{
  const scroll=120,anchor=35;
  assert.equal(zoomOffset(zoomOffset(scroll,anchor,4),anchor,.25),scroll);
  const point=dragPoint(node(5,5),{part:"new"},7,6,10,10,false);
  assert.deepEqual(point,[5,5,3,4,7,6]);
  assert.deepEqual(dragPoint(point,{part:"in"},1,2,10,10,true),[5,5,1,2,7,6]);
  assert.deepEqual(dragPoint(point,{part:"node",x:5,y:5},6,4,10,10,false),[6,4,4,3,8,5]);
});

test("GUI PNG roundtrip preserves low alpha RGB and transparent depth",async()=>{
  const {decodeLayers,toBase64}=await import("../../gui/seeThroughPng.mjs");
  const data=new Uint8Array([33,88,123,1,191,33,55,0]);
  const png="iVBORw0KGgoAAAANSUhEUgAAAAIAAAABCAYAAAD0In+KAAAAEUlEQVR4XmNQjKhm3K9ozgAACi0CDWF70U0AAAAASUVORK5CYII=";
  const layer={name:"a",x:0,y:0,width:2,height:1,png:toBase64(Buffer.from(png,"base64"))};
  const doc={width:2,height:1,layers:[layer]};
  const [item]=decodeLayers(doc,doc);
  assert.deepEqual([...item.rgba],[...data]);
  assert.deepEqual([...item.depth],[...data]);
});

test("re-edit replaces the restored layer in place without changing the previous snapshot",()=>{
  const added=updateRestore({order:[0],manual:[]},[true],0,patch);
  const reordered={...added.stack,order:[0,1]};
  const edited=updateRestore(reordered,added.visible,0,{...patch,dx:3});
  assert.deepEqual(edited.stack.order,[0,1]);
  assert.equal(edited.stack.restores.length,1);
  assert.equal(edited.stack.restores[0].dx,3);
  assert.equal(added.stack.restores[0].dx,0);
});
