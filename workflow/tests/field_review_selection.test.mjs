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
const { pickFieldReviewCell, pickFieldReviewSurface } = await import(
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
