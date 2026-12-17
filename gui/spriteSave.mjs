export function toggleMarker(markers,clipId,frameIndex,type,checked){
  const remaining=markers.filter(item=>item.clipId!==clipId || item.type!==type ||
    (type!=="hurtStart" && item.frameIndex!==frameIndex));
  return checked?[...remaining,{clipId,frameIndex,type}]:remaining;
}

export function sameMarkers(left=[],right=[]){
  const keys=items=>items.map(({clipId,frameIndex,type})=>JSON.stringify([clipId,frameIndex,type])).sort();
  return JSON.stringify(keys(left))===JSON.stringify(keys(right));
}

// The worker publishes after sheet-update returns. Retry reads only.
export async function readSavedSheet(load,saved,signal,wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))){
  if(!saved?.expectedMarkers)return load();
  for(const delay of [0,300,600,1200,2000,3000,4000,5000]){
    if(delay)await wait(delay);
    signal.throwIfAborted();
    const record=await load();
    const matches=saved.metadataSha256
      ? record.metadataSha256===saved.metadataSha256
      : record.metadataSha256!==saved.previousHash;
    if(matches && sameMarkers(record.animation?.markers,saved.expectedMarkers))return record;
  }
  throw new Error("저장 요청을 접수했지만 원장 반영을 확인하지 못했습니다. 저장을 반복하지 말고 원본을 다시 불러오세요.");
}
