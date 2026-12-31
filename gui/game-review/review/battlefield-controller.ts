import type {MainScene} from '../src/game/scenes/MainScene';
import type {State,Position,Unit} from '../src/client/types';
import {BATTLEFIELD_PREVIEW_MODE,defaults,freeSpace,footprint,distance,key,previewPlan,type PreviewSettings} from './battlefield-preview';
import {paintTacticalEffects as paintPreview} from '../src/game/battle/tacticalEffects';
const LARGE_UNIT_SIZE = 'large';
const HUGE_UNIT_SIZE = 'huge';
const PACKED_REVIEW_LAYOUT = 'packed';
const PREVIEW_PLAYER_ID = 'player';


export function createEffectController(scene:MainScene,state:State,onTarget:(id:string|null)=>void,
  notify:(data:object)=>void){
  const b=state.battle!;
  const player=b.units[0];
  const ally={...player,id:'preview-ally',name:'아군',position:{...player.position}};
  const base=b.units.map(u=>({...u,position:{...u.position}}));
  let options={...defaults},time=0,selected:Position|null=null;
  let overlay:ReturnType<typeof paintPreview>|undefined;
  let plan:ReturnType<typeof previewPlan>;
  let dirty=true;
  function arrange(){
    b.units=base.map(u=>({...u,position:{...u.position}}));
    const big=b.units.find(u=>u.sizeClass===LARGE_UNIT_SIZE)!;
    if(options.size===HUGE_UNIT_SIZE){big.sizeClass=HUGE_UNIT_SIZE;big.name='초대형 · 거인';}
    const cells=b.field.cells??[];
    const find=(unit:Unit,x:number,y:number)=>{
      const free=freeSpace(b,unit);
      const score=(p:Position)=>(p.column-x)**2+(p.row-y)**2;
      const cell=cells.filter(free).sort((a,c)=>score(a)-score(c))[0];
      if(!cell)throw Error('이 전장에 배치 공간이 부족합니다.');
      return {column:cell.column,row:cell.row};
    };
    if(options.layout===PACKED_REVIEW_LAYOUT){
      const center=b.units[2].position;
      for(const [i,unit] of b.units.slice(1).entries())unit.position=find(unit,center.column+i-1,center.row);
    }
    state.me.position={...b.units[0].position};
    ally.position=find(ally,player.position.column,player.position.row+4);
    b.units.push(ally);
    b.order=b.units.map(u=>u.id);
  }
  function update(message=''){
    const unit=selected?b.units.find(u=>key(u.position)===key(selected!)):undefined;
    const move=selected?b.tactics.moves.find(m=>key(m.position)===key(selected!)):undefined;
    onTarget(unit?.id??null);
    notify({choices:b.units.map((u,i)=>({id:u.id,name:i===0?'플레이어':u.name,
      enabled:plan.candidates.includes(u)})),message:message || (move?'이동 '+move.cost+'칸 · 도착 후 공격 대상 '+move.attacks.length+'명':
      unit?unit.name+' 선택됨':selected?'중심 칸 '+key(selected):options.mode===BATTLEFIELD_PREVIEW_MODE.move?'이동 가능 '+b.tactics.moves.length+'칸':'선택 가능 '+plan.candidates.length+'명'),
      current:!!selected,settings:options});
    dirty=true;
  }
  function configure(patch:Partial<PreviewSettings>,reset=false){
    const previous=options;
    options={...options,...patch};
    if(options.mode!==BATTLEFIELD_PREVIEW_MODE.support)options.min=Math.max(1,options.min);
    if(reset || options.layout!==previous.layout || options.size!==previous.size)arrange();
    const actor=options.actor===PREVIEW_PLAYER_ID?b.units[0]:b.units.find(u=>u.id===options.actor)??b.units[0];
    b.index=b.units.indexOf(actor);
    plan=previewPlan(b,options);
    if(reset || ['mode','actor','layout','min','max','steps','size','placing'].some(k=>k in patch))selected=null;
    if(reset || "layout" in patch || "size" in patch || "actor" in patch || "placing" in patch)scene.setState(state);
    // 검수용 전술 레이어와 게임의 기본 대상 표시가 겹치지 않게 한다.
    scene.setBattleMode(null);
    scene.selectCell(selected);
    update();
  }
  function pick(cell:Position|null){
    if(options.placing){
      const unit=b.units.find(u=>u.id===options.placing);
      if(!unit||!cell||!freeSpace(b,unit)(cell)){scene.selectCell(null);update('비어 있는 이동 가능 칸을 선택하세요.');return;}
      unit.position={...cell};
      if(unit===b.units[0])state.me.position={...cell};
      configure({placing:''});
      return;
    }
    const unit=cell?plan.candidates.find(u=>footprint(u).some(p=>key(p)===key(cell))):undefined;
    let next:Position|null=null;
    if(cell && options.mode===BATTLEFIELD_PREVIEW_MODE.move){
      if(plan.paths.has(key(cell)) && key(cell)!==key(plan.actor.position))next=cell;
    }else if(unit)next=unit.position;
    else if(cell && options.mode===BATTLEFIELD_PREVIEW_MODE.area && plan.range.some(p=>key(p)===key(cell)))next=cell;
    selected=next;
    scene.selectCell(selected);
    update();
  }
  function tick(_now:number,delta:number){
    if(!plan)return;
    time+=Math.min(delta,100)*options.speed;
    if(dirty || !overlay?.anchor.scene){
      const unit=b.units.find(u=>selected && key(u.position)===key(selected));
      const impact=selected && options.mode===BATTLEFIELD_PREVIEW_MODE.area?(b.field.cells??[]).filter(cell=>distance(cell,selected!)<=1):[];
      overlay=paintPreview(scene,b,options,{...plan,impact},selected,unit);
      dirty=false;
    }
    const pixel=scene.battleProjection().pixel;
    overlay.animations.forEach(fn=>fn(time,pixel));
  }
  return {
    async start(){
      if(!scene.sys.isActive())return;
      configure({},true);
      scene.events.on('postupdate',tick);
    },
    pick,configure,
    select(id:string|null){pick(b.units.find(u=>u.id===id)?.position??null);},
    dispose(){scene.events.off('postupdate',tick);overlay=undefined;}
  };
}
