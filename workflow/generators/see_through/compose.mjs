// GUI와 동일한 레이어 짝짓기, 깊이 정렬, 순서 브러시를 사용한다.
import {readFileSync} from "node:fs";
import {pairLayers,composePixels} from "../../../gui/seeThroughMerge.mjs";

const {color,depth,stack}=JSON.parse(readFileSync(0,"utf8"));
const layers=pairLayers(color,depth).map(({png,depthPng,...layer})=>({
  ...layer,rgba:Buffer.from(png,"base64"),depth:Buffer.from(depthPng,"base64")
}));
const pixels=composePixels(color.width,color.height,layers,layers.map((_,i)=>i),false,stack);
process.stdout.write(Buffer.from(pixels.buffer));
