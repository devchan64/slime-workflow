import React,{useRef} from "react";

export default function SeeThroughBrush({width,height,radius,value,onStroke,label="레이어 순서 브러시 영역"}){
  const current=useRef(null);
  const ring=useRef(null);
  function draw(e,start=false){
    const canvas=e.currentTarget;
    const bounds=canvas.getBoundingClientRect();
    const x=(e.clientX-bounds.left)*width/bounds.width;
    const y=(e.clientY-bounds.top)*height/bounds.height;
    Object.assign(ring.current.style,{display:"block",left:x/width*100+"%",top:y/height*100+"%"});
    const stroke=current.current;
    if(!stroke || e.pointerId!==stroke.id)return;
    const ctx=canvas.getContext("2d");
    ctx.fillStyle=ctx.strokeStyle=stroke.value===0?"#fa4934":stroke.value>0?"#008aff":"#a044ed";
    ctx.lineWidth=2*stroke.radius;
    ctx.lineCap="round";
    ctx.beginPath();
    if(start){
      ctx.arc(x,y,stroke.radius,0,Math.PI*2);
      ctx.fill();
    }else{
      ctx.moveTo(...stroke.points.at(-1));
      ctx.lineTo(x,y);
      ctx.stroke();
    }
    stroke.points.push([x,y]);
  }
  function finish(e,commit){
    const stroke=current.current;
    if(!stroke || stroke.id!==e.pointerId)return;
    if(commit)draw(e);
    current.current=null;
    e.currentTarget.getContext("2d").clearRect(0,0,width,height);
    if(commit)onStroke(stroke);
  }
  return <>
    <canvas width={width} height={height} aria-label={label}
      onPointerDown={e=>{
        if(e.button!==0 || current.current)return;
        e.currentTarget.setPointerCapture(e.pointerId);
        current.current={points:[],radius,value,id:e.pointerId};
        draw(e,true);
      }}
      onPointerMove={e=>draw(e)} onPointerUp={e=>finish(e,true)}
      onPointerLeave={()=>{ring.current.style.display="none";}}
      onPointerCancel={e=>finish(e,false)} onLostPointerCapture={e=>finish(e,false)}/>
    <span className="see-brush-ring" ref={ring} style={{width:200*radius/width+"%",height:200*radius/height+"%"}}/>
  </>;
}
