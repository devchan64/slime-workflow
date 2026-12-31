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
const { townVertexHeight, reviewTownSurface, flatTownWalls, orientTownReviewActor, pickFieldReviewCell, pickFieldReviewSurface } = await import(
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
    orientTownReviewActor(currentReviewSprite, currentCameraRotation);
    assert.equal(currentReviewSprite.flipX, expectedActorFlip);
    assert.equal(currentReviewSprite.originX, expectedActorFlip ? .4 : .6);
    assert.equal(currentReviewSprite.originY, .9);
  }
});

test('고도표 없는 평지 도시도 회전마다 앞쪽 두 외곽에만 판 두께를 그린다', () => {
  const currentTownMap = {columns:4, rows:3, safeTown:true};
  const currentTownSurface = reviewTownSurface(currentTownMap);
  assert.equal(currentTownMap.elevations, undefined);
  for (const rotation of [0,1,2,3]) {
    const currentRenderOptions = {rotation,tileWidth:80,tileHeight:40,elevationHeight:10,baseThickness:8};
    const currentWallFaces = [];
    for (let row=0; row<3; row++) for (let column=0; column<4; column++) {
      currentWallFaces.push(...flatTownWalls({column,row},currentTownSurface,currentRenderOptions));
    }
    assert.equal(currentWallFaces.length,7);
    for (const {points} of currentWallFaces) assert.equal(points[3].y-points[0].y,8);
  }
});

test('회전된 건물 모서리는 화면 기준 아래 칸의 고도를 쓰고 정수 칸은 고정한다', () => {
  const currentTownMap = {elevations:[[2,3],[0,1]]};
  for (const [currentCameraRotation, expectedGroundHeight] of [2,0,1,3].entries()) {
    assert.equal(townVertexHeight(currentTownMap,{column:.5,row:.5},currentCameraRotation),expectedGroundHeight);
    assert.equal(townVertexHeight(currentTownMap,{column:1,row:0},currentCameraRotation),3);
    assert.equal(townVertexHeight(currentTownMap,{column:-1,row:0},currentCameraRotation),0);
  }
});
