// 게이트웨이 응답은 표 식별자를 별도로 제공하지 않으므로 이 모듈에서만 제목으로 종류를 구분한다.
export const GPU_QUEUE_TITLE = 'GPU 대기열';
export const GPU_RESERVATION_TITLE = 'GPU 예약';
const OPERATIONS_PAGE_SIZE = 30;
const OPERATIONS_COLUMN_COUNT = 5;
const GPU_QUEUE_MIN_COLUMNS = 5;
const OPERATIONS_FIRST_PAGE = 'first';
const OPERATIONS_OLDER_PAGE = 'older';
const OPERATIONS_NEWER_PAGE = 'newer';

function validGpuTable(gpuTableRecord) {
  if (typeof gpuTableRecord?.available !== 'boolean' || typeof gpuTableRecord.summary !== 'string') return false;
  if (!gpuTableRecord.available) return true;
  const {columns, rows, inspection_targets: inspectionTargets} = gpuTableRecord;
  if (!Array.isArray(columns) || !columns.every(columnTitleText => typeof columnTitleText === 'string')) return false;
  if (gpuTableRecord.title === GPU_QUEUE_TITLE && columns.length < GPU_QUEUE_MIN_COLUMNS) return false;
  if (inspectionTargets !== undefined && (!Array.isArray(inspectionTargets) || inspectionTargets.length !== rows?.length)) return false;
  return Array.isArray(rows) && rows.every(gpuTableRow =>
    Array.isArray(gpuTableRow) && gpuTableRow.length === columns.length &&
    gpuTableRow.every(tableCellValue => typeof tableCellValue === 'string' || typeof tableCellValue === 'number'));
}

export function validGpuTables(gpuTableRecords) {
  return Array.isArray(gpuTableRecords) && gpuTableRecords.length === 2 &&
    [GPU_QUEUE_TITLE, GPU_RESERVATION_TITLE].every(expectedTableTitle =>
      gpuTableRecords.some(gpuTableRecord => gpuTableRecord?.title === expectedTableTitle)) &&
    gpuTableRecords.every(validGpuTable);
}

function expectedOperationsOffset(pageMoveDirection, previousPageRecord) {
  if (pageMoveDirection === OPERATIONS_OLDER_PAGE) return previousPageRecord?.next_offset;
  if (pageMoveDirection === OPERATIONS_NEWER_PAGE) return Math.max(0, (previousPageRecord?.offset ?? 0) - OPERATIONS_PAGE_SIZE);
  return 0;
}

export function validOperationsPage(operationsPageResponse, requestedQueryText, requestedStatusFilter, pageMoveDirection, previousPageRecord) {
  const {page, summary, rows, statuses} = operationsPageResponse ?? {};
  if (typeof summary !== 'string' || !Array.isArray(rows) || typeof page?.query !== 'string') return false;
  if (!rows.every(operationResultRow => Array.isArray(operationResultRow) &&
      operationResultRow.length === OPERATIONS_COLUMN_COUNT && operationResultRow.every(tableCellText => typeof tableCellText === 'string'))) return false;
  if (page.status !== requestedStatusFilter || !Number.isInteger(page.offset) || page.offset < 0 ||
      page.offset !== expectedOperationsOffset(pageMoveDirection, previousPageRecord)) return false;
  if (page.next_offset !== null && (!Number.isInteger(page.next_offset) || page.next_offset <= page.offset)) return false;
  if (typeof page.snapshot !== 'string' || !/^[a-f0-9]{64}$/.test(page.snapshot)) return false;
  const readingFirstPage = pageMoveDirection === OPERATIONS_FIRST_PAGE;
  if (!readingFirstPage && page.snapshot !== previousPageRecord?.snapshot) return false;

  // 비 ASCII 검색어는 서버가 정규화한 첫 페이지의 검색어를 이후 페이지의 기준으로 쓴다.
  const trimmedQueryText = requestedQueryText.trim();
  if (/^[\x00-\x7f]*$/.test(trimmedQueryText)) {
    if (page.query !== trimmedQueryText.toLowerCase()) return false;
  } else if (!readingFirstPage && page.query !== previousPageRecord?.query) return false;
  return !statuses || (typeof statuses === 'object' && !Array.isArray(statuses) &&
    Object.values(statuses).every(statusLabelText => typeof statusLabelText === 'string'));
}

const CAPTURE_SERVICE = 'review-capture';
const UNKNOWN_CELL = '미확인';

// 대기열 응답에 별도 상태 코드가 없어 기존 열 순서와 미확인 표기를 여기서 해석한다.
export function queueRowActions(row) {
  const [, service, , source, requestId] = row;
  return {
    source,
    canPrioritize: source !== UNKNOWN_CELL,
    canInspectCapture: service === CAPTURE_SERVICE && source === CAPTURE_SERVICE && requestId !== UNKNOWN_CELL,
  };
}
