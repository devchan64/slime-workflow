import {
  gameSurfacePolicy,
  rotateSurfacePosition,
  resolveMapRenderOptions,
  buildFieldCellGeometry,
  projectSurfaceCell,
  projectSurfaceVertex,
  containsSurfacePoint,
} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/field-renderer.mjs';

// 게임은 회전한 맵의 좌상단부터 깊이를 센다. 검수 화면의 투영 원점은 그대로 두고
// 반대 꼭짓점이 음수로 이동한 만큼만 보정해 외곽 배경이 지형 위로 올라오지 않게 한다.
export function reviewDepthOptions(map, rotation = 0) {
  const corner = rotateSurfacePosition({column: map.columns - 1, row: map.rows - 1}, rotation);
  const depthOrigin = {column: Math.max(0, -corner.column), row: Math.max(0, -corner.row)};
  return {rotation, depthOrigin};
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

// 서버의 최초 시선은 행 증가 방향이다. 좌우 반전할 때도 발 기준점을 같은 칸에 둔다.
export function orientTownReviewActor(currentCharacterSprite, currentCameraRotation) {
  const currentFacingVector = rotateSurfacePosition({column: 0, row: 1}, currentCameraRotation);
  if (currentFacingVector.column < currentFacingVector.row) {
    currentCharacterSprite.setFlipX(true);
    currentCharacterSprite.setOrigin(1 - currentCharacterSprite.originX, currentCharacterSprite.originY);
  }
}

// 서버 city_grid와 같이 고도표를 생략한 평지에도 높이 0의 바닥판을 둔다.
export function reviewTownSurface(currentTownMap) {
  const {columns, rows, elevations} = currentTownMap;
  return {...currentTownMap, ...gameSurfacePolicy(currentTownMap),
    elevations: elevations ?? Array.from({length: rows}, () => Array(columns).fill(0))};
}

// 평지의 아틀라스 타일은 공용 셀 렌더러를 거치지 않으므로 외곽 옆면만 가져온다.
export function flatTownWalls(currentCellPosition, currentTownSurface, currentRenderOptions) {
  const {column,row} = currentCellPosition;
  if (column > 0 && row > 0 && column < currentTownSurface.columns - 1 && row < currentTownSurface.rows - 1) return [];
  return buildFieldCellGeometry(currentCellPosition,currentTownSurface,currentRenderOptions)
    .filter(currentCellFace => !currentCellFace.top);
}

// 게임 카메라는 회전한 화면에서 건물 모서리가 속한 칸을 고른다.
// 원본 좌표부터 버리면 축이 뒤집힌 방향에서 이웃 지붕이나 절벽의 높이를 읽는다.
export function townVertexHeight(currentTownMap, currentVertexPoint, currentCameraRotation) {
  const currentViewPoint = rotateSurfacePosition(currentVertexPoint, currentCameraRotation);
  const currentGroundCell = rotateSurfacePosition({
    column: Math.floor(currentViewPoint.column),
    row: Math.floor(currentViewPoint.row),
  }, -currentCameraRotation);
  return currentTownMap.elevations?.[currentGroundCell.row]?.[currentGroundCell.column] ?? 0;
}
