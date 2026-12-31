import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

// 게시 시 치환되는 버전 경로만 로컬 렌더러 원본에 연결한다.
const mapSourceDirectory = new URL('../../gui/ui/map/', import.meta.url);
const fieldRendererDirectory = new URL('vendor/field-renderer/', mapSourceDirectory);
const fieldAdapterSource = readFileSync(new URL('field-map-renderer.js', mapSourceDirectory), 'utf8').replace(
  './vendor/field-renderer/__FIELD_RENDERER_VERSION__/',
  fieldRendererDirectory.href,
);
const { createTownCamera, orientMapReviewActor, pickFieldReviewCell, pickFieldReviewSurface } = await import(
  'data:text/javascript,' + encodeURIComponent(fieldAdapterSource)
);
const visiblePolygonPoints = [
  { x: 0, y: 0 },
  { x: 10, y: 0 },
  { x: 10, y: 10 },
  { x: 0, y: 10 },
];
const selectionScreenPoint = { x: 5, y: 5 };

test('가장 앞의 옆면은 뒤쪽 바닥 선택을 막고 원래 그리기 순서를 유지한다', () => {
  const bottomCellPosition = { column: 1, row: 0 };
  const frontCellPosition = { column: 2, row: 0 };
  const fieldReviewFrame = {
    cells: [
      { cell: bottomCellPosition, faces: [{ top: true, points: visiblePolygonPoints }] },
      {
        cell: frontCellPosition,
        faces: [
          { top: true, points: visiblePolygonPoints },
          { top: false, points: visiblePolygonPoints },
        ],
      },
    ],
  };
  const originalFrameData = structuredClone(fieldReviewFrame);
  assert.equal(pickFieldReviewCell(selectionScreenPoint, fieldReviewFrame), null);
  assert.deepEqual(pickFieldReviewSurface(selectionScreenPoint, fieldReviewFrame, true, true), {
    ...frontCellPosition,
    points: visiblePolygonPoints,
    kind: '옆면',
  });
  assert.deepEqual(fieldReviewFrame, originalFrameData);
});

test('바닥 위와 화면 밖의 좌표를 구분한다', () => {
  const selectedCellPosition = { column: 0, row: 0 };
  const fieldReviewFrame = {
    cells: [{ cell: selectedCellPosition, faces: [{ top: true, points: visiblePolygonPoints }] }],
  };
  assert.equal(pickFieldReviewCell(selectionScreenPoint, fieldReviewFrame), selectedCellPosition);
  assert.equal(pickFieldReviewSurface(selectionScreenPoint, fieldReviewFrame, true), null);
  assert.equal(pickFieldReviewCell({ x: 11, y: 11 }, fieldReviewFrame), null);
});

test('직사각형 지도 네 시점에서 지면과 소품의 깊이는 게임의 회전된 셀 순서를 따른다', async () => {
  const {reviewDepthOptions} = await import('data:text/javascript,' + encodeURIComponent(fieldAdapterSource));
  const {resolveFieldSurfaceDepth, resolveFieldSceneryDepth} = await import(
    new URL('field-renderer.mjs', fieldRendererDirectory)
  );
  const map = {columns: 7, rows: 4};
  const base = resolveFieldSurfaceDepth({column: 0, row: 0}, map);
  for (let column = 0; column < map.columns; column++) {
    for (let row = 0; row < map.rows; row++) {
      const cell = {column, row};
      const views = [cell, {column: 3-row, row: column}, {column: 6-column, row: 3-row}, {column: row, row: 6-column}];
      for (const [rotation, view] of views.entries()) {
        const options = reviewDepthOptions(map, rotation);
        const depth = resolveFieldSurfaceDepth(cell, map, options);
        assert.equal(depth, resolveFieldSurfaceDepth(view, map));
        assert.ok(depth >= base);
        const decoration = {kind: 'decoration', position: cell, tileAnchor: 'center'};
        assert.equal(resolveFieldSceneryDepth(decoration, map, options),
          resolveFieldSceneryDepth({...decoration, position: view}, map));
      }
    }
  }
});

