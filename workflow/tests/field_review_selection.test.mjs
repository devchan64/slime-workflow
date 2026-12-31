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
const { orientTownReviewActor, pickFieldReviewCell, pickFieldReviewSurface } = await import(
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
