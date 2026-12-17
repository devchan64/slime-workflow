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

// 깊이가 작은 픽셀부터 합성한다. 깊이가 같으면 PSD 상단이 앞에 온다.
export function composePixels(width,height,layers,indices,depthView=false) {
  const selected = new Set(indices);
  const active = layers.filter((_,i)=>selected.has(i)).reverse();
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
      let count=0;
      for(const layer of row){
        if(x<layer.x || x>=layer.x+layer.width)continue;
        const offset = ((y-layer.y)*layer.width+x-layer.x)*4;
        if(!layer.rgba[offset+3] || !layer.opacity)continue;
        const z = layer.depth[offset];
        let j=count++;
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
