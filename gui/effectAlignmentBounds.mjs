// 대상 영역은 인덱스가 없고 프레임은 0부터 시작한다. 오류 표시와 입력란이 같은 그룹을 사용한다.
export function rectangleGroup(index) {
  return index === undefined ? "target" : `frame:${index}`;
}

export function effectAlignmentBoundsIssue(alignment){
  const validate=(row,label)=>{
    if(!Array.isArray(row) || row.length!==4)return {message:`${label}: 좌표 4개가 필요합니다.`};
    const values=row.map(value=>typeof value==="number" ? value : typeof value==="string" && value.trim() ? Number(value) : NaN);
    const names=["왼쪽","위쪽","오른쪽","아래쪽"];
    for(let index=0;index<4;index++)if(!Number.isFinite(values[index]) || values[index]<0 || values[index]>1)return {indices:[index],message:`${label} · ${names[index]}: 0~1 사이 숫자를 입력하세요.`};
    const pairs=[[0,2],[1,3]].filter(([start,end])=>values[start]>=values[end]);
    if(pairs.length)return {indices:pairs.flat(),message:`${label}: ${pairs.map(([start,end])=>names[start]+" < "+names[end]).join(", ")}이어야 합니다.`};
    return "";
  };
  const targetError=validate(alignment?.target,"대상 영역");
  if(targetError)return {group:rectangleGroup(),...targetError};
  if(!Array.isArray(alignment.frames) || alignment.frames.length!==8)return {group:null,message:"프레임 영역은 8개가 필요합니다."};
  for(let index=0;index<alignment.frames.length;index++){
    const error=validate(alignment.frames[index],`프레임 ${index+1}`);
    if(error)return {group:rectangleGroup(index),...error};
  }
  return null;
}

export function effectAlignmentBoundsError(alignment){return effectAlignmentBoundsIssue(alignment)?.message || "";}

export function checkAlignmentForSave(values){
  const alignment={...values,target:values.target.map(Number),alpha:Number(values.alpha),
    frames:values.frames.map(row=>row.map(value=>Math.round(Number(value)*100)/100))};
  const originalIssue=effectAlignmentBoundsIssue(values);
  const issue=originalIssue || effectAlignmentBoundsIssue(alignment);
  if(!issue)return {alignment,issue:null};
  const precision=originalIssue ? "" : " 프레임 좌표는 소수 둘째 자리로 저장됩니다.";
  return {alignment,issue:{...issue,message:issue.message+precision+" 저장하지 않았습니다."}};
}
