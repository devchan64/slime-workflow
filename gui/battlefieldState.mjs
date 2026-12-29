export function validBattlefieldState(value) {
  if (
    !value ||
    !Array.isArray(value.choices) ||
    !value.choices.length ||
    typeof value.field !== 'string' ||
    typeof value.status !== 'string' ||
    typeof value.cameraReady !== 'boolean' ||
    typeof value.spawnRegionsVisible !== 'boolean' ||
    typeof value.blockedMarksVisible !== 'boolean'
  )
    return false;
  const ids = new Set();
  for (const row of value.choices) {
    if (
      !Array.isArray(row) ||
      row.length !== 2 ||
      typeof row[0] !== 'string' ||
      !row[0].trim() ||
      typeof row[1] !== 'string' ||
      !row[1].trim() ||
      ids.has(row[1])
    )
      return false;
    ids.add(row[1]);
  }
  return ids.has(value.field);
}

export function battlefieldLoadFailed(value) {
  return validBattlefieldState(value) && value.status.startsWith('전투필드 로드 실패:');
}

export function sameBattlefieldState(previous, next) {
  if (!validBattlefieldState(previous) || !validBattlefieldState(next)) return false;
  if (
    ['field', 'status', 'cameraReady', 'spawnRegionsVisible', 'blockedMarksVisible'].some(
      (key) => previous[key] !== next[key],
    ) ||
    previous.choices.length !== next.choices.length
  )
    return false;
  return previous.choices.every(
    (row, index) => row[0] === next.choices[index][0] && row[1] === next.choices[index][1],
  );
}

export function readBattlefieldMap(currentLocation) {
  const currentMapIdentifier = new URL(currentLocation).searchParams.get('map') ?? '';
  return /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(currentMapIdentifier) ? currentMapIdentifier : '';
}

export function updateBattlefieldMap(currentLocation, currentMapIdentifier) {
  if (currentMapIdentifier !== '' && !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(currentMapIdentifier))
    throw new Error('전투필드 맵 ID가 올바르지 않습니다.');
  const currentUpdatedLocation = new URL(currentLocation);
  if (currentMapIdentifier) currentUpdatedLocation.searchParams.set('map', currentMapIdentifier);
  else currentUpdatedLocation.searchParams.delete('map');
  currentUpdatedLocation.searchParams.delete('field');
  return currentUpdatedLocation;
}

export const UNASSIGNED_MAP = 'unassigned';
const MAP_REVIEW_PATH = '/management/frame/map-review/';
const MAP_KIND_QUERY = 'mapKind';
const OUTDOOR_MAP_KIND = 'field';

// 미연결은 전장 목록 필터이므로 야외 맵 ID로 넘기지 않는다.
export function outdoorReviewUrl(location, selectedMap) {
  const url = updateBattlefieldMap(location, selectedMap === UNASSIGNED_MAP ? '' : selectedMap);
  url.pathname = MAP_REVIEW_PATH;
  url.searchParams.set(MAP_KIND_QUERY, OUTDOOR_MAP_KIND);
  return url;
}
