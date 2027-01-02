import {readFileSync} from 'node:fs';
import {catalog, clipsFor, motionScope, segment, pose, raster, compare, alignment, facing} from '../../../gui/motionLab.mjs';

function loadSide(side, sheets) {
  const sheet = sheets[side.path];
  const item = {path:side.path,label:side.path,sha256:sheet.imageSha256,animationIds:[sheet.animation.animationId]};
  const clip = clipsFor(item,sheet).find(c=>c.clipId===side.clipId);
  if (!clip || !clip.cells[side.cell-1]) throw Error('클립 또는 셀 번호 오류');
  const row = {...segment(clip),x:side.x??0,y:side.y??0,height:side.height??clip.height};
  row.offsets[side.cell-1]={x:side.cellX??0,y:side.cellY??0};
  return {item,row,index:side.cell-1};
}

function measure(rows,left,original) {
  const [before,after]=rows.map(({row,index})=>raster(pose(row,index,left,original)));
  return compare(before,after);
}

function report({sides,sheets}) {
  const rows=sides.map(side=>loadSide(side,sheets));
  const groups=catalog(rows.map(r=>r.item));
  if(groups.length!==1 || groups[0].items.length!==2 || motionScope(rows[0].row.clip)!==motionScope(rows[1].row.clip))
    throw Error('같은 캐릭터와 사용 위치의 셀을 선택하세요.');
  const directions={};
  for (const direction of Object.values(facing)) {
    const left=direction===facing.left;
    directions[direction]={registered:measure(rows,left,true),experiment:measure(rows,left,false)};
  }
  return {actor:groups[0].key,scope:motionScope(rows[0].row.clip),directions,
    references:rows.map(({row,item})=>({...alignment(row),path:item.path,metadataSha256:sheets[item.path].metadataSha256}))};
}
try {
  process.stdout.write(JSON.stringify(report(JSON.parse(readFileSync(0,'utf8')))));
} catch(error) {
  process.stdout.write(JSON.stringify({error:error.message}));
}
