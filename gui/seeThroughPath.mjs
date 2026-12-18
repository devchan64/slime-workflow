// 각 점은 앵커, 들어오는 핸들, 나가는 핸들의 절대 좌표다.
const mix=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];
export function splitCurve(a,b,t){
  const p=mix(a,a.slice(4),t),q=mix(a.slice(4),b.slice(2),t),r=mix(b.slice(2),b,t);
  const u=mix(p,q,t),v=mix(q,r,t);
  return [[...a.slice(0,4),...p],[...mix(u,v,t),...u,...v],[...b.slice(0,2),...r,...b.slice(4)]];
}

export function insertPoint(points,i,x,y){
  const j=(i+1)%points.length,a=points[i],b=points[j];
  let best=Infinity,t=0;
  for(let k=1;k<257;k++){
    const [px,py]=splitCurve(a,b,k/257)[1];
    const d=(px-x)**2+(py-y)**2;
    if(d<best){best=d;t=k/257;}
  }
  const next=points.slice();
  const [left,mid,right]=splitCurve(a,b,t);
  next[i]=left;next[j]=right;
  next.splice(i+1,0,mid);
  return next;
}

function flatten(a,b,emit,level=0){
  const error=Math.max(...[0,1].flatMap(k=>[
    Math.abs(3*a[k+4]-2*a[k]-b[k]),Math.abs(3*b[k+2]-a[k]-2*b[k])
  ]));
  if(error<.5 || level>=9)return emit(a,b);
  const [l,m,r]=splitCurve(a,b,.5);
  flatten(l,m,emit,level+1);
  flatten(m,r,emit,level+1);
}

// 각 행에서 4개 높이의 교차 구간을 구하고 수평 픽셀 점유율을 적분한다.
export function pathMask(w,h,paths,feather){
  const alpha=new Float32Array(w*h);
  const rows=Array.from({length:h*4},()=>[]);
  paths.forEach(({points,subtract},id)=>{
    points.forEach((p,i)=>flatten(p,points[(i+1)%points.length],(a,b)=>{
      if(a[1]>b[1])[a,b]=[b,a];
      const end=Math.min(h*4,Math.ceil(4*b[1]-.5));
      for(let y=Math.max(0,Math.ceil(4*a[1]-.5));y<end;y++){
        const x=a[0]+((y+.5)/4-a[1])*(b[0]-a[0])/(b[1]-a[1]);
        rows[y].push({x,id,subtract});
      }
    }));
  });
  rows.forEach((events,y)=>{
    if(!events.length)return;
    let left=0,add=0,cut=0;
    const inside=new Set();
    for(const {x,id,subtract} of events.sort((a,b)=>a.x-b.x)){
      if(add && !cut){
        for(let i=Math.max(0,Math.floor(left));i<Math.min(w,x);i++)
          alpha[(y>>2)*w+i]+=(Math.min(i+1,x)-Math.max(i,left))/4;
      }
      const sign=inside.delete(id)?-1:1;
      if(sign===1)inside.add(id);
      if(subtract)cut+=sign;else add+=sign;
      left=x;
    }
  });
  if(feather){
    const distance=new Float32Array(alpha);
    for(let i=0;i<alpha.length;i++)if(alpha[i])
      distance[i]=Math.min(i%w?distance[i-1]:0,i>=w?distance[i-w]:0)+alpha[i];
    for(let i=alpha.length-1;i>=0;i--)if(alpha[i]){
      distance[i]=Math.min(distance[i],((i+1)%w?distance[i+1]:0)+alpha[i],(i+w<alpha.length?distance[i+w]:0)+alpha[i]);
      alpha[i]*=Math.min(1,distance[i]/(feather+1));
    }
  }
  return alpha;
}

export function restoreLayer(source,w,h,patch,index){
  const {paths,dx,dy,feather,white}=patch;
  const mask=pathMask(w,h,paths,feather);
  let x=w,y=h,right=0,bottom=0;
  for(let i=0;i<mask.length;i++){
    if(!mask[i] || !source[i*4+3])continue;
    const u=i%w+dx,v=Math.floor(i/w)+dy;
    if(u<0||v<0||u>=w||v>=h)continue;
    x=Math.min(x,u);y=Math.min(y,v);right=Math.max(right,u+1);bottom=Math.max(bottom,v+1);
  }
  if(!right)return null;
  const width=right-x,height=bottom-y,rgba=new Uint8ClampedArray(width*height*4);
  for(let j=0;j<height;j++)for(let i=0;i<width;i++){
    const k=(j+y-dy)*w+i+x-dx,p=(j*width+i)*4;
    const a=Math.min(1,mask[k]);
    if(!a)continue;
    for(let c=0;c<3;c++){
      const value=source[4*k+c];
      rgba[p+c]=white && a<1 ? 255-(255-value)/Math.max(.25,a) : value;
    }
    rgba[p+3]=a*source[4*k+3];
  }
  return {x,y,width,height,rgba,depth:new Uint8Array(rgba.length),opacity:1,name:'원본 복원 '+(index+1),restored:true};
}

export function updateRestore(stack,visible,index,patch){
  const restores=[...(stack.restores??[])],number=visible.length-restores.length+index;
  const next=visible.slice();
  if(patch){
    const added=index===restores.length;
    restores[index]=patch;
    next[number]=true;
    return {visible:next,stack:{...stack,restores,order:added?[number,...stack.order]:stack.order}};
  }
  restores.splice(index,1);next.splice(number,1);
  const shift=ids=>ids.filter(i=>i!==number).map(i=>i>number?i-1:i);
  const strokes=(stack.strokes??[]).filter(s=>Math.abs(s.value)!==number+1)
    .map(s=>Math.abs(s.value)>number+1?{...s,value:s.value-Math.sign(s.value)}:s);
  return {visible:next,stack:{...stack,restores,order:shift(stack.order),manual:shift(stack.manual),strokes}};
}

export function zoomOffset(scroll,anchor,ratio){
  return (scroll+anchor)*ratio-anchor;
}

export function stepDraft(from,to,draft){
  if(!from.length)return null;
  to.push(draft);
  const next=from.pop();
  return {next,mode:!next.paths.length || next.paths.at(-1).open?"pen":"edit"};
}

const clamp=(n,lo,hi)=>Math.max(lo,Math.min(n,hi));
export function dragPoint(point,d,x,y,width,height,altKey){
  const v=point.slice(),part=d.part;
  if(part==="node"){
    const tx=clamp(v[0]+x-d.x,0,width)-v[0],ty=clamp(v[1]+y-d.y,0,height)-v[1];
    for(let j=0;j<6;j++)v[j]+=j%2?ty:tx;
  }else{
    const j=part==="in"?2:4;
    v[j]=clamp(x,-1024,2048);v[j+1]=clamp(y,-1024,2048);
    if(!altKey){v[6-j]=2*v[0]-v[j];v[7-j]=2*v[1]-v[j+1];}
  }
  return v.map(n=>clamp(n,-1024,2048));
}
