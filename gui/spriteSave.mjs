import { markerType } from './spriteSheetIds.mjs';
const LEDGER_MERGE_CONFLICT = 'LedgerMergeConflict';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import { managementCommand } from './managementCommand.js';

export function toggleMarker(markers, clipId, frameIndex, type, checked) {
  const remaining = markers.filter(
    (item) =>
      item.clipId !== clipId ||
      item.type !== type ||
      (type !== markerType.hurtStart && item.frameIndex !== frameIndex),
  );
  return checked ? [...remaining, { clipId, frameIndex, type }] : remaining;
}

export function sameMarkers(left = [], right = []) {
  const keys = (items) =>
    items.map(({ clipId, frameIndex, type }) => JSON.stringify([clipId, frameIndex, type])).sort();
  return JSON.stringify(keys(left)) === JSON.stringify(keys(right));
}

// 발행 대기 중에는 읽기만 반복한다. 저장 요청은 재전송하지 않는다.
export async function readSavedSheet(
  load,
  saved,
  signal,
  wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
  {
    onWait = () => {},
    status = () =>
      managementCommand(managementServiceIds.mapAssets, managementCommandIds.databaseStatus, {}, { signal }),
  } = {},
) {
  const delays = [0, 300, 600, 1200, 2000, 3000, 4000, 5000];
  let mismatch;
  for (const delay of delays) {
    if (delay) await wait(delay);
    signal.throwIfAborted();
    try {
      const record = await load();
      signal.throwIfAborted();
      if (!saved?.expectedMarkers) return record;
      const matches = saved.metadataSha256
        ? record.metadataSha256 === saved.metadataSha256
        : record.metadataSha256 !== saved.previousHash;
      if (matches && sameMarkers(record.animation?.markers, saved.expectedMarkers)) return record;
      mismatch = null;
    } catch (problem) {
      signal.throwIfAborted();
      if (!/등록부와 스프라이트 해시가 다릅니다|등록 정보와 시트가 다릅니다/.test(problem.message))
        throw problem;
      mismatch = problem;
    }
    if (mismatch || delay >= 1200) {
      let ledger;
      try {
        ledger = (await status())?.tableLedger;
      } catch {
        signal.throwIfAborted();
      }
      signal.throwIfAborted();
      if (ledger?.last_error) {
        const reason = ledger.last_error === LEDGER_MERGE_CONFLICT ? '원장 변경 충돌' : ledger.last_error;
        throw new Error(
          '에셋 원장 발행 실패 · ' +
            reason +
            '. 저장을 반복하지 말고 충돌이나 발행 오류를 해결한 뒤 다시 불러오세요.',
        );
      }
      // 파일 교체와 DB 접수 사이에는 대기 건수가 잠시 0일 수 있다.
      if (mismatch && delay >= 1200 && !ledger?.pending_transactions) throw mismatch;
    }
    onWait();
  }
  throw new Error('원장 반영을 확인하지 못했습니다. 저장을 반복하지 말고 잠시 후 다시 불러오세요.');
}

// 같은 경로를 덮어쓴 경우와 같은 조건으로 다시 검색한 경우 모두 새 이미지를 요청한다.
export function sheetThumbnailUrl(source, item, searchRevision) {
  if (item.previewKey) return '/management/map-assets/sprite-cards/' + item.previewKey;
  const path = item.path.split('/').map(encodeURIComponent).join('/');
  return (
    '/management/map-assets/sprite-thumbnails/' +
    source +
    '/' +
    path +
    '?sha256=' +
    encodeURIComponent(item.sha256 ?? '') +
    '&search=' +
    searchRevision
  );
}

export function frameSizeLabel(sizes) {
  if (!sizes?.length) return '프레임 크기 미확인';
  const [width, height] = sizes[0];
  return `프레임 ${width} × ${height} px` + (sizes.length > 1 ? ` 외 ${sizes.length - 1}종` : '');
}

export function refreshSheetHash(items, source, record) {
  if (!items || !record.imageSha256) return items;
  const sizes = new Map();
  for (const { rect } of record.animation?.frames ?? []) {
    if (rect) sizes.set(rect.width + 'x' + rect.height, [rect.width, rect.height]);
  }
  const update = { sha256: record.imageSha256 };
  if ('previewKey' in record) update.previewKey = record.previewKey;
  if (record.animation) update.frameSizes = [...sizes.values()];
  return items.map((item) =>
    item.sheetSource === source && item.path === record.path ? { ...item, ...update } : item,
  );
}
