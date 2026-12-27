import {PREVIEW_CANVAS_ID, canvasOperation, frameTarget} from './spriteCanvasIds.mjs';
export default (
  currentFrameRows,
  currentTargetMode,
  currentSelectedFrames,
  currentOperation,
  currentCanvasElement = document.getElementById(PREVIEW_CANVAS_ID),
) => {
  const currentEditorState = currentCanvasElement?.spriteEditorState;
  try {
    const currentSourceRows = Array.isArray(currentFrameRows) ? currentFrameRows : currentFrameRows?.data;
    if (
      currentSourceRows?.some((currentRow) =>
        currentRow.some((value) => value == null || String(value).trim() === ''),
      )
    )
      throw Error('프레임 표의 빈 입력을 먼저 채우세요. 아무 프레임도 변경하지 않았습니다.');
    const currentRows = currentSourceRows?.map((currentRow) => currentRow.map(Number));
    if (!currentEditorState || JSON.stringify(currentRows) !== currentEditorState.signature)
      throw Error('시트를 불러오고 미리보기를 확인하세요.');
    const formatCurrentRows = (currentValues) => ({
      ...(!Array.isArray(currentFrameRows) ? currentFrameRows : {}),
      data: currentValues,
    });
    if (currentOperation === canvasOperation.discard) {
      currentEditorState.drafts = {};
      if ('referenceBeforeDraft' in currentEditorState) {
        const previous = currentEditorState.referenceBeforeDraft;
        currentEditorState.bodyReference = previous;
        currentEditorState.headValues = previous ? { [previous.frame - 1]: previous.headY } : {};
        delete currentEditorState.referenceBeforeDraft;
      }
      return [currentFrameRows, '적용 전 드래그를 취소했습니다. 반영된 좌표는 유지됩니다.'];
    }
    if (currentOperation === canvasOperation.undo) {
      if (!currentEditorState.undo.length) throw Error('실행 취소할 적용 이력이 없습니다.');
      const currentPreviousRows = currentEditorState.undo.pop();
      currentEditorState.expectedSignature = JSON.stringify(currentPreviousRows);
      return [formatCurrentRows(currentPreviousRows), '직전 캔버스 적용을 취소했습니다.'];
    }
    const currentOriginalRow = currentRows[currentEditorState.index],
      currentDraftRow = currentEditorState.drafts[currentEditorState.index];
    if (!currentDraftRow || JSON.stringify(currentDraftRow) === JSON.stringify(currentOriginalRow))
      throw Error('반영할 변경이 없습니다. 캔버스에서 먼저 드래그하세요.');
    const currentTargets =
      currentTargetMode === frameTarget.all
        ? currentRows.map((currentRow, currentIndex) => currentIndex)
        : currentTargetMode === frameTarget.current
          ? [currentEditorState.index]
          : (currentSelectedFrames || []).map((currentNumber) => Number(currentNumber) - 1);
    if (
      !currentTargets.length ||
      currentTargets.some(
        (currentIndex) =>
          !Number.isInteger(currentIndex) || currentIndex < 0 || currentIndex >= currentRows.length,
      )
    )
      throw Error('불러온 시트에 있는 프레임을 선택하세요.');
    const currentLeftMargin = currentDraftRow[0] - currentOriginalRow[0],
      currentTopMargin = currentDraftRow[1] - currentOriginalRow[1];
    const currentRightMargin = currentOriginalRow[2] - currentLeftMargin - currentDraftRow[2],
      currentBottomMargin = currentOriginalRow[3] - currentTopMargin - currentDraftRow[3];
    const currentUpdatedRows = currentRows.map((currentRow) => [...currentRow]);
    for (const currentIndex of currentTargets) {
      const currentTargetRow = currentUpdatedRows[currentIndex];
      currentTargetRow[0] += currentLeftMargin;
      currentTargetRow[1] += currentTopMargin;
      currentTargetRow[2] -= currentLeftMargin + currentRightMargin;
      currentTargetRow[3] -= currentTopMargin + currentBottomMargin;
      currentTargetRow[4] += currentDraftRow[4] - currentOriginalRow[4];
      currentTargetRow[5] += currentDraftRow[5] - currentOriginalRow[5];
      if (
        currentTargetRow[2] <= 0 ||
        currentTargetRow[3] <= 0 ||
        currentTargetRow.slice(4).some((value) => !Number.isFinite(value) || Math.abs(value) > 16777216)
      )
        throw Error(
          `${currentIndex + 1}번 프레임 범위 오류 · 적용 후 크롭 ${currentTargetRow[2]}×${currentTargetRow[3]}px, 앵커 (${currentTargetRow[4]}, ${currentTargetRow[5]})px. 아무 프레임도 변경하지 않았습니다. 변경량을 줄이거나 반영 대상을 ‘현재 프레임’으로 바꾸세요.`,
        );
    }
    currentEditorState.undo.push(currentRows);
    if (currentEditorState.undo.length > 30) currentEditorState.undo.shift();
    currentEditorState.expectedSignature = JSON.stringify(currentUpdatedRows);
    return [
      formatCurrentRows(currentUpdatedRows),
      `${currentTargets.length}개 프레임 적용 · 에셋에는 아직 저장하지 않았습니다.`,
    ];
  } catch (currentApplyError) {
    return [currentFrameRows, currentApplyError.message];
  }
};
