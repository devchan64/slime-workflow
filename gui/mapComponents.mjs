import {mapObjectKind} from './mapDraftIds.mjs';

const groups = {
  billboard: {id:'billboard', label:'빌보드'},
  tower: {id:'tower', label:'결계탑'},
  other: {id:'other', label:'기타 배치물'},
  effect: {id:'effect', label:'지형 효과'},
  building: {id:'building', label:'건물'},
  gate: {id:'gate', label:'웨이포인트'},
  guard: {id:'guard', label:'경비센터'},
  bridge: {id:'bridge', label:'다리'},
  decal: {id:'decal', label:'바닥 데칼'},
  ground: {id:'ground', label:'바닥 교체'},
  cliff: {id:'cliff', label:'벽면 교체'},
  spawn: {id:'spawn', label:'시작 지점'},
};
const objectLabels = new Map([
  [mapObjectKind.decoration, groups.billboard],
  ['ward-tower', groups.tower],
]);
const effectLabels = new Map([
  ['glow', '발광'], ['fireflies', '반딧불'], ['moths', '나방'], ['fog', '안개'],
]);

export function cellLabel(point) {
  return point ? `열 ${point.column} · 행 ${point.row}` : '위치 확인 불가';
}

// 같은 셀에 있는 여러 구성물을 유지한다. 연결 효과는 검증된 현재 배치에서 위치를 찾는다.
export function mapComponents(map) {
  const entries = [];
  const hosts = new Map();
  function add(group, item, point, extra = {}) {
    const valid = Number.isInteger(point?.column) && Number.isInteger(point?.row)
      && point.column >= 0 && point.column < map.columns && point.row >= 0 && point.row < map.rows;
    const position = valid ? {column:point.column, row:point.row} : null;
    const title = item.name || item.id || item.cityId || item.textureKey || group.label;
    const details = [item.id, item.textureKey, item.sprite?.textureKey, item.material,
      item.targetName, item.target, item.objectId, extra.effect, item.kind,
      item.end && '끝 ' + cellLabel(item.end)].filter(value => value && value !== title);
    const key = JSON.stringify([group.id, item.id ?? [title, position]]);
    const search = [group.label, title, ...details, cellLabel(position),
      position && [position.column, position.row].join(',')].filter(Boolean).join(' ').toLowerCase();
    entries.push({key, group, title, details, position, search, ...extra});
  }
  for (const item of map.objects ?? []) {
    hosts.set(item.id, item.position);
    add(objectLabels.get(item.kind) ?? groups.other, item, item.position,
      {billboardId:item.kind === mapObjectKind.decoration ? item.id : undefined});
  }
  for (const item of map.terrainEffects ?? []) {
    add(groups.effect, item, item.objectId ? hosts.get(item.objectId) : item.position,
      {effect:effectLabels.get(item.kind)});
  }
  for (const item of map.buildings ?? []) add(groups.building, item, item.origin, {buildingId:item.id});
  for (const item of map.connections ?? []) add(groups.gate, item, item);
  for (const item of map.guardCenters ?? []) add(groups.guard, item, item.renderPosition ?? item.position);
  for (const item of map.bridges ?? []) add(groups.bridge, item, item.start);
  for (const item of map.groundDecals ?? []) add(groups.decal, item, item.position);
  for (const item of map.groundOverrides ?? []) add(groups.ground, item, item.position);
  for (const item of map.cliffOverrides ?? []) add(groups.cliff, item, item.position);
  if (map.startPoint) add(groups.spawn, {}, map.startPoint);
  return entries;
}

export function filterComponents(entries, group, query) {
  const coordinates = query.trim().match(/^(\d+)\s*,\s*(\d+)$/);
  const words = query.trim().toLowerCase().split(/\s+/);
  return entries.filter(entry => (!group || group === entry.group.id)
    && (coordinates
      ? entry.position?.column === Number(coordinates[1]) && entry.position?.row === Number(coordinates[2])
      : words.every(word => entry.search.includes(word))));
}
