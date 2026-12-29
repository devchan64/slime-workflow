// 일반 MP4의 영상 트랙만 읽는다. 조각 MP4나 불완전한 표에서는 프레임 수를 추정하지 않는다.
const box = Object.freeze({movie:'moov',track:'trak',media:'mdia',handler:'hdlr',header:'mdhd',
  video:'vide',info:'minf',table:'stbl',timing:'stts',description:'stsd',fragment:'mvex'});
const fourCC=(view,i)=>String.fromCharCode(...new Uint8Array(view.buffer,view.byteOffset+i,4));

function* children(view,type){
  for(let i=0;i+8<=view.byteLength;){
    const size=view.getUint32(i);
    const header=size===1?16:8;
    const length=size===1?Number(view.getBigUint64(i+8)):size || view.byteLength-i;
    if(length<header || length>view.byteLength-i)throw new RangeError('MP4 구간 오류');
    if(fourCC(view,i+4)===type)yield new DataView(view.buffer,view.byteOffset+i+header,length-header);
    i+=length;
  }
}
const child=(view,type)=>children(view,type).next().value;

export function readVideoInfo(buffer){
  const movie=child(new DataView(buffer),box.movie);
  if(!movie || child(movie,box.fragment))return null;
  for(const track of children(movie,box.track)){
    const media=child(track,box.media);
    if(!media || fourCC(child(media,box.handler),8)!==box.video)continue;
    const header=child(media,box.header);
    const scale=header.getUint32(header.getUint8(0)===1?20:12);
    const table=child(child(media,box.info),box.table);
    const description=child(table,box.description);
    const width=description.getUint16(40),height=description.getUint16(42);
    const timing=child(table,box.timing);
    const count=timing.getUint32(4);
    if(count>(timing.byteLength-8)/8)return null;
    let frames=0,ticks=0;
    for(let i=0;i<count;i++){
      const samples=timing.getUint32(8+i*8);
      frames+=samples;
      ticks+=samples*timing.getUint32(12+i*8);
    }
    if(!width || !height || !scale || !frames || !ticks || !Number.isSafeInteger(ticks))return null;
    return {width,height,frames,fps:Number((frames*scale/ticks).toFixed(3)),seconds:(ticks/scale).toFixed(2)};
  }
  return null;
}
