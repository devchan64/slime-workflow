// Estimate the support center from the bottom band, ignoring faint alpha residue.
export function silhouetteReference(data,width,height){
  let top=height,bottom=-1,count=0;
  for(let i=3;i<data.length;i+=4){
    if(data[i]<128)continue;
    const y=Math.floor(i/4/width);
    top=Math.min(top,y);
    bottom=y;
    count++;
  }
  if(bottom<=top||count===width*height)return null;
  let left=width,right=-1;
  for(let y=bottom-Math.floor((bottom-top)*0.1);y<=bottom;y++){
    for(let x=0;x<width;x++){
      if(data[(y*width+x)*4+3]<128)continue;
      left=Math.min(left,x);
      right=Math.max(right,x);
    }
  }
  return {anchor:{x:Math.floor((left+right+1)/2),y:bottom},headY:top};
}

export function measureGrid(image,frames){
  const canvas=document.createElement('canvas');
  const context=canvas.getContext('2d',{willReadFrequently:true});
  for(const frame of frames){
    const {x,y,width,height}=frame.rect;
    canvas.width=width;
    canvas.height=height;
    context.drawImage(image,x,y,width,height,0,0,width,height);
    const result=silhouetteReference(context.getImageData(0,0,width,height).data,width,height);
    if(result)Object.assign(frame,result);
  }
}
