// 화면의 확대율과 무관하게 원본 이미지 픽셀을 사용한다.
export function initialGrid(guide,width,height){
  if(!guide)return {columns:2,rows:2,x:Math.round(width/2),y:Math.round(height*.7),span:Math.round(width*.45)};
  const [back,left,front,right]=guide.ground;
  return {columns:guide.width,rows:guide.depth,
    x:Math.round((left[0]+right[0])*width/2048),
    y:Math.round((back[1]+front[1])*height/2048),
    span:Math.round((right[0]-left[0])*width/1024)};
}

export function gridGeometry({columns,rows,x,y,span}){
  const unit=span/(columns+rows);
  const point=(c,r)=>[x+(c-r-(columns-rows)/2)*unit,y+(c+r-(columns+rows)/2)*unit/2];
  const lines=[];
  for(let c=1;c<columns;c++)lines.push([point(c,0),point(c,rows)]);
  for(let r=1;r<rows;r++)lines.push([point(0,r),point(columns,r)]);
  return {lines,outline:[point(0,0),point(0,rows),point(columns,rows),point(columns,0)]};
}
