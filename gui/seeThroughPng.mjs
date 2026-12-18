import {decode,encode} from "fast-png";
import {pairLayers,composePixels} from "./seeThroughMerge.mjs";
import {restoreLayer} from "./seeThroughPath.mjs";

// Canvas premultiplies alpha, losing RGB values used by depth and translucent edges.
function decodePixels(png,width,height){
  const binary=atob(png),bytes=new Uint8Array(binary.length);
  for(let i=0;i<bytes.length;i++)bytes[i]=binary.charCodeAt(i);
  const image=decode(bytes);
  if(image.width!==width || image.height!==height || image.depth!==8 || image.channels!==4)
    throw new Error("RGBA 레이어 형식 또는 크기 불일치");
  return new Uint8ClampedArray(image.data);
}

export function toBase64(bytes){
  let binary="";
  for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
  return btoa(binary);
}

function encodePixels(width,height,rgba){
  const data=new Uint8Array(rgba.buffer,rgba.byteOffset,rgba.byteLength);
  return encode({width,height,data,channels:4,depth:8},{level:1});
}

export function decodeLayers(color,depth){
  return pairLayers(color,depth).map(layer=>{
    const {width,height,png,depthPng}=layer;
    return {...layer,rgba:decodePixels(png,width,height),depth:decodePixels(depthPng,width,height)};
  });
}

export function renderPng(width,height,items,indices,order){
  return encodePixels(width,height,composePixels(width,height,items,indices,false,order));
}

export function expandLayers(document,source,restores){
  if(!restores?.length)return document.layers;
  return document.layers.concat(restores.map((patch,i)=>{
    const layer=restoreLayer(source,document.width,document.height,patch,i);
    if(!layer)throw new Error("빈 복원 레이어");
    return {...layer,png:toBase64(encodePixels(layer.width,layer.height,layer.rgba))};
  }));
}
