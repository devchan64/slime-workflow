import { measureContact, contactAlphaThreshold } from './billboardContact.mjs';
import { renderBillboard, shadowCollector } from './billboardRender.mjs';

const decoration = 'decoration';
const rotations = [0, 1, 2, 3];
const straightSteps = 60;
const wallSpan = 3;

// 등록 좌표를 기준으로 연결을 찾는다. 초안에서 점유 폭이 줄어도 검사 대상은 사라지지 않는다.
function wallMap(renderer, properties, surface) {
  const objects = surface.placements.map(({id, column, row}) => ({
    ...properties, id, textureKey: renderer.courtyardWall, kind: decoration, position: {column, row},
  }));
  return { id: surface.id, renderKind: surface.kind, objects, elevations: surface.elevations,
    rows: surface.elevations.length, columns: surface.elevations[0].length };
}

function connections(renderer, map) {
  const joins = [];
  for (const right of map.objects) {
    const turn = renderer.wallReturn(map, right.position, map.objects);
    const left = map.objects.find(o => o.position.column === right.position.column - wallSpan
      && o.position.row === right.position.row - turn);
    if (left && !renderer.wallReturn(map, left.position, map.objects))
      joins.push({leftId:left.id, rightId:right.id, turn});
  }
  return joins;
}

// 브라우저에서는 실제 캔버스 텍스처를 생성하고 Node에서는 같은 그리기 호출에서 접지 도형만 수집한다.
function bendModel(renderer, map, object, center, size, options, depth, image) {
  const {layers, graphics} = shadowCollector();
  let canvas;
  const sprite = {
    setDisplaySize(width,height) { Object.assign(this,{width,height}); return this; },
    setDepth() { return this; }, once() { return this; },
  };
  const scene = {
    textures: {
      exists: () => !image, get: () => ({getSourceImage: () => image}),
      createCanvas(key,width,height) {
        canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        return {context:canvas.getContext('2d'), refresh() {}};
      },
      remove() {},
    },
    add:{graphics:()=>graphics, image:()=>sprite},
  };
  if (!renderer.drawCourtyardBend(scene,map,object,map.objects,center,size,options.rotation,depth,options))
    throw Error('돌담 모서리 연결을 확인할 수 없습니다.');
  return {layers, image:canvas, width:sprite.width, height:sprite.height,
    left:center.x-sprite.width/2, top:center.y-sprite.height/2};
}

export function wallScene(renderer, properties, profile, surface, join, rotation, image) {
  const map = wallMap(renderer, properties, surface);
  const options = {...renderer.resolveMapRenderOptions(map), rotation, shadowSurface:map};
  const size = {width:options.tileWidth,height:options.tileHeight};
  const project = position => renderer.projectSurfaceCell(position,map,options);
  const models = [join.leftId,join.rightId].map((id,index) => {
    const object = map.objects.find(o => o.id === id);
    const depth = renderer.resolveFieldSceneryDepth(object,map,options);
    const center = project(object.position);
    const model = index && join.turn
      ? bendModel(renderer,map,object,center,size,options,depth,image)
      : {...renderBillboard(renderer,properties,profile,center,{...options,reviewDepth:depth,reviewPosition:object.position}),image};
    return {...model,center,depth,position:object.position};
  });
  const [left,right] = models;
  const middle = model => project({...model.position,column:model.position.column+1});
  let contacts, seam;
  if (join.turn) {
    const lines = renderer.wallContactLines(join.turn,rotation,size);
    const absolute = p => ({x:p.x+right.center.x,y:p.y+right.center.y});
    contacts = lines.flat().map(absolute);
    seam = absolute(lines[1][0]);
  } else {
    const a = middle(left), b = middle(right);
    contacts = Array.from({length:straightSteps+1}, (_,i) => ({
      x:a.x+(b.x-a.x)*i/straightSteps, y:a.y+(b.y-a.y)*i/straightSteps,
    }));
    seam = contacts[straightSteps/2];
  }
  return {models, contacts, seam, size};
}

function opaque(model, profile, x, y) {
  const u = (x-model.left)/model.width, v = (y-model.top)/model.height;
  const col = Math.floor((model.flipX ? 1-u : u)*profile.width);
  const row = Math.floor(v*profile.height);
  return col>=0 && row>=0 && col<profile.width && row<profile.height
    && profile.alpha[row*profile.width+col]>contactAlphaThreshold;
}

function inspectJoin(scene, profile, turn, rotation) {
  const {models:[left,right],contacts,seam,size} = scene;
  // 곡선 시작 단면은 실측 바닥선에서 위로 검사한다. 직선은 양쪽 원본 알파를 대조한다.
  let overlapSamples = 0;
  for (let i=1;i<=20;i++) {
    const y = seam.y-size.height*i/40;
    if (opaque(left,profile,seam.x,y) && (turn || opaque(right,profile,seam.x,y))) overlapSamples++;
  }
  const layers = turn ? right.layers : [...left.layers,...right.layers];
  const lostPoints = [];
  contacts.forEach((point,i) => {
    if (!measureContact(point,layers).opacity) lostPoints.push(i+1);
  });
  // 타일 경계 위의 동일 농도층 두 조각을 중복 합성하지 않도록 각 담 안쪽에서 읽는다.
  const seamOpacity = Math.min(...[left,right].map(model=>{
    if (!measureContact(seam,model.layers).opacity) return 0;
    const dx = model.center.x-seam.x, dy = model.center.y-seam.y;
    const step = .01/Math.max(1,Math.hypot(dx,dy));
    return measureContact({x:seam.x+dx*step,y:seam.y+dy*step},model.layers).opacity;
  }));
  return {rotation, overlapSamples, seamOpacity, sampleCount:contacts.length,lostPoints};
}

export function reviewWallJoins(renderer, properties, profile, surfaces) {
  const joins = [];
  for (const [map,surface] of Object.entries(surfaces)) {
    for (const join of connections(renderer, wallMap(renderer,properties,surface))) {
      const directions = rotations.map(rotation => inspectJoin(
        wallScene(renderer,properties,profile,surface,join,rotation),profile,join.turn,rotation));
      joins.push({map,...join,directions});
    }
  }
  const issueCount = joins.filter(j=>j.directions.some(d=>!d.overlapSamples || !d.seamOpacity || d.lostPoints.length)).length;
  return {joins,issueCount};
}
