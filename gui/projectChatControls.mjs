export function panelSizes(viewport,folded,open,left,right){
  const sidebarMax=Math.max(200,Math.min(600,Math.floor(viewport*.48),
    open && viewport>=1000 ? viewport-320-260-8 : 600));
  const sidebar=Math.min(sidebarMax,Math.max(200,Math.round(left)));
  const min=Math.min(260,viewport);
  const max=Math.max(min,Math.min(1200,viewport>=1000 ? viewport-320-(folded ? 0 : sidebar+8) : viewport));
  return {sidebarMax,sidebar,min,max,width:Math.min(max,Math.max(min,Math.round(right)))};
}

export function submitOnEnter(event){
  return event.key==="Enter" && !event.shiftKey && !event.altKey &&
    !event.nativeEvent.isComposing && event.nativeEvent.keyCode!==229;
}