test('도시 기본 시선과 비대칭 발 기준점은 게임의 네 회전을 따른다', () => {
  for (const [currentCameraRotation, expectedActorFlip] of [true,true,false,false].entries()) {
    const currentReviewSprite = {
      originX: .6, originY: .9, flipX: false,
      setFlipX(value) { this.flipX = value; },
      setOrigin(x,y) { this.originX = x; this.originY = y; },
    };
    orientMapReviewActor(currentReviewSprite, currentCameraRotation, {anchor:{x:6,y:9},rect:{width:10,height:10}});
    assert.equal(currentReviewSprite.flipX, expectedActorFlip);
    assert.equal(currentReviewSprite.originX, expectedActorFlip ? .4 : .6);
    assert.equal(currentReviewSprite.originY, .9);
  }
});

test('고도표 없는 평지 도시도 회전마다 앞쪽 두 외곽에만 판 두께를 그린다', () => {
  const currentTownMap = {columns:4, rows:3, safeTown:true};
  for (const currentCameraRotation of [0,1,2,3]) {
    const {flatTownWalls,projectTownVertex} = createTownCamera(currentTownMap,currentCameraRotation);
    const currentWallFaces = [];
    for (let row=0; row<3; row++) for (let column=0; column<4; column++) {
      const currentCellPosition = {column,row};
      const currentCellCenter = projectTownVertex(currentCellPosition);
      for (const currentWallPoints of flatTownWalls(currentCellPosition).currentWallFaces) {
        assert.equal(currentWallPoints[3].y-currentWallPoints[0].y,8);
        assert.ok(currentWallPoints.some(point=>point.x===currentCellCenter.x && point.y===currentCellCenter.y+20));
        currentWallFaces.push(currentWallPoints);
      }
    }
    assert.equal(currentWallFaces.length,7);
  }
  assert.equal(currentTownMap.elevations, undefined);
});

test('회전한 도시 모서리와 정수 칸의 고도는 카메라 원점 이동 뒤에도 보존된다', () => {
  const currentTownMap = {columns:3,rows:2,safeTown:true,elevations:[[2,3,0],[0,1,0]]};
  const expectedCornerPoints = [[0,0],[-40,0],[0,-30],[40,-30]];
  const expectedCellPoints = [[40,-10],[-40,-10],[-40,-50],[40,-50]];
  for (const currentCameraRotation of [0,1,2,3]) {
    const {projectTownVertex} = createTownCamera(currentTownMap,currentCameraRotation);
    const currentCornerPoint = projectTownVertex({column:.5,row:.5});
    assert.deepEqual([currentCornerPoint.x,currentCornerPoint.y],expectedCornerPoints[currentCameraRotation]);
    const currentCellPoint = projectTownVertex({column:1,row:0});
    assert.deepEqual([currentCellPoint.x,currentCellPoint.y],expectedCellPoints[currentCameraRotation]);
    assert.equal(projectTownVertex({column:1,row:0,height:40}).y,currentCellPoint.y-40);
  }
});

test('야외 지도 회전 후 화면 중앙을 선택하면 원래 편집 칸으로 돌아간다', async () => {
  const {createFieldReviewFrame} = await import('data:text/javascript,' + encodeURIComponent(fieldAdapterSource));
  const fieldMapRecord = {
    columns: 5, rows: 3, elevations: Array.from({length: 3}, () => Array(5).fill(0)),
    terrainCodes: {g: 'grass'}, terrainRows: Array(3).fill('ggggg'), blocked: [], objects: [],
  };
  for (const cameraQuarterTurns of [0, 1, 2, 3]) {
    const fieldReviewFrame = createFieldReviewFrame(fieldMapRecord, cameraQuarterTurns);
    for (const {cell: originalMapCell, center: projectedCellCenter} of fieldReviewFrame.cells) {
      assert.deepEqual(pickFieldReviewCell(projectedCellCenter, fieldReviewFrame), originalMapCell);
    }
  }
});
