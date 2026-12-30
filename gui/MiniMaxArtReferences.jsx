import React from "react";
import ReferenceImageInput from "./ReferenceImageInput.jsx";
import {maximumArtReferences} from "./generationProposalIds.mjs";
import {describeArtReference, inspectArtReference, maximumArtBytes} from "./minimaxArtReference.mjs";

export default function MiniMaxArtReferences({files, setFiles, onSelectionStart, setChecking, disabled}) {
  // 마지막 빈 칸만 추가 입력으로 사용해 프롬프트와 요청의 그림 번호를 일치시킨다.
  const slots = files.length < maximumArtReferences ? [...files, null] : files;
  function replaceArtReference(index, file) {
    setFiles(previous => {
      const next = previous.slice();
      if (file) next[index] = file;
      else next.splice(index, 1);
      return next;
    });
  }
  return <>
    <p className="generator-group-help">불투명 RGB/RGBA PNG 1~{maximumArtReferences}장 · 종횡비 1:4~4:1. 원본을 보내면 모델이 짧은 변을 2048px로 맞춥니다. 출력 해상도는 따로 선택하세요.</p>
    <p className="generator-group-help">원화의 외형과 구도를 참고해 무음 영상을 만듭니다. 첫·마지막 자세는 고정되지 않습니다. 원화가 많으면 GPU 메모리 사용량이 늘어납니다.</p>
    {slots.map((file, index) => <ReferenceImageInput key={index} label={describeArtReference(file, index)}
      accept="image/png" maxBytes={maximumArtBytes} source={file} disabled={disabled}
      onSelectionStart={onSelectionStart} validate={inspectArtReference}
      onChange={selected => replaceArtReference(index, selected)}
      onCheckingChange={checking => setChecking(previous => ({...previous, [index]: checking}))}/>)}
  </>;
}
