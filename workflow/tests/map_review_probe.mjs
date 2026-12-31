// Run the shipped handlers with small DOM and Phaser stand-ins, without a browser.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {fieldLayerKinds} from '../../gui/ui/map/field-layer-capture.mjs'

const read = name => readFileSync(new URL('../../gui/ui/map/'+name, import.meta.url),'utf8')
const review = read('block-map-review.js')
const field = read('field-map-view.js')
function section(source, start, stop) {
  const from = source.indexOf(start)
  const to = source.indexOf(stop, from + start.length)
  assert.ok(from >= 0 && to > from, 'Missing handler: '+start)
  return source.slice(from,to)
}

async function height() {
  const {BUILDING_RENDER_BLOCK_HEIGHT} = await import('../../gui/ui/map/vendor/field-renderer/game-render-profile.mjs')
  const profile = JSON.parse(readFileSync(0,'utf8'))
  const code = section(review,'const [gameRenderMetrics,','const townHalfTileWidth')
  const load = record => runInNewContext('(async()=>{'+code+'return TOWN_BLOCK_HEIGHT})()', {
    fetchMapReviewRecord: file => ({'block-render-profile.json':record,'game-render-metrics.json':{}})[file]
  })
  assert.equal(await load(profile), BUILDING_RENDER_BLOCK_HEIGHT)
  await assert.rejects(load({blockHeight:0}), /블록 높이/)
}

async function actor() {
  const {RENDER_DATA} = await import('../../gui/ui/map/vendor/field-renderer/game-render-profile.mjs')
  const code = section(field, 'const actorFacing =', 'const WALK_CLIP =') +
    section(field, 'const WALK_CLIP =', '\n') + ';' +
    section(field,'function drawSharedReviewActor(', 'function drawStoryFrameActors(')
  const point = {x:10,y:25}
  const shadow = {setDepth(value){this.depth=value;return this}}
  const sprite = {
    setOrigin(){return this}, setScale(){return this},
    setDepth(value){this.depth=value;return this}, setData(key,value){this[key]=value}
  }
  const calls = []
  const draw = runInNewContext(code+';drawSharedReviewActor',{
    RENDER_DATA, walk:null, currentCharacterRecord:{frame:{anchor:{x:1,y:1},rect:{width:2,height:2}},displayHeight:4,bodyHeight:2},
    currentFieldScene:{add:{graphics:()=>shadow,image:()=>sprite}},
    drawActorContactShadow(g,p){assert.equal(g,shadow);assert.equal(p,point);calls.push('shadow')},
    applyTerrainAmbientTint(s,t){assert.equal(s,sprite);assert.equal(t,'grass');calls.push('tint')},
  })
  draw(point,3,'grass')
  assert.deepEqual(calls,['shadow','tint'])
  assert.equal(sprite.fieldActorVisibility,true)
  assert.ok(sprite.depth>shadow.depth)
}

function keyboard() {
  const constants = ['const MIN_MAP_SCALE=', 'const CHARACTER_CELL_KEY_OFFSETS=']
    .map(prefix=>section(review,prefix,';')+';').join('\n')
  const code = section(review,'currentMapCanvas.onkeydown=',"currentMapCanvas.addEventListener('wheel'")
  const frames = []
  const ctx = {currentMapCanvas:{},currentOffsetX:0,currentOffsetY:0,
    renderBlockMap(){frames.push([ctx.currentOffsetX,ctx.currentOffsetY])}}
  runInNewContext(constants+code,ctx)
  let prevented=0
  for(const key of ['ArrowLeft','ArrowDown','ArrowRight','ArrowUp','x'])
    ctx.currentMapCanvas.onkeydown({key,preventDefault(){prevented++}})
  assert.deepEqual(frames,[[48,0],[48,-48],[0,-48],[0,0]])
  assert.equal(prevented,4)
}

async function selection() {
  const code=section(review,'const currentRequestedKind=', 'if(!selectedMapRecord)')
  const catalog=[{id:'field',kind:'field'},{id:'first',kind:'town'},{id:'second',kind:'town'}]
  const label={hidden:false},button={hidden:false},options=[]
  const select={closest:()=>label,append:option=>options.push(option.value)}
  const location={search:'?map=second',href:'https://example.invalid/?map=second',assign(url){this.target=url}}
  await runInNewContext('(async()=>{'+code+'})()',{
    URL,URLSearchParams,location,currentMapCatalog:catalog,
    Option:class {constructor(name,value){this.value=value}},
    document:{querySelector:key=>({'#map-select':select,'#load-map':button})[key]}
  })
  assert.deepEqual(options,['first','second'])
  assert.equal(select.value,'second')
  assert.equal(label.hidden,false)
  assert.equal(button.hidden,false)
  select.value='first'
  button.onclick()
  assert.equal(location.target.searchParams.get('map'),'first')
  select.value='field'
  assert.throws(()=>button.onclick(),/등록된 맵/)
}

