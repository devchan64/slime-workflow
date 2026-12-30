import {mapObjectKind} from './mapDraftIds.mjs';
import {invalidMapCellHeight} from './mapDraftPreview.mjs';

export const batchTool = Object.freeze({
  height:'height', offset:'offset', floor:'floor', wall:'wall', place:'place', replace:'replace',
});
const billboardPrefix = 'editor-billboard-';
const centerAnchor = 'center';

export const cellKey = ({column,row}) => [column,row].join(',');

export function selectCells(previous, point, extend) {
  const cells = new Map(previous.map(cell => [cellKey(cell),cell]));
  const anchor = previous.at(-1);
  if (!extend || !anchor) {
    if (!cells.delete(cellKey(point))) cells.set(cellKey(point),point);
  } else {
    for (let row=Math.min(anchor.row,point.row); row<=Math.max(anchor.row,point.row); row++) {
      for (let column=Math.min(anchor.column,point.column); column<=Math.max(anchor.column,point.column); column++) {
        const cell={column,row};
        cells.set(cellKey(cell),cell);
      }
    }
    cells.delete(cellKey(point));
    cells.set(cellKey(point),point);
  }
  return [...cells.values()];
}

// 한 획 또는 한 묶음에서 기존 배치 ID를 재사용하지 않는다.
export function billboardFactory(objects) {
  const ids=new Set(objects.map(item=>item.id));
  let number=1;
  return ({column,row},textureKey)=>{
    while(ids.has(billboardPrefix+number))number++;
    return {id:billboardPrefix+number++,kind:mapObjectKind.decoration,textureKey,
      tileAnchor:centerAnchor,position:{column,row}};
  };
}

// 검증 요청 전 변경 대상만 계산한다. 일부 셀의 높이가 범위를 벗어나면 묶음 전체를 거절한다.
export function planBatch(source,draft,selection,{tool,value,from}) {
  const targets=new Map(selection.map(point=>[cellKey(point),point]));
  if(!targets.size)throw new Error('지도에서 한 칸 이상 선택하세요.');
  const changes=[];
  if(tool===batchTool.place || tool===batchTool.replace){
    if(!source.textures.includes(value))throw new Error('등록된 빌보드 에셋을 선택하세요.');
    const objects=[...draft.objects];
    if(tool===batchTool.place){
      const make=billboardFactory(objects);
      for(const point of targets.values()){
        objects.push(make(point,value));
        changes.push(cellKey(point)+' → '+value);
      }
    }else{
      for(const [index,item] of objects.entries()){
        if(!targets.has(cellKey(item.position)) || item.kind!==mapObjectKind.decoration ||
          (from && item.textureKey!==from) || item.textureKey===value)continue;
        changes.push(item.id+' · '+item.textureKey+' → '+value);
        objects[index]={...item,textureKey:value};
      }
    }
    return {next:{...draft,objects},changes};
  }
  const cells=new Map(draft.cells.map(cell=>[cellKey(cell),cell]));
  const blocked=new Set(source.terrain.blocked.map(pair=>pair.join(',')));
  const walls=new Map((source.tiles.cliffOverrides ?? []).map(item=>[cellKey(item.position),item.textureKey]));
  for(const [key,{column,row}] of targets){
    const current=cells.get(key) ?? {column,row,tile:source.tiles.rows[row][column],
      height:source.terrain.elevations[row][column],blocked:blocked.has(key)};
    const next={...current};
    let before,after;
    if(tool===batchTool.floor){
      if(!Object.hasOwn(source.codes,value))throw new Error('바닥 타일을 선택하세요.');
      before=current.tile;
      if(from && before!==from)continue;
      after=next.tile=value;
      next.blocked=current.blocked || source.blocked_tile_codes.includes(value);
    }else if(tool===batchTool.wall){
      if(!source.wall_tiles?.includes(value))throw new Error('벽면 타일을 선택하세요.');
      before=current.wall ?? walls.get(key) ?? source.render.cliffTextureKey;
      if(from && before!==from)continue;
      after=next.wall=value;
    }else if(tool===batchTool.height || tool===batchTool.offset){
      before=current.height;
      after=next.height=Number(value)+(tool===batchTool.offset ? before : 0);
      if(!String(value).trim() || invalidMapCellHeight(after))throw new Error(key+'의 결과 높이는 0~20 사이 정수여야 합니다.');
    }else throw new Error('편집 도구를 선택하세요.');
    if(before===after)continue;
    cells.set(key,next);
    changes.push(key+' · '+before+' → '+after);
  }
  return {next:{...draft,cells:[...cells.values()]},changes};
}

// 발행본만 보고 외형을 비교한다. 초안과 저장 토큰을 생성하지 않는다.
export function compareWallTiles(map,selection,textureKey){
  const walls=new Map((map.cliffOverrides ?? []).map(item=>[cellKey(item.position),item]));
  let count=0;
  for(const position of selection){
    const key=cellKey(position);
    if((walls.get(key)?.textureKey ?? map.cliffTextureKey)===textureKey)continue;
    walls.set(key,{position,textureKey});
    count++;
  }
  return {count,overrides:[...walls.values()]};
}
