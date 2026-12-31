import type {Battle, Position, Unit} from '../src/client/types';
import {canStep} from '../src/game/terrain/elevation';
import {actorSize} from '../src/game/terrain/sizes';
export const BATTLEFIELD_PREVIEW_MODE = {move:'move', support:'support', area:'area'} as const;


export const defaults = {
  mode:'attack', actor:'player', layout:'spread', size:'large',
  min:1, max:10, steps:5, speed:1, range:true, rings:true, marker:true, glow:true, placing:'',
};
export type PreviewSettings = typeof defaults;
export const key = (p:Position)=>p.column+','+p.row;
export const distance = (a:Position,b:Position)=>Math.abs(a.column-b.column)+Math.abs(a.row-b.row);
export function footprint(unit:Unit, origin=unit.position){
  const n=actorSize(unit).tiles;
  return Array.from({length:n*n},(_,i)=>({column:origin.column+i%n,row:origin.row+Math.floor(i/n)}));
}
export function freeSpace(b:Battle, unit:Unit) {
  const occupied=new Set([...(b.field.blocked??[]),...b.units.filter(u=>u!==unit).flatMap(u=>footprint(u))].map(key));
  return (p:Position)=>footprint(unit,p).every(cell=>cell.column>=0 && cell.row>=0 &&
    cell.column<b.field.columns && cell.row<b.field.rows && !occupied.has(key(cell)));
}
export function previewPlan(b:Battle, options:PreviewSettings){
  const actor=b.units[b.index], origin=actor.position;
  const blocked=new Set((b.field.blocked??[]).map(key));
  const attackRange=(p:Position)=>(b.field.cells??[]).filter(cell=>{
    const d=distance(p,cell);
    return d>=options.min && d<=options.max && !blocked.has(key(cell));
  }).map(({column,row})=>({column,row}));
  const support=options.mode===BATTLEFIELD_PREVIEW_MODE.support;
  const targets=(range:Position[])=>{
    const inRange=new Set(range.map(key));
    return b.units.filter(u=>(u.side===actor.side)===support && inRange.has(key(u.position)));
  };
  const range=attackRange(origin);
  const candidates=targets(range);
  const paths=new Map<string,Position[]>([[key(origin),[origin]]]);
  if(options.mode===BATTLEFIELD_PREVIEW_MODE.move){
    const free=freeSpace(b,actor);
    for(const path of paths.values()){
      if(path.length>options.steps)continue;
      const last=path[path.length-1];
      for(const [dx,dy] of [[0,-1],[1,0],[0,1],[-1,0]]){
        const next={column:last.column+dx,row:last.row+dy};
        if(!paths.has(key(next)) && free(next) && canStep(last,next,b.field))paths.set(key(next),[...path,next]);
      }
    }
  }
  const attacks=(units:Unit[])=>units.map(u=>({targetId:u.id,damage:0}));
  b.tactics.attacks=attacks(candidates);
  b.tactics.moves=[...paths.values()].slice(1).map(path=>{
    const position=path[path.length-1], attackRangeCells=attackRange(position);
    return {position,path,cost:path.length-1,attackRange:attackRangeCells,attacks:attacks(targets(attackRangeCells))};
  });
  return {actor,candidates,range,paths};
}
