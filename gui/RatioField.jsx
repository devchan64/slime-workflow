import React, {useId} from "react";

import {numberInputWidth} from "./numberInputWidth.mjs";

function adjustedValue(value,direction,min,max,increment,positive,inputStep){
  if(String(value).trim()==="" || !Number.isFinite(Number(value)) || Number(value)<min || Number(value)>max)return null;
  if(positive && (Number(value)<=0 || (direction<0 && Number(value)<=increment)))return null;
  let candidate=Number(value)+direction*increment;
  if(inputStep!=="any"){
    const position=Number(((Number(value)-min)/inputStep).toPrecision(15));
    const index=direction>0 ? Math.floor(position)+1 : Math.ceil(position)-1;
    candidate=min+index*inputStep;
  }
  const next=Math.min(max,Math.max(min,candidate));
  return String(Number(next.toPrecision(15)));
}

export function DecimalStepField({label,value,onChange,invalid,description,children,name,inputRef,min,max,increment,unit="",positive=false,required=true,inputStep="any",decimalPlaces}){
  const inputId=useId(), hintId=inputId+"-help";
  const decrease=adjustedValue(value,-1,min,max,increment,positive,inputStep),increase=adjustedValue(value,1,min,max,increment,positive,inputStep);
  return <div className="ratio-input-field">
    <label htmlFor={inputId}>{label}</label>
    <div className="number-control" style={{"--number-content-width":numberInputWidth(min,max,increment,decimalPlaces,value)}}>
      <span className="number-value"><input id={inputId} ref={inputRef} name={name} type="number" min={min} max={max} step={inputStep} required={required} value={value}
      aria-invalid={invalid || undefined} aria-describedby={[hintId,description].filter(Boolean).join(" ")}
      onChange={event=>onChange(event.target.value)} onKeyDown={event=>{
        if(event.key!=="ArrowUp" && event.key!=="ArrowDown")return;
        event.preventDefault();
        const next=event.key==="ArrowUp" ? increase : decrease;
        if(next!==null)onChange(next);
      }}/>{unit && <span aria-hidden="true">{unit}</span>}</span>
      <button type="button" aria-label={label+" "+increment+unit+" 감소"} disabled={decrease===null || Number(value)<=min} onClick={()=>onChange(decrease)}>−</button>
      <button type="button" aria-label={label+" "+increment+unit+" 증가"} disabled={increase===null || Number(value)>=max} onClick={()=>onChange(increase)}>+</button>
    </div>
    <small id={hintId}>{positive ? "0 초과 "+max+" 이하" : min+"~"+max+unit} · {increment}{unit}씩 조정</small>
    {children}
  </div>;
}

export default function RatioField({positive=false,...props}){
  return <DecimalStepField {...props} min={positive ? Number.MIN_VALUE : 0} max={1} increment={0.01} positive={positive}/>;
}
