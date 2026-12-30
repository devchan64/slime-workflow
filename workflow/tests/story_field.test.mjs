import test from 'node:test';
import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

// WebGL과 이미지 요청만 대체하고 지도 선택, 좌표 검사, 수명 관리는 배포 모듈을 실행한다.
const rendererStub = `
export const BACKDROP_KEY='meadow-backdrop',ACTOR_CONTACT_SHADOW_CONTRACT={},FIELD_RENDER_METRICS={},FIELD_SAFE_AURA_PROFILE={};
export const resolveMapRenderOptions=()=>({}),prepareBridgeTraversalSurface=map=>map;
export const collectMapResourceKeys=()=>[],collectMapTextureSources=()=>({}),loadMapResourceImages=async()=>({});
export const resolveCityTileTextures=null,selectFieldRoadFrame=null,resolveFieldTerrainFrame=null,
 collectTerrainTextureSources=null,findBridgeSurface=null,projectSurfaceCell=null,canTraverseBridgeEdge=null,
 createFieldReviewFrame=null,pickFieldReviewCell=null,pickFieldReviewSurface=null;
export const createSharedFieldReview=async canvas=>({
 renderTown(map,options){canvas.lastDraw={id:map.id,options}},
 showEditorHover(){}
});`;
const moduleUrl = new URL('../../gui/ui/map/block-map-review.js?story', import.meta.url);
const hooks = registerHooks({
  resolve(specifier, context, next) {
    if (context.parentURL===moduleUrl.href && /vendor\/|field-map-(view|renderer)\.js/.test(specifier)) {
      return {shortCircuit:true,url:'data:text/javascript,'+encodeURIComponent(rendererStub)};
    }
    return next(specifier,context);
  }
});
const {mountStoryField}=await import(moduleUrl.href);

function createHost(){
  const canvas=Object.assign(new EventTarget(),{
    dataset:{storyStage:'true'},style:{},parentElement:{},clientWidth:600,clientHeight:400,
    getAttribute(){},setAttribute(){},getBoundingClientRect(){return {left:0,top:0}}
  });
  const elements={'#map':canvas,'#status':{},'#map-title':{},'#zoom-level':{}};
  return {canvas,querySelector:selector=>elements[selector]};
}

test('지도마다 좌표와 렌더 상태를 격리하고 재시도와 종료 시 관찰을 해제한다',async t=>{
  t.after(()=>hooks.deregister());
  globalThis.location=new URL('http://localhost/?map=unrelated');
  globalThis.CSS={escape:value=>value};
  let observers=0;
  globalThis.ResizeObserver=class{
    observe(){observers++}
    disconnect(){observers--}
  };
  const maps=['first','second'].map(id=>({id,kind:'town',path:id+'.json'}));
  const records={
    'game-render-metrics.json':{townTileWidth:64,townTileHeight:32,defaultZoom:1},
    'block-render-profile.json':{blockHeight:16},'block-map-index.json':maps,
    'review-character.json':{image:'idle.png'},'review-walk.json':{image:'walk.png'},
  };
  for(const [index,map] of maps.entries())records[map.path]={
    id:map.id,columns:2,rows:2,terrainRows:[],buildings:[],startPoint:{row:0,column:0},
    blocked:[{column:index,row:1}]
  };
  t.mock.method(globalThis,'fetch',async url=>({ok:true,json:async()=>records[url.pathname.split('/').pop()]??{}}));
  const first=createHost(),second=createHost();
  const a=new AbortController(),b=new AbortController();
  const field=await mountStoryField(first,'first',a.signal);
  const other=await mountStoryField(second,'second',b.signal);
  assert.equal(observers,2);
  assert.throws(()=>field.check([0,1]),/이동 불가/);
  other.check([0,1]);
  field.begin();
  field.draw({actors:[],fade:0});
  assert.equal(first.canvas.lastDraw.id,'first');
  assert.equal(second.canvas.lastDraw.id,'second');
  assert.equal(first.canvas.lastDraw.options.character,false);
  assert.equal(second.canvas.lastDraw.options.character,true);
  a.abort();
  assert.equal(observers,1);
  await assert.rejects(mountStoryField(first,'first',a.signal),{name:'AbortError'});
  await assert.rejects(mountStoryField(first,'missing',new AbortController().signal),/등록되지 않은 맵/);
  const hidden=createHost();
  hidden.canvas.clientWidth=0;
  const loading=new AbortController();
  const pending=mountStoryField(hidden,'first',loading.signal);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(observers,2);
  loading.abort();
  await assert.rejects(pending,{name:'AbortError'});
  b.abort();
  assert.equal(observers,0);
});
