// DB 연결 여부와 로컬 맵 검증 결과는 독립적으로 보고된다.
export const databaseStatus = Object.freeze({available: 'available', unavailable: 'unavailable'});
export const mapSourceStatus = Object.freeze({matched: 'matched', mismatch: 'mismatch'});
export const mapSaveState = Object.freeze({clear: 'clear', busy: 'busy', pending: 'pending'});

// 저장 모드와 달리 차단 사유는 제안과 초안 모두에 적용된다.
export const mapSaveBlock = Object.freeze({database: 'database', interrupted: 'interrupted'});

export const snapshotState = Object.freeze({pending:'pending', running:'running', completed:'completed', failed:'failed'});
