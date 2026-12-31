import { managementCommand } from '../../managementCommand.js';
import { managementServiceIds } from '../../managementIds.mjs';
export const studioServiceName = managementServiceIds.modelingStudio;
export const studioCommandNames = Object.freeze({
  inspectMotion: 'studio-inspect-motion',
  inspectSurface: 'studio-inspect-surface',
  previewGeometry: 'studio-preview-geometry',
  applyGeometry: 'studio-apply-geometry',
  list: 'studio-list',
  read: 'studio-read',
  file: 'studio-file',
  create: 'studio-create',
  model: 'studio-model',
  curve: 'studio-curve',
  motion: 'studio-motion',
  restore: 'studio-restore',
  improve: 'studio-improve',
  evaluate: 'studio-evaluate',
  refine: 'studio-refine',
  optimize: 'studio-optimize',
  silhouette: 'studio-silhouette',
  trajectory: 'studio-trajectory',
});
export const studioFileKinds = Object.freeze({
  model: 'model',
  baked: 'baked',
  tracks: 'tracks',
  heatmap: 'heatmap',
  comparison: 'comparison',
  cameraSheet: 'cameraSheet',
  poseSheet: 'poseSheet',
  mask: 'mask',
  report: 'report',
});
export const studioStageNames = Object.freeze({
  source: 'source',
  body: 'body',
  auto: 'auto',
  final: 'final',
  model: 'model',
});
export const studioStageLabels = Object.freeze({
  source: 'GPT 원본',
  body: '리타기팅',
  auto: '자동 궤적',
  final: '수정 · IK',
  model: '모델',
});
export const studioEditOperations = Object.freeze({
  sculpt: 'sculpt',
  mirror: 'mirror',
  weight: 'weight',
  primitive: 'primitive',
  pose: 'pose',
  bone: 'bone',
  bind: 'bind',
  equip: 'equip',
  reduce: 'reduce',
  material: 'material',
});
export const studioShapeNames = Object.freeze({
  sphere: 'sphere',
  box: 'box',
});
export const studioProjectQuery = 'project';
export const executeStudioCommand = (studioCommandName, commandPayloadData = {}) =>
  managementCommand(studioServiceName, studioCommandName, commandPayloadData);
export const decodeStudioBytes = (encodedFileData) =>
  Uint8Array.from(atob(encodedFileData), (encodedByteCharacter) => encodedByteCharacter.charCodeAt(0));
export const readStudioFile = async (
  { project: projectNameValue, revision: projectRevisionNumber },
  studioFileKind,
) =>
  (
    await executeStudioCommand(studioCommandNames.file, {
      project: projectNameValue,
      revision: projectRevisionNumber,
      kind: studioFileKind,
    })
  ).data;
export async function encodeStudioFile(selectedFileObject) {
  if (!selectedFileObject || selectedFileObject.size > 32 * 1024 * 1024)
    throw new Error('32MiB 이하 파일을 선택하세요.');
  const inputFileBytes = new Uint8Array(await selectedFileObject.arrayBuffer());
  let binaryStringValue = '';
  for (let byteStartOffset = 0; byteStartOffset < inputFileBytes.length; byteStartOffset += 16384)
    binaryStringValue += String.fromCharCode(
      ...inputFileBytes.subarray(byteStartOffset, byteStartOffset + 16384),
    );
  return btoa(binaryStringValue);
}
export function downloadStudioBlob(outputFileName, downloadBlobData) {
  const objectDownloadUrl = URL.createObjectURL(downloadBlobData);
  const downloadAnchorElement = document.createElement('a');
  downloadAnchorElement.href = objectDownloadUrl;
  downloadAnchorElement.download = outputFileName;
  downloadAnchorElement.click();
  setTimeout(() => URL.revokeObjectURL(objectDownloadUrl), 30000);
}

export const studioWorkspaceStages = Object.freeze({
  model: 'model',
  rig: 'rig',
  motion: 'motion',
  review: 'review',
  output: 'output',
});
export const studioWorkspaceLabels = Object.freeze({
  model: '모델링',
  rig: '리깅',
  motion: '모션',
  review: '검수',
  output: '내보내기',
});
