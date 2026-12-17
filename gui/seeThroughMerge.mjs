// 병합을 시작한 뒤 선택, 순서 또는 보기가 바뀌면 최신 편집을 우선한다.
export function currentMerge(result,visible,stack,depthView) {
  return result && result.visible===visible && result.stack===stack && result.depthView===depthView ? result : null;
}

export function mergeIndices(visible,scope) {
  return visible.flatMap((shown,i)=>scope==="all" || shown ? [i] : []);
}

export function pairLayers(color,depth) {
  if(!color.layers.length || color.width!==depth.width || color.height!==depth.height ||
     color.layers.length!==depth.layers.length)throw new Error("PSD 크기 또는 레이어 수 불일치");
  const fields = ["name","x","y","width","height"];
  const remaining = depth.layers.slice();
  return color.layers.map(layer=>{
    const index = remaining.findIndex(other=>fields.every(key=>layer[key]===other[key]));
    if(index<0)throw new Error("깊이 레이어 불일치");
    return {...layer,depthPng:remaining.splice(index,1)[0].png};
  });
}

export function originalStack(layers) {
  return {order:layers.map((_,i)=>i).reverse(),manual:[]};
}

export function moveLayer(stack,index,delta) {
  const pos=stack.order.indexOf(index);
  const target=pos+delta;
  if(pos<0 || Math.abs(delta)!==1 || target<0 || target>=stack.order.length)return stack;
  const order=stack.order.slice();
  [order[pos],order[target]]=[order[target],order[pos]];
  return {...stack,order,manual:[...new Set([...stack.manual,index])].sort((a,b)=>a-b)};
}

// 양수는 맨 앞, 음수는 맨 뒤, 0은 기존 순서. 병합 기록에는 마스크 대신 획만 보관한다.
export function brushMask(width,height,strokes) {
  if(!strokes?.length)return null;
  const mask=new Int32Array(width*height);
  for(const {points,radius,value} of strokes){
    let [a,b]=points[0];
    for(const [x,y] of points){
      const dx=x-a,dy=y-b,len=dx*dx+dy*dy;
      const left=Math.max(0,Math.floor(Math.min(a,x)-radius));
      const right=Math.min(width,Math.ceil(Math.max(a,x)+radius));
      const top=Math.max(0,Math.floor(Math.min(b,y)-radius));
      const bottom=Math.min(height,Math.ceil(Math.max(b,y)+radius));
      for(let j=top;j<bottom;j++)for(let i=left;i<right;i++){
        const u=i+.5-a,v=j+.5-b;
        const t=len ? Math.max(0,Math.min(1,(u*dx+v*dy)/len)) : 0;
        if((u-t*dx)**2+(v-t*dy)**2<=radius*radius)mask[j*width+i]=value;
      }
      a=x;b=y;
    }
  }
  return mask;
}

// 수동 이동한 레이어의 불투명 영역에서만 카드 순서가 깊이보다 우선한다.
export function composePixels(width,height,layers,indices,depthView=false,stack=originalStack(layers)) {
  const selected = new Set(indices);
  const active = stack.order.filter(i=>selected.has(i)).map(i=>({...layers[i],number:i+1,manual:stack.manual.includes(i)}));
  const mask=brushMask(width,height,stack.strokes);
  const output = new Uint8ClampedArray(width*height*4);
  const order = [];
  const offsets = [];
  const depths = [];
  for(let y=0;y<height;y++){
    const row = active.filter(l=>y>=l.y && y<l.y+l.height);
    if(!row.length)continue;
    const left = Math.min(...row.map(l=>l.x));
    const right = Math.max(...row.map(l=>l.x+l.width));
    for(let x=left;x<right;x++){
      let count=0,manual=false;
      for(const layer of row){
        if(x<layer.x || x>=layer.x+layer.width)continue;
        const offset = ((y-layer.y)*layer.width+x-layer.x)*4;
        if(!layer.rgba[offset+3] || !layer.opacity)continue;
        manual ||= layer.manual;
        order[count]=layer;
        offsets[count]=offset;
        depths[count++]=layer.depth[offset];
      }
      if(!manual){
        for(let i=1;i<count;i++){
          const z=depths[i],layer=order[i],offset=offsets[i];
          let j=i;
          while(j>0 && depths[j-1]>z){
            depths[j]=depths[j-1];
            order[j]=order[j-1];
            offsets[j]=offsets[j-1];
            j--;
          }
          depths[j]=z;
          order[j]=layer;
          offsets[j]=offset;
        }
      }
      const override=mask?.[y*width+x];
      if(override && count>1){
        const target=Math.abs(override);
        const to=override>0 ? 0 : count-1;
        for(let i=0;i<count;i++){
          if(order[i].number!==target)continue;
          for(const list of [order,offsets,depths]){
            const item=list[i];
            if(i>to)list.copyWithin(1,0,i);
            else if(i<to)list.copyWithin(i,i+1,count);
            list[to]=item;
          }
          break;
        }
      }
      let a=0,r=0,g=0,b=0;
      for(let j=0;j<count && a<1;j++){
        const {rgba,opacity}=order[j];
        const k=offsets[j];
        const weight=(1-a)*opacity*rgba[k+3]/255;
        r+=weight*(depthView ? depths[j] : rgba[k]);
        g+=weight*(depthView ? depths[j] : rgba[k+1]);
        b+=weight*(depthView ? depths[j] : rgba[k+2]);
        a+=weight;
      }
      if(!a)continue;
      const p=(y*width+x)*4;
      output[p]=r/a;
      output[p+1]=g/a;
      output[p+2]=b/a;
      output[p+3]=a*255;
    }
  }
  return output;
}
