export const chains=[
  ['#6ed5ce',[0,1,4,7,10]],['#ffa966',[0,2,5,8,11]],
  ['#e6eaf1',[0,3,6,9,12,15]],
  ['#6ed5ce',[9,13,16,18,20]],['#ffa966',[9,14,17,19,21]],
];

// 같은 각도에서는 전 구간의 투영 범위를 고정해 발 이동과 높이 변화를 보존한다.
export function projectMotion(joints,yaw){
  const radians=yaw*Math.PI/180,cos=Math.cos(radians),sin=Math.sin(radians);
  const frames=joints.map(row=>row.map(([x,y,z])=>[x*cos+z*sin,-y]));
  let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity;
  for(const frame of frames)for(const [x,y] of frame){
    left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y);
  }
  const scale=Math.min(750/Math.max(.001,right-left),390/Math.max(.001,bottom-top));
  return frames.map(row=>row.map(([x,y])=>[416+scale*(x-(left+right)/2),425+scale*(y-bottom)]));
}

export function motionRequest(values){
  return {...values,history_tag:values.history_tag.trim(),prompt:values.prompt.trim(),
    seed:Number(values.seed),scale:Number(values.scale),yaw_degrees:Number(values.yaw_degrees)};
}
