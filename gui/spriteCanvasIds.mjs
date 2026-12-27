export const PREVIEW_CANVAS_ID = 'sprite-sheet-alignment-preview';
export const canvasOperation = Object.freeze({apply:'apply', discard:'discard', undo:'undo'});

// 기존 캔버스 호출부와 주고받는 값은 표시 언어와 무관하게 유지한다.
export const frameTarget = Object.freeze({all:'전체', current:'현재 프레임', selected:'선택 프레임'});
export const canvasMode = Object.freeze({crop:'크롭', anchor:'배치 앵커', head:'머리 기준', front:'전면 기준선'});
