export function validFrontDistance(value){
  return String(value).trim()!=='' && Number.isFinite(Number(value)) && Math.abs(Number(value))<=3840;
}

export function battleFrontGuide(start,end,approach,automatic,inputs){
  const direction=Math.sign(end-start);
  const [attack,target]=automatic.map((value,index)=>{
    const input=inputs[index];
    return validFrontDistance(input)?Number(input)-value:0;
  });
  return {shifts:[direction*attack,-direction*target],
    travel:Math.min(Math.abs(end-start),Math.max(0,approach-attack-target))};
}
