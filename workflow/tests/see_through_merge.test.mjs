import test from "node:test";
import assert from "node:assert/strict";
import {currentMerge,mergeIndices,composePixels,pairLayers,moveLayer,originalStack} from "../../gui/seeThroughMerge.mjs";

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

test("moving a layer overrides depth in its footprint only and is reversible",()=>{
  const pants=layer([255,0,0],[10,10]),boots=layer([0,0,255],[200,200]);
  const layers=[pants,boots,layer([0,255,0],[2],0)];
  boots.rgba[3]=0;
  const original=originalStack(layers);
  const moved=moveLayer(original,1,1);
  assert.deepEqual(moved.order,[2,0,1]);
  const raised=moveLayer(moved,1,-1);
  assert.deepEqual(raised.order,[2,1,0]);
  const render=(stack,indices=[0,1,2],depth=false)=>[...composePixels(2,1,layers,indices,depth,stack)];
  assert.deepEqual(render(original),[0,255,0,255,255,0,0,255]);
  assert.deepEqual(render(raised),[0,255,0,255,0,0,255,255]);
  assert.deepEqual(render(raised,[1,0]),[255,0,0,255,0,0,255,255]);
  assert.deepEqual(render(raised,[0,1],true),[10,10,10,255,200,200,200,255]);
  assert.deepEqual(render(raised,[0]),[255,0,0,255,255,0,0,255]);
  assert.deepEqual(render(originalStack(layers)),render(original));
});

test("movement uses original IDs across page boundaries and stops at both ends",()=>{
  const stack=originalStack(Array.from({length:16}));
  assert.equal(moveLayer(stack,15,-1),stack);
  assert.equal(moveLayer(stack,0,1),stack);
  const moved=moveLayer(stack,7,-1);
  assert.deepEqual(moved.order.slice(7,9),[7,8]);
  assert.deepEqual(stack.order.slice(7,9),[8,7]);
});

test("brush moves just the target locally, respecting depth view, hiding, and erase",()=>{
  const layers=[layer([255,0,0],[150,150,150]),layer([0,255,0],[90,90,90]),layer([0,0,255],[10,10,10])];
  const base=originalStack(layers);
  const stroke=value=>({points:[[1.5,.5]],radius:.6,value});
  const painted={...base,strokes:[stroke(1)]};
  const render=(s,ids=[0,1,2],depth=false)=>[...composePixels(3,1,layers,ids,depth,s)];
  assert.deepEqual(render(painted),[0,0,255,255,255,0,0,255,0,0,255,255]);
  assert.equal(render(painted,[0,1],true)[4],150);
  assert.deepEqual(render(painted,[1,2]),render(base,[1,2]));
  assert.equal(render({...base,strokes:[stroke(-3)]})[5],255);
  assert.deepEqual(render({...base,strokes:[stroke(1),stroke(0)]}),render(base));
  assert.equal(render(moveLayer(painted,2,1))[4],255);
  layers[0].rgba[7]=0;
  assert.deepEqual(render(painted),render(base));
});

test("brush fills fast drags continuously and clips at the image boundary",()=>{
  const layers=[layer([255,0,0],Array(8).fill(200)),layer([0,0,255],Array(8).fill(0))];
  const stack={...originalStack(layers),strokes:[{points:[[-10,.5],[5,.5]],radius:1,value:1}]};
  assert.deepEqual([...composePixels(8,1,layers,[0,1],false,stack)].filter((_,i)=>i%4===0),[255,255,255,255,255,255,0,0]);
});

test("preview follows the latest merge until selection, brush, order or view changes",()=>{
  const visible=[true,false,true],stack={order:[2,1,0],strokes:[]};
  for(const scope of ["selected","all"]){
    const result={visible,stack,depthView:false,indices:mergeIndices(visible,scope)};
    assert.equal(currentMerge(result,visible,stack,false),result);
    assert.equal(currentMerge(result,[...visible],stack,false),null);
    assert.equal(currentMerge(result,visible,{...stack,strokes:[{}]},false),null);
    assert.equal(currentMerge(result,visible,{...stack,order:[0,1,2]},false),null);
    assert.equal(currentMerge(result,visible,stack,true),null);
  }
  const hidden=visible.map(()=>false);
  const full={visible:hidden,stack,depthView:false,indices:mergeIndices(hidden,"all")};
  assert.deepEqual(currentMerge(full,hidden,stack,false).indices,[0,1,2]);
  assert.equal(currentMerge(null,hidden,stack,false),null);
});

test("pattern uses hidden raw source, fixed origin, erased mask and immutable PSD",()=>{
  const src=layer([80,0,0],[10,20],1);
  src.rgba[4]=120;
  const dst=layer([0,90,0],[50],5);
  const layers=[src,dst].map(l=>({...l,rgba:Uint8ClampedArray.from(l.rgba),depth:Uint8ClampedArray.from(l.depth)}));
  const original=structuredClone(layers);
  const stroke=(x,value=1)=>({points:[[x+.5,.5]],value,radius:1});
  const patch={source:0,target:1,size:2,pick:[2,0],feather:0,strokes:[stroke(1),stroke(2),stroke(3),stroke(4,0)]};
  const stack={...originalStack(layers),patterns:[patch]};
  const render=s=>composePixels(6,1,layers,[1],false,s);
  const pixels=render(stack);
  assert.deepEqual([...pixels.filter((_,i)=>i%4===0)],[80,120,120,0,0,0]);
  assert.equal(pixels[4*4+3],0);
  assert.equal(pixels[5*4+1],90);
  assert.deepEqual(render(JSON.parse(JSON.stringify(stack))),pixels);
  assert.deepEqual(layers,original);
  assert.deepEqual(composePixels(6,1,layers,[0],false,stack),composePixels(6,1,layers,[0]));
  patch.feather=4;
  assert.equal(render(stack)[7],255);
  patch.strokes.push(stroke(5));
  assert.equal(render(stack)[20],24);
  assert.equal(render(stack)[21],72);
});
