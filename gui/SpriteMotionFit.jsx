import React,{useState} from "react";
import {managementCommand} from "./managementCommand.js";
import {measureMotionBounds,fitWalkingMotion} from "./spriteMotionFit.mjs";

async function measureSheetFrames(currentSheetImage,currentFrameRows){
  const currentSheetBitmap=new Image();
  const currentSheetCanvas=document.createElement("canvas");
  const currentCanvasContext=currentSheetCanvas.getContext("2d",{willReadFrequently:true});
  currentSheetBitmap.src="data:image/png;base64,"+currentSheetImage;
  await currentSheetBitmap.decode();
  currentSheetCanvas.width=currentSheetBitmap.width;
  currentSheetCanvas.height=currentSheetBitmap.height;
  currentCanvasContext.drawImage(currentSheetBitmap,0,0);
  return measureMotionBounds(currentFrameRows,({x,y,width,height})=>currentCanvasContext.getImageData(x,y,width,height).data);
}

export default function SpriteMotionFit({original,rows,disabled,referenceHeight,onApply}){
  const [currentFitResult,setCurrentFitResult]=useState(null);
  const [currentFitStatus,setCurrentFitStatus]=useState("");
  const [currentFitBusy,setCurrentFitBusy]=useState(false);
  const currentIdleDirectory=original.path.split("/animations/walk/")[0]+"/animations/idle/";
  async function compareMotionSheets(){
    setCurrentFitBusy(true);setCurrentFitResult(null);setCurrentFitStatus("대기와 걷기 전체 프레임 측정 중…");
    try{
      const currentSearchResult=await managementCommand("character-animation","sheet-search",{query:currentIdleDirectory});
      const matchingIdleSheets=currentSearchResult.items.filter(currentSheetItem=>currentSheetItem.path.startsWith(currentIdleDirectory));
      if(matchingIdleSheets.length!==1)throw Error("같은 인물의 대기 시트를 하나로 특정할 수 없습니다.");
      const currentIdleSheet=await managementCommand("character-animation","sheet-image",{path:matchingIdleSheets[0].path});
      const currentIdleRows=currentIdleSheet.animation.frames.map(({rect,anchor})=>({...rect,anchorY:anchor.y}));
      const [idleFrameBounds,walkFrameBounds]=await Promise.all([measureSheetFrames(currentIdleSheet.image,currentIdleRows),measureSheetFrames(original.image,rows)]);
      const currentFitPlan=fitWalkingMotion(idleFrameBounds,walkFrameBounds,currentIdleSheet.runtimeDimensions.referenceBodyHeight,referenceHeight,original.runtimeDimensions.gameBodyHeight,rows);
      setCurrentFitResult({...currentFitPlan,input:rows,referenceHeight});setCurrentFitStatus("");
    }catch(currentFitError){setCurrentFitStatus(currentFitError.message);}
    finally{setCurrentFitBusy(false);}
  }
  const currentFitPlan=currentFitResult?.input===rows && currentFitResult.referenceHeight===referenceHeight ? currentFitResult : null;
  return <fieldset><legend>대기와 걷기 크기 맞추기</legend>
    <p>전체 프레임의 평균 실루엣과 밑창 위치를 비교합니다. 무기나 장식이 머리·발을 넘으면 직접 확인하세요.</p>
    <button type="button" disabled={disabled||currentFitBusy} onClick={compareMotionSheets}>대기와 걷기 비교</button>
    <span role="status">{currentFitStatus}</span>
    {currentFitPlan && <>
      <p>그림 높이 · 대기 {currentFitPlan.idleAverageHeight.toFixed(2)}px / 걷기 {currentFitPlan.walkHeight.toFixed(2)}px<br/>
      밑창 Y · 대기 {currentFitPlan.idleFootOffset.toFixed(2)}px / 걷기 {currentFitPlan.walkFoot.toFixed(2)}px</p>
      <p>걷기 원본 신체 높이 {currentFitPlan.height.toFixed(2)}px · 모든 앵커 Y 이동 {Number(currentFitPlan.shift.toFixed(2)).toFixed(2)}px</p>
      {Math.abs(currentFitPlan.shift)<0.001 && Math.abs(currentFitPlan.height-referenceHeight)<0.001 ?
        <strong>이미 대기와 일치합니다.</strong> :
        <button type="button" disabled={disabled} onClick={()=>{onApply(currentFitPlan);setCurrentFitStatus("보정 반영됨 · 미리보기 확인 후 저장하세요.");}}>걷기 보정안 반영</button>}
    </>}
  </fieldset>;
}
