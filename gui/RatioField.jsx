import React, {useId} from "react";

function adjustedValue(value,direction,min,max,increment,positive){
  if(String(value).trim()==="" || !Number.isFinite(Number(value)) || Number(value)<min || Number(value)>max)return null;
  if(positive && (Number(value)<=0 || (direction<0 && Number(value)<=increment)))return null;
  const next=Math.min(max,Math.max(min,Number(value)+direction*increment));
  return String(Number(next.toPrecision(15)));
}

export function DecimalStepField({label,value,onChange,invalid,description,children,name,inputRef,min,max,increment,unit="",positive=false,required=true}){
  const inputId=useId(), hintId=inputId+"-help";
  const decrease=adjustedValue(value,-1,min,max,increment,positive),increase=adjustedValue(value,1,min,max,increment,positive);
  return <div className="ratio-input-field">
    <label htmlFor={inputId}>{label}</label>
    <div className="number-control">
      <span className="number-value"><input id={inputId} ref={inputRef} name={name} type="number" min={min} max={max} step="any" required={required} value={value}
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