function sources() {
  const code=section(review,'function renderAppliedTileSourceList()', '\nrenderAppliedTileSourceList();')
    .replaceAll('import.meta.url',JSON.stringify(import.meta.url))
  const element=tag=>({tag,children:[],append(...items){this.children.push(...items)},
    replaceChildren(){this.children=[]},setAttribute(){},addEventListener(){}})
  const lists=new Map()
  const document={createElement:element,querySelector(key){
    if(!lists.has(key))lists.set(key,element('div'))
    return lists.get(key)
  }}
  const tile={source:'assets/tiles/terrain/a.png',path:'a.png',source_size:[128,64],normalization_warning:'정규화 필요: 128×64px'}
  const render=runInNewContext(code+';renderAppliedTileSourceList',{
    document,URL,currentMapCanvas:{dataset:{}},currentMapRecord:{},currentAppliedGameKeys:{ground:'a'},
    currentTextureRecords:{a:tile},currentSafeVisualRecords:{},currentAppliedSourceSignature:null
  })
  const flatten=node=>[node,...node.children.flatMap(flatten)]
  const contents=()=>flatten(lists.get('#applied-tile-list'))
  render()
  const warning=tile.normalization_warning
  assert.ok(contents().some(n=>n.textContent===warning))
  const image=contents().find(n=>n.tag==='img')
  assert.deepEqual([image.width,image.height,image.alt],[96,48,'a 원본 썸네일'])
  tile.normalization_warning=null
  render()
  assert.ok(!contents().some(n=>n.textContent===warning))
}
function guardLabels() {
  const code=section(field,'const guardBoundsByGate=', 'if(currentViewSettings.temporaryBillboard)')
  const position={id:'west',column:0,row:16}
  const northExitPosition={id:'north',column:16,row:0}
  const registeredReviewLayers=[]
  const bounds={top:10,bottom:55,centerX:35,width:60}
  const image={setOrigin(){return this},setDepth(){return this},setScale(){},getBounds(){return bounds},width:256}
  const calls=[]
  runInNewContext(code,{
    fieldLayerKinds,
    registerReviewLayer(renderedReviewObject,{kind,id,position}){
      assert.ok(renderedReviewObject)
      registeredReviewLayers.push([kind,id,position])
    },
    currentMapRecord:{guardCenters:[{id:'guard',position,offsetX:0,offsetY:0}],connections:[northExitPosition,position]},
    currentFieldScene:{add:{image:()=>image}},currentFieldFrame:{options:{tileWidth:80}},
    currentFieldWaypointObjects:[],FIELD_REVIEW_TOWER_DEPTH:1,GUARD_CENTER_FOOTPRINT_SIZE:2,
    resolveGuardDisplayPlacement:()=>({cells:[position]}),projectGuardDisplayCenter:()=>({x:10,y:20}),
    resolveFieldSurfaceDepth:()=>10,applyTerrainAmbientTint(){},mapAnnotationDepth:()=>42,
    findFieldCell:cell=>({center:{x:cell.column,y:cell.row}}),
    drawWaypoint(scene,gate,x,y,obstacle){calls.push([x,y,obstacle]);return image}
  })
  assert.deepEqual(calls,[[16,0,undefined],[0,16,bounds]])
  assert.deepEqual(registeredReviewLayers,[
    [fieldLayerKinds.guard,'guard',position],
    [fieldLayerKinds.exit,'north',northExitPosition],
    [fieldLayerKinds.exit,'west',position],
  ])
}

function guardDepth() {
  const code=section(field,'const currentGuardDepth=', 'const currentGuardImage=')
  const cells=[{x:0,y:0},{x:1,y:0},{x:0,y:1},{x:1,y:1}]
  for(const dx of [-1,1])for(const dy of [-1,1]){
    const depth=runInNewContext(code+';currentGuardDepth',{
      currentGuardPlacement:{position:{x:.5,y:.5},cells},
      currentMapRecord:{},currentFieldFrame:{options:{}},
      resolveFieldSurfaceDepth:({x,y})=>100+dx*x+dy*y
    })
    assert.equal(depth,100+Math.max(dx,0)+Math.max(dy,0))
  }
}

function cameraBounds() {
  const align=runInNewContext(section(field,'function alignReviewCamera','function updateSharedReviewCamera')+';alignReviewCamera')
  const camera={
    width:1280,height:720,originX:.5,originY:.5,
    setZoom(value){this.zoom=value;return this},
    centerOn(x,y){this.x=x;this.y=y}
  }
  for(const zoom of [.25,1,2]){
    align(camera,zoom,-123,51)
    assert.equal(camera.x-camera.width/(2*zoom),-123)
    assert.equal(camera.y-camera.height/(2*zoom),51)
    assert.equal(camera.x+camera.width/(2*zoom),-123+1280/zoom)
    assert.equal(camera.y+camera.height/(2*zoom),51+720/zoom)
  }
}
await ({guardLabels,guardDepth,cameraBounds,height,actor,keyboard,selection,sources})[process.argv[2]]()
