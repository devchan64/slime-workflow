export async function referencePng(file,width=832,height=480){
  const image=await createImageBitmap(file);
  try{
    const canvas=document.createElement("canvas");
    canvas.width=width;canvas.height=height;
    const ctx=canvas.getContext("2d");
    ctx.fillStyle="white";ctx.fillRect(0,0,width,height);
    const scale=Math.min(width/image.width,height/image.height);
    const w=Math.round(image.width*scale),h=Math.round(image.height*scale);
    ctx.drawImage(image,Math.floor((width-w)/2),Math.floor((height-h)/2),w,h);
    return canvas.toDataURL("image/png").split(",")[1];
  }finally{image.close();}
}
export function videoData(file){
  if(file.size>32*1024*1024)throw new Error("MP4당 최대 크기는 32MiB입니다.");
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(",")[1]);
    reader.onerror=()=>reject(new Error("영상을 읽을 수 없습니다."));
    reader.readAsDataURL(file);
  });
}
