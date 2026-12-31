export const ALL_TOOL_FIELDS = 'all';

// 탐색 분야는 운영 카탈로그의 서비스 분류와 별도로 작업 목적을 나타낸다.
export const toolFieldLabels = new Map([
  ["images","이미지 생성·편집"], ["video","영상 생성·편집"], ["motion","모션·포즈"],
  ["sound-management","음악·효과음"], ["assets","에셋 편집·검수"], ["maps","지도 검수"],
  ["game-ui","게임 UI"], ["documents","문서·번역·협업"], ["system","시스템 운영"],
]);

const fieldByTool = new Map([
  ["story-editor","game-ui"],
  ["dwpose-generator","motion"], ["kimodo-generator","motion"], ["modeling-studio","motion"], ["animationgpt-generator","motion"],
  ["sprite-palette-tool","assets"], ["sprite-sheet-editor","assets"], ["asset-editor","assets"], ["building-editor","assets"], ["effect-editor","assets"],
]);

const fieldByCategory = new Map([
  ["image-generation","images"], ["animation-tool","video"], ["map-review","maps"],
  ["writer-agent","documents"], ["model-management","system"], ["system-management","system"],
]);

export function toolField(tool) {
  return fieldByTool.get(tool.id) || fieldByCategory.get(tool.category) || tool.category;
}

export function matchesToolField(tool, field) {
  // 기존 분야 책갈피는 분리 전 카탈로그의 결과 전체를 계속 보여 준다.
  return field === ALL_TOOL_FIELDS || toolField(tool)===field || tool.category===field;
}
