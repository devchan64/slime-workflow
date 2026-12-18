// GUI와 동일한 레이어 짝짓기, 깊이 정렬, 순서 브러시를 사용한다.
import {readFileSync} from "node:fs";
import {pairLayers,composePixels} from "../../../gui/seeThroughMerge.mjs";

import {restoreLayer} from "../../../gui/seeThroughPath.mjs";

const {color,depth,stack,visible,source}=JSON.parse(readFileSync(0,"utf8"));
const layers=pairLayers(color,depth).map(({png,depthPng,...layer})=>({
  ...layer,rgba:Buffer.from(png,"base64"),depth:Buffer.from(depthPng,"base64")
}));
if(stack?.restores?.length){
  const input=Buffer.from(source,"base64");
  stack.restores.forEach((patch,i)=>{
    const layer=restoreLayer(input,color.width,color.height,patch,i);
    if(!layer)throw new Error("빈 복원 영역");
    layers.push(layer);
  });
}
const pixels=composePixels(color.width,color.height,layers,layers.flatMap((_,i)=>!visible || visible[i]?[i]:[]),false,stack);
process.stdout.write(Buffer.from(pixels.buffer));
