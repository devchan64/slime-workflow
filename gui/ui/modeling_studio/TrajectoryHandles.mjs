import * as THREE from 'three';
const handleColorTable = [0xffc857, 0xff7696];
const minimumHitRadius = 15;
const handleWorldRadius = 0.042;
const maximumHandleMovement = 0.45;

// 최종 패널에서만 카메라 평면으로 드래그한다. 좌표는 저장 전까지 원본 트랙과 분리한다.
export function attachTrajectoryHandles(
  canvasElementNode,
  finalSceneRoot,
  sceneCameraObject,
  orbitControlObject,
  readViewportBounds,
  finalMotionTrack,
  drawStudioScene,
  updateDraftPose,
) {
  const handleObjectList = handleColorTable.map((handleDisplayColor) => {
    const handleSceneMesh = new THREE.Mesh(
      new THREE.SphereGeometry(handleWorldRadius, 16, 10),
      new THREE.MeshBasicMaterial({ color: handleDisplayColor, transparent: true, depthTest: false }),
    );
    handleSceneMesh.visible = false;
    handleSceneMesh.renderOrder = 30;
    finalSceneRoot.add(handleSceneMesh);
    return handleSceneMesh;
  });
  let activeDragState = null,
    currentFrameIndex = 0;
  const originalPosePoints = () =>
    [finalMotionTrack.center, finalMotionTrack.tip].map(
      (positionTrackValues) => new THREE.Vector3(...positionTrackValues[currentFrameIndex]),
    );
  function displayFrameHandles(frameTableIndex, showControlPoints) {
    currentFrameIndex = frameTableIndex;
    const initialPosePoints = originalPosePoints();
    handleObjectList.forEach((handleSceneMesh, handleTableIndex) => {
      handleSceneMesh.visible = showControlPoints;
      handleSceneMesh.position.copy(initialPosePoints[handleTableIndex]);
    });
  }
  function beginHandleDrag(pointerInputEvent) {
    if (!handleObjectList[0].visible || pointerInputEvent.button !== 0) return;
    const [viewportLeftValue, viewportBottomValue, viewportWidthValue, viewportHeightValue] =
      readViewportBounds();
    const canvasClientBounds = canvasElementNode.getBoundingClientRect();
    const pointerLocalX = pointerInputEvent.clientX - canvasClientBounds.left - viewportLeftValue;
    const pointerLocalY = canvasClientBounds.bottom - pointerInputEvent.clientY - viewportBottomValue;
    const selectedHandleIndex = handleObjectList.findIndex((handleSceneMesh) => {
      const projectedPointValue = handleSceneMesh.position.clone().project(sceneCameraObject);
      return (
        Math.hypot(
          ((projectedPointValue.x + 1) * viewportWidthValue) / 2 - pointerLocalX,
          ((projectedPointValue.y + 1) * viewportHeightValue) / 2 - pointerLocalY,
        ) < minimumHitRadius
      );
    });
    if (selectedHandleIndex < 0) return;
    pointerInputEvent.stopImmediatePropagation();
    canvasElementNode.setPointerCapture(pointerInputEvent.pointerId);
    orbitControlObject.enabled = false;
    activeDragState = {
      index: selectedHandleIndex,
      x: pointerInputEvent.clientX,
      y: pointerInputEvent.clientY,
      scale: (2 * sceneCameraObject.top) / (viewportHeightValue * sceneCameraObject.zoom),
      positions: handleObjectList.map((handleSceneMesh) => handleSceneMesh.position.clone()),
    };
  }
  function moveHandlePoint(pointerInputEvent) {
    if (!activeDragState) return;
    const worldOffsetValue = new THREE.Vector3(
      pointerInputEvent.clientX - activeDragState.x,
      activeDragState.y - pointerInputEvent.clientY,
      0,
    )
      .multiplyScalar(activeDragState.scale)
      .clampLength(0, maximumHandleMovement)
      .applyQuaternion(sceneCameraObject.quaternion);
    const [gripCenterPoint, bladeTipPoint] = activeDragState.positions.map((handlePositionValue) =>
      handlePositionValue.clone(),
    );
    if (activeDragState.index === 0) {
      gripCenterPoint.add(worldOffsetValue);
      bladeTipPoint.add(worldOffsetValue);
    } else {
      const bladeAxisVector = bladeTipPoint.clone().sub(gripCenterPoint);
      bladeTipPoint.copy(
        bladeAxisVector
          .clone()
          .add(worldOffsetValue)
          .setLength(bladeAxisVector.length())
          .add(gripCenterPoint),
      );
    }
    handleObjectList[0].position.copy(gripCenterPoint);
    handleObjectList[1].position.copy(bladeTipPoint);
    const [originalCenterPoint, originalTipPoint] = originalPosePoints();
    const rotationChangeValue = new THREE.Quaternion().setFromUnitVectors(
      originalTipPoint.sub(originalCenterPoint).normalize(),
      bladeTipPoint.clone().sub(gripCenterPoint).normalize(),
    );
    const targetRotationValue = rotationChangeValue.multiply(
      new THREE.Quaternion(...finalMotionTrack.rotation[currentFrameIndex]),
    );
    updateDraftPose({
      frame: currentFrameIndex + 1,
      center: gripCenterPoint.toArray(),
      rotation: targetRotationValue.toArray(),
    });
    drawStudioScene();
  }
  function endHandleDrag() {
    activeDragState = null;
    orbitControlObject.enabled = true;
  }
  const pointerEventTable = {
    pointerdown: beginHandleDrag,
    pointermove: moveHandlePoint,
    pointerup: endHandleDrag,
    pointercancel: endHandleDrag,
    lostpointercapture: endHandleDrag,
  };
  for (const [pointerEventName, pointerEventHandler] of Object.entries(pointerEventTable))
    canvasElementNode.addEventListener(pointerEventName, pointerEventHandler, true);
  return {
    displayFrameHandles,
    releaseHandleEvents() {
      for (const [pointerEventName, pointerEventHandler] of Object.entries(pointerEventTable))
        canvasElementNode.removeEventListener(pointerEventName, pointerEventHandler, true);
    },
  };
}
