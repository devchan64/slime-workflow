import {
  gameSurfacePolicy,
  toView, rotatedSurface, projectGameCell, cliffFaces, MAP_ORIGIN,
  resolveActorSpriteMirror, HUMAN_SCREEN_DIRECTION, applyActorSpriteAnchor,
  resolveMapRenderOptions,
  buildFieldCellGeometry,
  projectSurfaceCell,
  projectSurfaceVertex,
  containsSurfacePoint,
} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/field-renderer.mjs';

const worldOriginCell = Object.freeze({column:0, row:0});
const initialActorFacing = 'row_positive';

export function reviewDepthOptions(map, rotation = 0) {
  return {rotation, depthOrigin: toView(worldOriginCell, map, rotation)};
}

// 검수 어댑터는 공용 렌더러의 면 목록으로 화면 범위와 선택만 계산한다.
export function createFieldReviewFrame(map, currentQuarterTurns) {
  const currentMapSurface = {...map, ...gameSurfacePolicy(map)};
  const currentRenderOptions = {
    ...resolveMapRenderOptions(currentMapSurface),
    ...reviewDepthOptions(map, currentQuarterTurns),
  };
  const currentCellRecords = [];
  for (let currentRowIndex = 0; currentRowIndex < currentMapSurface.rows; currentRowIndex++)
    for (let currentColumnIndex = 0; currentColumnIndex < currentMapSurface.columns; currentColumnIndex++) {
      const currentCellPosition = { column: currentColumnIndex, row: currentRowIndex };
      currentCellRecords.push({
        cell: currentCellPosition,
        faces: buildFieldCellGeometry(currentCellPosition, currentMapSurface, currentRenderOptions),
        depth: projectSurfaceVertex(currentCellPosition, currentRenderOptions).y,
        center: projectSurfaceCell(currentCellPosition, currentMapSurface, currentRenderOptions),
      });
    }
  currentCellRecords.sort(
    (currentFirstCell, currentSecondCell) =>
      currentFirstCell.depth - currentSecondCell.depth ||
      currentFirstCell.cell.row - currentSecondCell.cell.row,
  );
  return {
    cells: currentCellRecords,
    points: currentCellRecords.flatMap((currentCellRecord) =>
      currentCellRecord.faces.flatMap((currentFaceRecord) => currentFaceRecord.points),
    ),
    options: currentRenderOptions,
  };
}
// 마지막에 그린 면이 앞쪽이다. 도구가 선택할 수 없는 면이어도 그 뒤의 셀을 그대로 가린다.
function findVisibleFieldFace(currentScreenPoint, currentFieldFrame) {
  const renderedFieldCells = currentFieldFrame.cells;
  for (let fieldCellIndex = renderedFieldCells.length - 1; fieldCellIndex >= 0; fieldCellIndex--) {
    const currentFieldCell = renderedFieldCells[fieldCellIndex];
    for (let cellFaceIndex = currentFieldCell.faces.length - 1; cellFaceIndex >= 0; cellFaceIndex--) {
      const currentCellFace = currentFieldCell.faces[cellFaceIndex];
      if (containsSurfacePoint(currentScreenPoint, currentCellFace.points)) {
        return { cell: currentFieldCell.cell, face: currentCellFace };
      }
    }
  }
  return null;
}

export function pickFieldReviewCell(currentScreenPoint, currentFieldFrame) {
  return pickFieldReviewSurface(currentScreenPoint, currentFieldFrame, false);
}

export function pickFieldReviewSurface(
  currentScreenPoint,
  currentFieldFrame,
  currentSideRequired,
  currentIncludeGeometry = false,
) {
  const visibleFieldFace = findVisibleFieldFace(currentScreenPoint, currentFieldFrame);
  if (!visibleFieldFace || Boolean(visibleFieldFace.face.top) === currentSideRequired) return null;
  if (!currentIncludeGeometry) return visibleFieldFace.cell;
  return {
    ...visibleFieldFace.cell,
    points: visibleFieldFace.face.points,
    kind: visibleFieldFace.face.top ? '바닥' : '옆면',
  };
}

// 검수 기본 인물은 서버 입장 시선으로 시작하고, 스토리 배우는 자체 시선을 유지한다.
export function orientMapReviewActor(currentCharacterSprite, currentCameraRotation, currentCharacterFrame) {
  const shouldMirrorSprite = resolveActorSpriteMirror(
    initialActorFacing, currentCameraRotation, HUMAN_SCREEN_DIRECTION, true);
  currentCharacterSprite.setFlipX(shouldMirrorSprite);
  applyActorSpriteAnchor(currentCharacterSprite, currentCharacterFrame, shouldMirrorSprite);
}

// 서버 city_grid가 생략된 고도표를 채우는 것과 동일하게 평지의 외곽 면을 확보한다.
export function reviewTownSurface(currentTownMap) {
  const {columns, rows, elevations} = currentTownMap;
  return {...currentTownMap, ...gameSurfacePolicy(currentTownMap),
    elevations: elevations ?? Array.from({length: rows}, () => Array(columns).fill(0))};
}

// 게임 버퍼의 좌상단을 검수 캔버스 원점으로 옮긴다. 높이는 엔진이 회전 후 계산한다.
export function createTownCamera(currentTownMap, currentCameraRotation) {
  const currentTownSurface = reviewTownSurface(currentTownMap);
  const rotatedTownSurface = rotatedSurface(currentTownSurface, currentCameraRotation);
  const currentDepthOptions = reviewDepthOptions(currentTownMap, currentCameraRotation);
  const currentViewOrigin = projectSurfaceVertex(currentDepthOptions.depthOrigin, {
    ...resolveMapRenderOptions(rotatedTownSurface), originX: MAP_ORIGIN.x, originY: MAP_ORIGIN.y,
  });
  function localScreenPoint(gameScreenPoint) {
    return {x: gameScreenPoint.x - currentViewOrigin.x, y: gameScreenPoint.y - currentViewOrigin.y};
  }
  function projectTownVertex(currentVertexPoint) {
    const currentViewCell = toView(currentVertexPoint, currentTownMap, currentCameraRotation);
    const projectedScreenPoint = localScreenPoint(projectGameCell(currentViewCell, rotatedTownSurface));
    // 건물로 카메라를 이동할 때만 화면 높이 보정값을 전달한다.
    projectedScreenPoint.y -= currentVertexPoint.height ?? 0;
    return projectedScreenPoint;
  }
  function flatTownWalls(currentCellPosition) {
    const currentViewCell = toView(currentCellPosition, currentTownMap, currentCameraRotation);
    const currentWallFaces = cliffFaces(currentViewCell, rotatedTownSurface)
      .map(currentFacePoints => currentFacePoints.map(localScreenPoint));
    return {currentViewCell, currentWallFaces};
  }
  return {currentTownSurface, rotatedTownSurface, currentDepthOptions, projectTownVertex, flatTownWalls};
}
