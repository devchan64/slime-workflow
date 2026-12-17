import React,{useId} from "react";

export default function SegmentedControl({label,value,options,onChange}){
  const id=useId();
  return <div className="ui-segmented">
    <span id={id}>{label}</span>
    <div className="ui-segmented-track" role="radiogroup" aria-labelledby={id}>
      {options.map(option=><label key={option.value}>
        <input type="radio" name={id} value={option.value} checked={value===option.value}
          disabled={option.disabled} onChange={()=>onChange(option.value)}/>
        <span>{option.label}</span>
      </label>)}
    </div>
  </div>;
}
