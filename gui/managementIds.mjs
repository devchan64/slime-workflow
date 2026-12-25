// 게이트웨이에 보내는 식별자다. 화면 표시명이나 번역 문구로 요청을 분기하지 않는다.
export const managementServiceIds = Object.freeze({
  characterAnimation: "character-animation",
  hermesAgent: "hermes-agent",
  writerAgent: "writer-agent",
});

export const managementCommandIds = Object.freeze({
  logs: "logs",
  sheetImage: "sheet-image",
  sheetSearch: "sheet-search",
  writerState: "writer-state",
  writerToken: "writer-token",
});
