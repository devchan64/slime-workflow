import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import React,{useEffect,useId,useRef,useState} from "react";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import ActionButton from "./ActionButton.jsx";
import {managementCommand} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import {readLocalImageBase64} from "./readLocalImage.mjs";

export default function BuildingImageReplacement({building,generation,selectedImageUrl,disabledReason,setBusy,onReplaced}){
  const [replacementReview,setReplacementReview]=useState(null);
  const [replacementError,setReplacementError]=useState("");
  const [replacementStatus,setReplacementStatus]=useState("");
  const [loadedImages,setLoadedImages]=useState({});
  const replacementFileInput=useRef(null),activeReplacementRequest=useRef(null);
  const replacementHelpId=useId();
  useEffect(()=>()=>activeReplacementRequest.current?.abort(),[]);

  function clearReplacementReview(){
    setReplacementReview(null);
    setReplacementError("");
    setLoadedImages({});
  }

  async function requestBuildingReplacement(saveReviewedImage){
    if(disabledReason || activeReplacementRequest.current)return;
    const candidateImageFile=replacementFileInput.current.files[0];
    if(!candidateImageFile?.size || candidateImageFile.size>16*1024*1024){
      setReplacementError("16 MiB 이하의 투명 PNG를 선택하세요.");
      return;
    }
    const replacementController=new AbortController();
    activeReplacementRequest.current=replacementController;
    const replacementTimeout=setTimeout(()=>replacementController.abort(),90000);
    setBusy(true);
    setReplacementError("");
    setReplacementStatus(saveReviewedImage ? "원본을 백업하고 교체하는 중입니다." : "후보 이미지와 사용처를 확인하는 중입니다.");
    try{
      const replacementOptions={signal:replacementController.signal};
      const imageBase64=saveReviewedImage ? replacementReview.imageBase64 : await readLocalImageBase64(candidateImageFile,replacementOptions);
      const replacementPayload={texture:building.texture,imageBase64};
      if(saveReviewedImage)replacementPayload.reviewSha256=replacementReview.reviewSha256;
      const replacementCommandId = saveReviewedImage
        ? managementCommandIds.buildingReplace
        : managementCommandIds.buildingReplacePreview;
      const replacementResult = await managementCommand(
        managementServiceIds.mapAssets, replacementCommandId, replacementPayload, replacementOptions,
      );
      if(replacementResult?.texture!==building.texture || replacementResult.generation!==generation ||
          replacementResult.before?.sha256!==building.imageSha256 || !/^[a-f0-9]{64}$/.test(replacementResult.reviewSha256) ||
          !replacementResult.after?.sha256 || !Array.isArray(replacementResult.maps)){
        throw new Error("대상 정보가 달라졌습니다. 건물 목록을 다시 읽으세요.");
      }
      if(saveReviewedImage){
        if(replacementResult.saved !== true || replacementResult.reviewSha256!==replacementReview.reviewSha256 ||
           replacementResult.after.sha256!==replacementReview.after.sha256)throw new Error("교체 응답을 확인할 수 없습니다.");
        clearReplacementReview();
        onReplaced(replacementResult);
      }else{
        setLoadedImages({});
        setReplacementReview({...replacementResult,imageBase64});
      }
    }catch(replacementProblem){
      clearReplacementReview();
      setReplacementError((saveReviewedImage ? "다시 저장하기 전에 건물 목록을 다시 읽고 적용 상태를 확인하세요. " : "")+
        (replacementController.signal.aborted ? "요청이 중단되었습니다." : requestErrorMessage(replacementProblem)));
    }finally{
      clearTimeout(replacementTimeout);
      activeReplacementRequest.current=null;
      setReplacementStatus("");
      setBusy(false);
    }
  }

  return <GeneratorSectionCard title="이미지 교체" summary={replacementStatus || (replacementError ? "확인 필요" : "현재 ID 유지")}>
    <p id={replacementHelpId}>투명 PNG · 한 변 최대 512px · 최대 16 MiB. 앵커와 표시 속성을 유지하고 사용 중인 모든 배치에 적용합니다.</p>
    <label>교체할 이미지<input ref={replacementFileInput} type="file" accept="image/png" aria-describedby={replacementHelpId}
      disabled={Boolean(disabledReason)} onChange={clearReplacementReview}/></label>
    {replacementStatus && <p role="status">{replacementStatus}</p>}
    {replacementError && <p role="alert">{replacementError}</p>}
    {!replacementReview ? <ActionButton reasons={[disabledReason]} onClick={()=>requestBuildingReplacement(false)}>교체 전후 비교</ActionButton> :
      <>
        <div className="ui-option-grid building-image-comparison">
          {[["before","현재",selectedImageUrl],["after","교체 후보","data:image/png;base64,"+replacementReview.imageBase64]].map(([imageKey,imageLabel,imageSource])=>
            <figure key={imageKey}>
              <figcaption>{imageLabel} · {replacementReview[imageKey].width}×{replacementReview[imageKey].height} px</figcaption>
              <img src={imageSource} alt={building.texture+" "+imageLabel}
                onLoad={()=>setLoadedImages(previousImages=>({...previousImages,[imageKey]:true}))}
                onError={()=>setReplacementError("비교 이미지를 불러오지 못했습니다. 취소 후 다시 확인하세요.")}/>
              <small>SHA-256 · {replacementReview[imageKey].sha256}</small>
            </figure>)}
        </div>
        <p>{building.texture} · {replacementReview.maps.length}곳 {Array.from(new Set(replacementReview.maps.map(currentMapUsage=>currentMapUsage.map))).join(", ")}</p>
        {(replacementReview.before.width!==replacementReview.after.width || replacementReview.before.height!==replacementReview.after.height) &&
          <p role="alert">이미지 크기가 달라집니다. 교체 후 타일 격자에서 기단과 앵커를 확인하세요.</p>}
        <p>현재 PNG와 등록 정보를 백업합니다. {replacementReview.frontendLock ? "프런트엔드 잠금도 함께 갱신합니다." : "갱신할 프런트엔드 잠금 항목이 없습니다."}</p>
        <div className="ui-action-row">
          <ActionButton variant="primary" reasons={[disabledReason,replacementError,(!loadedImages.before || !loadedImages.after) && "두 이미지가 표시된 후 교체할 수 있습니다."]} onClick={()=>requestBuildingReplacement(true)}>이 이미지로 교체</ActionButton>
          <button type="button" disabled={Boolean(replacementStatus)} onClick={()=>{replacementFileInput.current.value="";clearReplacementReview();}}>취소</button>
        </div>
      </>}
  </GeneratorSectionCard>;
}
