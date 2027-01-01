// 워크플로 화면의 읽기·검토 요청 경로다. 게이트웨이 명령명은 managementIds에서 관리한다.
export const managementRequestPaths = Object.freeze({
  battlefieldSourceRoot: "/management/map-assets/battlefields/",
  battleBackground: imageId => `/management/map-assets/files/assets/backgrounds/battle/${imageId}-main.png`,
  battleImpactImage: "/management/map-assets/files/assets/sprites/effects/battle/impact-burst-v1.png",
  battlefieldMaps: "/management/map-assets/battlefield-maps",
  billboardRegistrationReview: "/management/assistant/billboard-registration-review",
  capabilities: "/management/assistant/capabilities",
  command: "/management/command",
  gpuQueue: "/management/gpu-queue",
  gpuStatus: "/management/gpu-status",
  historyMarker: "/management/history-marker",
  historySummaries: "/management/history-summaries",
  historyTag: "/management/history-tag",
  kimodoPromptExamples: "/management/assistant/kimodo-prompt-examples",
  kimodoModelReadiness: "/management/assistant/model-readiness/kimodo",
  kimodoGenerationReview: "/management/assistant/kimodo-generation-review?serialized=true",
  kimodoJointWeights: "/management/assistant/kimodo-joint-weights",
  kimodoMultiviewReport: "/management/assistant/kimodo-multiview-report",
  managerSourceJson: "/manager-source.json",
  mannequinStages: "/management/assistant/mannequin-stages",
  minimaxBuildingGuides: "/management/assistant/minimax-building-guides",
  minimaxPolicy: "/management/minimax-policy",
  modelServices: "/management/assistant/model-services",
  operationsDiff: "/management/assistant/operations-diff",
  operationsGpu: "/management/assistant/operations-gpu",
  operationsJobs: "/management/assistant/operations-jobs",
  operationsPriorityReview: "/management/assistant/operations-priority-review",
  operationsRecoveryReview: "/management/assistant/operations-recovery-review",
  reviewCharacterJson: "/isloon-map-review/review-character.json",
  storyManuscript: "/management/assistant/story-manuscript/",
  storyPreview: "/management/assistant/story-preview",
  tools: "/management/assistant/tools",
  world: "/management/map-assets/world",
});

const hermesConversationPath = '/management/frame/hermes-agent/';

// 세션이 없는 독립 화면에서는 빈 쿼리 없이 대화 첫 화면으로 이동한다.
export function hermesConversationUrl(session) {
  if (!session) return hermesConversationPath;
  return hermesConversationPath + '?' + new URLSearchParams({ session });
}

const hermesMediaPath = "/management/assistant/hermes-media?path=";

export function hermesMediaUrl(path) {
  return hermesMediaPath + encodeURIComponent(path);
}
