import React from "react";

function adjustedValue(value,direction,min,max,increment,positive){
  if(String(value).trim()==="" || !Number.isFinite(Number(value)) || Number(value)<min || Number(value)>max)return null;
  if(positive && (Number(value)<=0 || (direction<0 && Number(value)<=increment)))return null;
  const next=Math.min(max,Math.max(min,Number(value)+direction*increment));
  return String(Number(next.toPrecision(15)));
}

export function DecimalStepField({label,value,onChange,invalid,description,children,name,inputRef,min,max,increment,positive=false,required=true}){
  const decrease=adjustedValue(value,-1,min,max,increment,positive),increase=adjustedValue(value,1,min,max,increment,positive);
  return <div className="ratio-input-field">
    <label>{label}<input ref={inputRef} name={name} type="number" min={min} max={max} step="any" required={required} value={value}
      aria-invalid={invalid || undefined} aria-describedby={description}
      onChange={event=>onChange(event.target.value)} onKeyDown={event=>{
        if(event.key!=="ArrowUp" && event.key!=="ArrowDown")return;
        event.preventDefault();
        const next=event.key==="ArrowUp" ? increase : decrease;
        if(next!==null)onChange(next);
      }}/></label>
    <div className="ui-action-row">
      <button type="button" aria-label={label+" "+increment+" 감소"} disabled={decrease===null || Number(value)<=min} onClick={()=>onChange(decrease)}>−{increment}</button>
      <button type="button" aria-label={label+" "+increment+" 증가"} disabled={increase===null || Number(value)>=max} onClick={()=>onChange(increase)}>+{increment}</button>
    </div>
    {children}
  </div>;
}

export default function RatioField({positive=false,...props}){
  return <DecimalStepField {...props} min={positive ? Number.MIN_VALUE : 0} max={1} increment={0.01} positive={positive}/>;
}
