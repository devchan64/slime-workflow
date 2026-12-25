// 반투명 외곽의 잡음을 제외하고 크롭 안의 머리와 밑창 경계를 찾는다.
export function measureMotionBounds(currentFrameRows, readFramePixels) {
  if (!currentFrameRows.length) throw Error('측정할 프레임이 없습니다.');
  return currentFrameRows.map((currentFrameRow, currentFrameIndex) => {
    const { width, height, anchorY } = currentFrameRow;
    const currentPixelData = readFramePixels(currentFrameRow);
    let firstOpaqueRow = Number(height),
      lastOpaqueBoundary = 0;
    for (let currentPixelIndex = 3; currentPixelIndex < currentPixelData.length; currentPixelIndex += 4) {
      if (currentPixelData[currentPixelIndex] <= 90) continue;
      const currentPixelRow = Math.floor(currentPixelIndex / (4 * width));
      firstOpaqueRow = Math.min(firstOpaqueRow, currentPixelRow);
      lastOpaqueBoundary = currentPixelRow + 1;
    }
    if (!lastOpaqueBoundary) throw Error(currentFrameIndex + 1 + '번 프레임의 실루엣이 비어 있습니다.');
    return { height: lastOpaqueBoundary - firstOpaqueRow, foot: lastOpaqueBoundary - Number(anchorY) };
  });
}

// 한 주기의 평균 높이와 밑창 위치를 일치시킨다. 보행 중 상하 운동은 보존한다.
export function fitWalkingMotion(
  idleFrameBounds,
  walkingFrameBounds,
  idleReferenceHeight,
  walkReferenceHeight,
  gameDisplayHeight,
  walkingFrameRows,
) {
  function averageMotionValue(currentFrameBounds, currentFieldName) {
    return (
      currentFrameBounds.reduce(
        (runningFieldSum, currentFrameBound) => runningFieldSum + currentFrameBound[currentFieldName],
        0,
      ) / currentFrameBounds.length
    );
  }
  const idleAverageHeight =
    (averageMotionValue(idleFrameBounds, 'height') * gameDisplayHeight) / idleReferenceHeight;
  const walkingAverageHeight = averageMotionValue(walkingFrameBounds, 'height');
  const fittedReferenceHeight = (walkingAverageHeight * gameDisplayHeight) / idleAverageHeight;
  const idleFootOffset =
    (averageMotionValue(idleFrameBounds, 'foot') * gameDisplayHeight) / idleReferenceHeight;
  const walkingFootOffset = averageMotionValue(walkingFrameBounds, 'foot');
  const anchorVerticalShift =
    walkingFootOffset - (idleFootOffset * fittedReferenceHeight) / gameDisplayHeight;
  const updatedWalkingRows = walkingFrameRows.map((currentFrameRow) => ({
    ...currentFrameRow,
    anchorY: Number(currentFrameRow.anchorY) + anchorVerticalShift,
  }));
  const referenceFrameIndex = updatedWalkingRows.findIndex(
    (currentFrameRow) =>
      currentFrameRow.anchorY >= fittedReferenceHeight &&
      currentFrameRow.anchorY - fittedReferenceHeight < currentFrameRow.height,
  );
  if (
    referenceFrameIndex < 0 ||
    ![idleReferenceHeight, walkReferenceHeight, gameDisplayHeight, fittedReferenceHeight].every(
      (currentHeightValue) => Number.isFinite(currentHeightValue) && currentHeightValue > 0,
    )
  )
    throw Error('신체 기준을 크롭 안에 지정할 수 없습니다. 머리와 발 위치를 직접 확인하세요.');
  return {
    rows: updatedWalkingRows,
    frame: referenceFrameIndex + 1,
    headY: updatedWalkingRows[referenceFrameIndex].anchorY - fittedReferenceHeight,
    height: fittedReferenceHeight,
    shift: anchorVerticalShift,
    idleAverageHeight,
    idleFootOffset,
    walkHeight: (walkingAverageHeight * gameDisplayHeight) / walkReferenceHeight,
    walkFoot: (walkingFootOffset * gameDisplayHeight) / walkReferenceHeight,
  };
}
