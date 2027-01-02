import { guideAxis, profileTarget, projectProfile } from './SideProfile.mjs';
import { fullSection, visibleHit } from './SectionReview.mjs';
import { orbitDistance } from './SurfaceGuides.mjs';
import { createGazePreview } from './GazeAnchor.mjs';
import { skinnedHeadCenter } from './SkinnedHead.mjs';
import { portraitCamera } from './PortraitReview.mjs';
import { attachReviewShaders } from './ReviewShaders.mjs';
import { attachTrajectoryHandles } from './TrajectoryHandles.mjs';
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { clone as cloneSkeleton } from 'three/addons/utils/SkeletonUtils.js';
import { chains } from '../../animationGptMotion.mjs';
import { studioStageNames as stages, decodeStudioBytes } from './studioClient.mjs';
export const studioCameraDirections = {
  사선: [0.8, 0.36, 1.35],
  정면: [0, 0, 1],
  측면: [1, 0, 0],
  후면: [0, 0, -1],
  위: [0, 1, 0.00001],
};
const stageClipIndices = {
  [stages.body]: 0,
  [stages.auto]: 1,
  [stages.final]: 2,
};
const sceneStageColors = {
  model: 0xffffff,
  source: 0x67bbff,
  body: 0xc1cde2,
  auto: 0xffb457,
  final: 0x4ae5bf,
};
const vectorFromCoordinates = (vectorComponentValues) => new THREE.Vector3(...vectorComponentValues);
const cameraTargetHeight = 0.84;
function createGuideLine(guideParentScene, guideLineColor, guidePointList, guideLineOpacity = 1) {
  const lineGeometryData = new THREE.BufferGeometry().setFromPoints(
    guidePointList.map(vectorFromCoordinates),
  );
  const guideLineObject = new THREE.Line(
    lineGeometryData,
    new THREE.LineBasicMaterial({
      color: guideLineColor,
      transparent: true,
      opacity: guideLineOpacity,
      depthTest: false,
    }),
  );
  guideLineObject.frustumCulled = false;
  guideLineObject.renderOrder = 10;
  guideParentScene.add(guideLineObject);
  return guideLineObject;
}
function setGuideEndpoints(guideLineObject, guidePointList) {
  const positionBufferAttribute = guideLineObject.geometry.attributes.position;
  guidePointList.forEach((guidePointValues, currentItemIndex) =>
    positionBufferAttribute.setXYZ(currentItemIndex, ...guidePointValues),
  );
  positionBufferAttribute.needsUpdate = true;
}
function buildMotionStage(inputModelAsset, sceneStageName, motionTrackData, motionFrameRate) {
  const displaySceneRoot = new THREE.Scene();
  const sceneFloorGrid = new THREE.GridHelper(12, 48, 0x668194, 0x263947);
  const mainDirectionalLight = new THREE.DirectionalLight(0xffefdc, 2.2);
  mainDirectionalLight.position.set(4, 7, 5);
  const rimDirectionalLight = new THREE.DirectionalLight(0xb3dfff, 1.9);
  rimDirectionalLight.position.set(-4, 2, -3);
  displaySceneRoot.add(
    sceneFloorGrid,
    mainDirectionalLight,
    rimDirectionalLight,
    new THREE.HemisphereLight(0xffffff, 0x9aafc4, 1.55),
  );
  const loadedSceneCopy = cloneSkeleton(inputModelAsset.scene);
  if (sceneStageName !== stages.source) displaySceneRoot.add(loadedSceneCopy);
  const weaponNodeName = inputModelAsset.userData?.weaponName;
  const weaponNodeObject =
    weaponNodeName && loadedSceneCopy.getObjectByName(THREE.PropertyBinding.sanitizeNodeName(weaponNodeName));
  const updateReviewDisplay =
    sceneStageName !== stages.source ? attachReviewShaders(loadedSceneCopy, weaponNodeObject) : null;
  const previewGaze = sceneStageName === stages.model ? createGazePreview(loadedSceneCopy) : null;
  const animationStageMixer = new THREE.AnimationMixer(loadedSceneCopy);
  const selectedClipIndex = stageClipIndices[sceneStageName];
  if (selectedClipIndex !== undefined) {
    const selectedMotionClip = THREE.AnimationClip.findByName(
      inputModelAsset.animations,
      motionTrackData.clips[selectedClipIndex],
    );
    if (!selectedMotionClip) throw new Error('리비전과 일치하는 애니메이션이 없습니다.');
    const clipActionObject = animationStageMixer.clipAction(selectedMotionClip);
    clipActionObject.setLoop(THREE.LoopOnce, 1);
    clipActionObject.clampWhenFinished = true;
    clipActionObject.play();
    if (sceneStageName === stages.body && weaponNodeObject) weaponNodeObject.visible = false;
  }
  const gripMarkerMeshes = [0x52e9ff, 0xffad46].map((gripMarkerColor) => {
    const gripMarkerMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.021, 12, 8),
      new THREE.MeshBasicMaterial({ color: gripMarkerColor, depthTest: false, transparent: true }),
    );
    gripMarkerMesh.renderOrder = 14;
    displaySceneRoot.add(gripMarkerMesh);
    return gripMarkerMesh;
  });
  const rigLineObjects = chains.map(([guideLineColor, jointIndexList]) =>
    createGuideLine(
      displaySceneRoot,
      guideLineColor,
      jointIndexList.map(() => [0, 0, 0]),
    ),
  );
  // 관절점은 연결선 버퍼를 공유하므로 재생 중에도 같은 프레임의 좌표를 쓴다.
  for (const rigLineObject of rigLineObjects) {
    const chainJointPoints = new THREE.Points(
      rigLineObject.geometry,
      new THREE.PointsMaterial({
        size: 4,
        sizeAttenuation: false,
        color: rigLineObject.material.color,
        transparent: true,
        depthTest: false,
      }),
    );
    chainJointPoints.frustumCulled = false;
    chainJointPoints.renderOrder = 11;
    rigLineObject.add(chainJointPoints);
  }
  const handGuideObject = createGuideLine(displaySceneRoot, sceneStageColors[sceneStageName] ?? 0xffffff, [
    [0, 0, 0],
    [0, 0, 0],
  ]);
  const stageTrackValues = motionTrackData?.[sceneStageName];
  const tipLineObject =
    stageTrackValues?.tip &&
    createGuideLine(displaySceneRoot, sceneStageColors[sceneStageName], stageTrackValues.tip, 0.55);
  const tipMarkerObject = new THREE.Mesh(
    new THREE.SphereGeometry(0.023, 12, 8),
    new THREE.MeshBasicMaterial({
      color: sceneStageColors[sceneStageName],
      depthTest: false,
      transparent: true,
    }),
  );
  tipMarkerObject.renderOrder = 11;
  displaySceneRoot.add(tipMarkerObject);
  const contactMarkerObject = new THREE.Points(
    new THREE.BufferGeometry(),
    new THREE.PointsMaterial({
      color: 0xff5555,
      size: 0.038,
      depthTest: false,
      transparent: true,
    }),
  );
  contactMarkerObject.frustumCulled = false;
  contactMarkerObject.renderOrder = 13;
  displaySceneRoot.add(contactMarkerObject);
  const bladeContactFrames = sceneStageName === stages.final ? motionTrackData?.collisions : null;
  const maximumContactCount = Math.max(
    1,
    ...(bladeContactFrames ?? []).map((guidePointList) => guidePointList.length),
  );
  contactMarkerObject.geometry.setAttribute(
    'position',
    new THREE.BufferAttribute(new Float32Array(maximumContactCount * 3), 3),
  );
  const jointMarkerObjects = [7, 8, 10, 11, 20, 21].map((jointTableIndex) => {
    const jointMarkerMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.028, 10, 8),
      new THREE.MeshBasicMaterial({ color: 0xff5555, transparent: true, depthTest: false }),
    );
    jointMarkerMesh.visible = false;
    jointMarkerMesh.renderOrder = 14;
    displaySceneRoot.add(jointMarkerMesh);
    return { jointTableIndex, jointMarkerMesh };
  });
  const skeletonOverlayList = [];
  loadedSceneCopy.traverse((sceneGraphObject) => {
    if (sceneGraphObject.isSkinnedMesh) {
      sceneGraphObject.frustumCulled = false;
      if (!skeletonOverlayList.length) {
        const skeletonGuideObject = new THREE.SkeletonHelper(sceneGraphObject.skeleton.bones[0]);
        skeletonGuideObject.material.depthTest = false;
        skeletonGuideObject.renderOrder = 12;
        displaySceneRoot.add(skeletonGuideObject);
        skeletonOverlayList.push(skeletonGuideObject);
      }
    }
  });
  function showStudioFrame(motionFrameIndex, viewDisplaySettings) {
    previewGaze?.(viewDisplaySettings.gazeAnchor);
    updateReviewDisplay?.(sceneStageName === stages.model
      ? viewDisplaySettings
      : { ...viewDisplaySettings, section: fullSection, portraitDisplay: {}, eyeMarkers: false });
    const currentJointValues =
      motionTrackData?.[
        sceneStageName === stages.source ? 'source' : sceneStageName === stages.final ? 'solved' : 'body'
      ]?.[motionFrameIndex];
    if (selectedClipIndex !== undefined) {
      // 마지막 프레임을 보고 뒤로 이동해도 clamp 상태가 남지 않도록 액션을 다시 평가한다.
      const currentClipAction = animationStageMixer.existingAction(
        inputModelAsset.animations.find(
          (motionClipRecord) => motionClipRecord.name === motionTrackData.clips[selectedClipIndex],
        ),
      );
      currentClipAction.paused = false;
      animationStageMixer.setTime((motionFrameIndex + 0.001) / motionFrameRate);
    }
    skeletonOverlayList.forEach((sceneGraphObject) => (sceneGraphObject.visible = viewDisplaySettings.rig));
    rigLineObjects.forEach((guideLineObject, currentItemIndex) => {
      guideLineObject.visible =
        !!currentJointValues &&
        (sceneStageName === stages.source || viewDisplaySettings.skeletonOnly || viewDisplaySettings.rig);
      if (guideLineObject.visible)
        setGuideEndpoints(
          guideLineObject,
          chains[currentItemIndex][1].map((jointTableIndex) => currentJointValues[jointTableIndex]),
        );
    });
    for (const { jointTableIndex, jointMarkerMesh } of jointMarkerObjects) {
      const warningJointList = motionTrackData?.jointWarnings?.[motionFrameIndex] ?? [];
      jointMarkerMesh.visible =
        sceneStageName === stages.final &&
        viewDisplaySettings.paths &&
        warningJointList.includes(jointTableIndex);
      if (jointMarkerMesh.visible) jointMarkerMesh.position.fromArray(currentJointValues[jointTableIndex]);
    }
    const bladeIntersectionPoints = bladeContactFrames?.[motionFrameIndex] ?? [];
    contactMarkerObject.visible = viewDisplaySettings.paths && bladeIntersectionPoints.length > 0;
    if (contactMarkerObject.visible) {
      const contactPositionBuffer = contactMarkerObject.geometry.attributes.position;
      bladeIntersectionPoints.forEach((guidePointValues, currentItemIndex) =>
        contactPositionBuffer.setXYZ(currentItemIndex, ...guidePointValues),
      );
      contactPositionBuffer.needsUpdate = true;
      contactMarkerObject.geometry.setDrawRange(0, bladeIntersectionPoints.length);
    }
    handGuideObject.visible = !!currentJointValues && viewDisplaySettings.paths;
    tipMarkerObject.visible = handGuideObject.visible;
    if (tipLineObject) tipLineObject.visible = viewDisplaySettings.paths;
    for (const gripMarkerMesh of gripMarkerMeshes)
      gripMarkerMesh.visible = handGuideObject.visible && !!stageTrackValues?.hands;
    if (!handGuideObject.visible) return;
    const [leftHandPosition, rightHandPosition] =
      stageTrackValues?.hands?.[motionFrameIndex] ?? currentJointValues.slice(20);
    gripMarkerMeshes[0].position.fromArray(leftHandPosition);
    gripMarkerMeshes[1].position.fromArray(rightHandPosition);
    const projectedWeaponTip =
      stageTrackValues?.tip?.[motionFrameIndex] ??
      vectorFromCoordinates(rightHandPosition)
        .sub(vectorFromCoordinates(leftHandPosition))
        .normalize()
        .multiplyScalar(1.201)
        .add(vectorFromCoordinates(rightHandPosition))
        .toArray();
    setGuideEndpoints(handGuideObject, [leftHandPosition, projectedWeaponTip]);
    tipMarkerObject.position.fromArray(projectedWeaponTip);
  }
  return {
    displaySceneRoot,
    loadedSceneCopy,
    showStudioFrame,
    animationStageMixer,
  };
}
function positionHeightNearFloor(solvedJointFrames, footJointIndex, frameTableIndex) {
  const thresholdHeightValue =
    Math.min(...solvedJointFrames.map((frameJointList) => frameJointList[footJointIndex][1])) + 0.025;
  return (
    Math.max(
      solvedJointFrames[frameTableIndex][footJointIndex][1],
      solvedJointFrames[frameTableIndex - 1][footJointIndex][1],
    ) <= thresholdHeightValue
  );
}
export async function createStudioRenderer(
  viewportCanvasElement,
  studioAssetRecord,
  selectedStageList,
  onSelectVertex,
  updateDraftPose,
  profileLayer,
) {
  const binaryModelBytes = decodeStudioBytes(studioAssetRecord.model);
  const fileLoadingManager = new THREE.LoadingManager();
  fileLoadingManager.setURLModifier((projectPageUrl) => {
    if (!projectPageUrl.startsWith('blob:')) throw new Error('외부 장면 자원은 허용되지 않습니다.');
    return projectPageUrl;
  });
  const loadedSceneAsset = await new GLTFLoader(fileLoadingManager).parseAsync(binaryModelBytes.buffer, '');
  if (studioAssetRecord.tracks)
    loadedSceneAsset.userData.weaponName =
      studioAssetRecord.structure.nodes[studioAssetRecord.tracks.weaponNode].name;
  let displayMotionTrack = studioAssetRecord.tracks;
  if (studioAssetRecord.tracks) {
    const reviewMetricData = studioAssetRecord.metrics;
    const warningJointFrames = studioAssetRecord.tracks.solved.map((jointPositionList, frameTableIndex) => {
      const warningJointList = [];
      if (reviewMetricData.slipFrames?.includes(frameTableIndex + 1) && frameTableIndex > 0) {
        const previousJointPositions = studioAssetRecord.tracks.solved[frameTableIndex - 1];
        for (const footJointIndex of [7, 8, 10, 11]) {
          const [positionWorldX, , positionWorldZ] = jointPositionList[footJointIndex];
          const [previousWorldX, , previousWorldZ] = previousJointPositions[footJointIndex];
          if (
            Math.hypot(positionWorldX - previousWorldX, positionWorldZ - previousWorldZ) > 0.025 &&
            positionHeightNearFloor(studioAssetRecord.tracks.solved, footJointIndex, frameTableIndex)
          )
            warningJointList.push(footJointIndex);
        }
      }
      if (reviewMetricData.wristFrames?.includes(frameTableIndex + 1)) {
        for (const wristNodeIndex of [20, 21]) {
          const wristWorldPoint = vectorFromCoordinates(jointPositionList[wristNodeIndex]);
          const forearmAxisValue = wristWorldPoint
            .clone()
            .sub(vectorFromCoordinates(jointPositionList[wristNodeIndex - 2]));
          const palmAxisValue = vectorFromCoordinates(
            studioAssetRecord.tracks.final.hands[frameTableIndex][wristNodeIndex - 20],
          ).sub(wristWorldPoint);
          if (THREE.MathUtils.radToDeg(forearmAxisValue.angleTo(palmAxisValue)) > 110)
            warningJointList.push(wristNodeIndex);
        }
      }
      return warningJointList;
    });
    displayMotionTrack = { ...studioAssetRecord.tracks, jointWarnings: warningJointFrames };
  }
  const sceneDisplayStages = selectedStageList.map((currentEntryKey) =>
    buildMotionStage(loadedSceneAsset, currentEntryKey, displayMotionTrack, studioAssetRecord.metrics?.fps),
  );
  const studioSceneRenderer = new THREE.WebGLRenderer({
    canvas: viewportCanvasElement,
    antialias: true,
    preserveDrawingBuffer: true,
  });
  studioSceneRenderer.localClippingEnabled = true;
  studioSceneRenderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.6));
  const studioSceneCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.01, 100);
  const cameraOrbitControls = new OrbitControls(studioSceneCamera, viewportCanvasElement);
  const centerPositionValue = vectorFromCoordinates([0, cameraTargetHeight, 0]);
  let projectionHalfHeight = 1.05;
  if (studioAssetRecord.tracks) {
    const motionBoundsBox = new THREE.Box3().setFromPoints(
      [
        ...studioAssetRecord.tracks.auto.tip,
        ...studioAssetRecord.tracks.final.tip,
        ...studioAssetRecord.tracks.source.flat(),
      ].map(vectorFromCoordinates),
    );
    motionBoundsBox.getCenter(centerPositionValue);
    projectionHalfHeight = Math.max(1.1, motionBoundsBox.getSize(new THREE.Vector3()).length() * 0.39);
  }
  let viewportDisplayBoxes = [];
  function drawStudioScene() {
    studioSceneRenderer.setScissorTest(true);
    sceneDisplayStages.forEach(({ displaySceneRoot }, currentItemIndex) => {
      studioSceneRenderer.setViewport(...viewportDisplayBoxes[currentItemIndex]);
      studioSceneRenderer.setScissor(...viewportDisplayBoxes[currentItemIndex]);
      studioSceneRenderer.setClearColor(currentItemIndex % 2 ? 0x152838 : 0x101f2b);
      studioSceneRenderer.render(displaySceneRoot, studioSceneCamera);
      if (profileLayer && selectedStageList.length === 1)
        projectProfile(profileLayer, studioSceneCamera, viewportCanvasElement.clientWidth,
          viewportCanvasElement.clientHeight, cameraOrbitControls.target);
    });
  }
  function resizeStudioScene() {
    const canvasDisplayWidth = viewportCanvasElement.clientWidth,
      canvasDisplayHeight = viewportCanvasElement.clientHeight;
    const columnCountValue = selectedStageList.length > 1 ? 2 : 1,
      rowCountValue = selectedStageList.length === 4 ? 2 : 1;
    const viewportWidthValue = Math.max(1, Math.floor(canvasDisplayWidth / columnCountValue));
    const viewportHeightValue = Math.max(1, Math.floor(canvasDisplayHeight / rowCountValue));
    studioSceneRenderer.setSize(Math.max(1, canvasDisplayWidth), Math.max(1, canvasDisplayHeight), false);
    viewportDisplayBoxes = selectedStageList.map((_, currentItemIndex) => [
      (currentItemIndex % columnCountValue) * viewportWidthValue,
      (rowCountValue - 1 - Math.floor(currentItemIndex / columnCountValue)) * viewportHeightValue,
      viewportWidthValue,
      viewportHeightValue,
    ]);
    const aspectRatioValue = viewportWidthValue / viewportHeightValue;
    const scaledHalfHeight =
      projectionHalfHeight * Math.max(1, (studioAssetRecord.tracks ? 1 : 0.57) / aspectRatioValue);
    Object.assign(studioSceneCamera, {
      left: -scaledHalfHeight * aspectRatioValue,
      right: scaledHalfHeight * aspectRatioValue,
      top: scaledHalfHeight,
      bottom: -scaledHalfHeight,
    });
    studioSceneCamera.updateProjectionMatrix();
    drawStudioScene();
  }
  function setStudioCamera(
    cameraDirectionVector,
    cameraTargetPoint = centerPositionValue,
    cameraZoomLevel = 1,
  ) {
    cameraOrbitControls.target.copy(cameraTargetPoint);
    studioSceneCamera.position
      .copy(cameraTargetPoint)
      .addScaledVector(vectorFromCoordinates(cameraDirectionVector).normalize(), orbitDistance);
    studioSceneCamera.zoom = cameraZoomLevel;
    studioSceneCamera.updateProjectionMatrix();
    cameraOrbitControls.update();
    drawStudioScene();
  }
  // 재생 중에는 카메라를 움직이지 않는다. 선택한 모든 단계의 전체 프레임을 한 번에 투영한다.
  function fitMotionCamera() {
    if (!studioAssetRecord.tracks) return;
    const cameraSpaceBounds = new THREE.Box3();
    const inverseCameraRotation = studioSceneCamera.quaternion.clone().invert();
    for (const selectedStageName of selectedStageList) {
      const bodyJointFrames =
        selectedStageName === stages.final
          ? studioAssetRecord.tracks.solved
          : selectedStageName === stages.source
            ? studioAssetRecord.tracks.source
            : studioAssetRecord.tracks.body;
      const weaponTipFrames = studioAssetRecord.tracks[selectedStageName]?.tip;
      bodyJointFrames.forEach((frameJointPositions, currentItemIndex) => {
        for (const singleJointPosition of frameJointPositions)
          cameraSpaceBounds.expandByPoint(
            vectorFromCoordinates(singleJointPosition).applyQuaternion(inverseCameraRotation),
          );
        const weaponTipPosition = weaponTipFrames?.[currentItemIndex]
          ? vectorFromCoordinates(weaponTipFrames[currentItemIndex])
          : vectorFromCoordinates(frameJointPositions[21])
              .sub(vectorFromCoordinates(frameJointPositions[20]))
              .normalize()
              .multiplyScalar(1.201)
              .add(vectorFromCoordinates(frameJointPositions[21]));
        cameraSpaceBounds.expandByPoint(weaponTipPosition.applyQuaternion(inverseCameraRotation));
      });
    }
    const motionBoundsExtent = cameraSpaceBounds.expandByScalar(0.19).getSize(new THREE.Vector3());
    const motionViewCenter = cameraSpaceBounds
      .getCenter(new THREE.Vector3())
      .applyQuaternion(studioSceneCamera.quaternion);
    const motionZoomFactor = Math.min(
      (2 * studioSceneCamera.right) / motionBoundsExtent.x,
      (2 * studioSceneCamera.top) / motionBoundsExtent.y,
    );
    setStudioCamera(
      studioSceneCamera.position.clone().sub(cameraOrbitControls.target).toArray(),
      motionViewCenter,
      motionZoomFactor,
    );
  }
  let section = fullSection;
  let inspectPoint = false;
  function focusAlongCurrentAxis(target, zoom) {
    const direction = studioSceneCamera.position.clone().sub(cameraOrbitControls.target);
    setStudioCamera(direction.toArray(), target, zoom);
  }
  function pickStudioVertex(pointerInputEvent) {
    if (studioAssetRecord.tracks) return;
    const canvasClientBounds = viewportCanvasElement.getBoundingClientRect();
    const meshPickRaycaster = new THREE.Raycaster();
    meshPickRaycaster.setFromCamera(
      new THREE.Vector2(
        ((pointerInputEvent.clientX - canvasClientBounds.left) / canvasClientBounds.width) * 2 - 1,
        1 - ((pointerInputEvent.clientY - canvasClientBounds.top) / canvasClientBounds.height) * 2,
      ),
      studioSceneCamera,
    );
    const hits = meshPickRaycaster.intersectObject(
      sceneDisplayStages[0].loadedSceneCopy,
      true,
    );
    const meshIntersectionResult = visibleHit(hits, section);
    if (!meshIntersectionResult) return;
    // 검수 중에는 월드 좌표로 카메라만 옮기고 편집용 로컬 정점 선택은 보존한다.
    if (inspectPoint) {
      focusAlongCurrentAxis(meshIntersectionResult.point, Math.max(4, studioSceneCamera.zoom));
      return;
    }
    const hitVertexPosition = new THREE.Vector3().fromBufferAttribute(
      meshIntersectionResult.object.geometry.attributes.position,
      meshIntersectionResult.face.a,
    );
    const matchedPartIndex = studioAssetRecord.structure.parts.findIndex(
      (meshPartRecord) =>
        THREE.PropertyBinding.sanitizeNodeName(meshPartRecord.name) === meshIntersectionResult.object.name,
    );
    onSelectVertex(hitVertexPosition.toArray(), matchedPartIndex);
  }
  const finalStageIndex = selectedStageList.indexOf(stages.final);
  const trajectoryHandleSession =
    finalStageIndex < 0
      ? null
      : attachTrajectoryHandles(
          viewportCanvasElement,
          sceneDisplayStages[finalStageIndex].displaySceneRoot,
          studioSceneCamera,
          cameraOrbitControls,
          () => viewportDisplayBoxes[finalStageIndex],
          studioAssetRecord.tracks.final,
          drawStudioScene,
          updateDraftPose,
        );
  const resizeCanvasObserver = new ResizeObserver(resizeStudioScene);
  resizeStudioScene();
  setStudioCamera(studioCameraDirections.사선);
  resizeCanvasObserver.observe(viewportCanvasElement);
  cameraOrbitControls.addEventListener('change', drawStudioScene);
  viewportCanvasElement.addEventListener('dblclick', pickStudioVertex);
  return {
    watchCamera(listener) {
      cameraOrbitControls.addEventListener('change', listener);
      listener();
      return () => cameraOrbitControls.removeEventListener('change', listener);
    },
    setStudioCamera,
    fitMotionCamera,
    profileYaw() {
      const axis = studioSceneCamera.getWorldDirection(new THREE.Vector3());
      return Math.round(Math.atan2(axis.x, -axis.z) * 1800 / Math.PI) / 10;
    },
    focusProfile(head, rear = false, angle = rear ? 180 : 90, oblique = false) {
      if (profileLayer) profileLayer.dataset.angle = oblique ? String(NaN) : String(angle);
      if (profileLayer) profileLayer.dataset.rear = String(rear);
      const { top, right } = studioSceneCamera;
      const zoom = head ? Math.min(top / 0.18, right / 0.17) : Math.min(top / 0.91, right / 0.24);
      setStudioCamera(guideAxis(angle), vectorFromCoordinates(head ? profileTarget : [0, 0.85, 0]), zoom);
    },
    readSkinnedHeadCenter() {
      return skinnedHeadCenter(sceneDisplayStages[0].loadedSceneCopy);
    },
    fitStudioModel() {
      focusAlongCurrentAxis(centerPositionValue, 1);
    },
    readStudioCamera() {
      return [
        studioSceneCamera.position.clone().sub(cameraOrbitControls.target).toArray(),
        cameraOrbitControls.target.clone(),
        studioSceneCamera.zoom,
      ];
    },
    faceSection(side, center) {
      const target = center ? vectorFromCoordinates(center) : cameraOrbitControls.target.clone();
      setStudioCamera([-side, 0, 0], target, center ? 15 : studioSceneCamera.zoom);
    },
    focusStudioFace(center, direction) {
      const [axis, target, zoom] = portraitCamera(center, direction);
      setStudioCamera(axis, vectorFromCoordinates(target), zoom);
    },
    focusStudioHead(headCenterCoordinates) {
      setStudioCamera(
        studioSceneCamera.position.clone().sub(cameraOrbitControls.target).toArray(),
        vectorFromCoordinates(headCenterCoordinates),
        5,
      );
    },
    focusStudioHands(motionFrameIndex) {
      const gripCenterValue = studioAssetRecord.tracks?.final.center[motionFrameIndex];
      if (gripCenterValue)
        setStudioCamera(
          studioSceneCamera.position.clone().sub(cameraOrbitControls.target).toArray(),
          vectorFromCoordinates(gripCenterValue),
          4.6,
        );
    },
    showStudioFrame(motionFrameIndex, viewDisplaySettings) {
      section = viewDisplaySettings.section ?? fullSection;
      inspectPoint = Boolean(section.side || viewDisplaySettings.inspectPoint);
      trajectoryHandleSession?.displayFrameHandles(motionFrameIndex, !!viewDisplaySettings.handles);
      sceneDisplayStages.forEach((motionStageRecord) =>
        motionStageRecord.showStudioFrame(motionFrameIndex, viewDisplaySettings),
      );
      drawStudioScene();
    },
    dispose() {
      trajectoryHandleSession?.releaseHandleEvents();
      resizeCanvasObserver.disconnect();
      cameraOrbitControls.dispose();
      viewportCanvasElement.removeEventListener('dblclick', pickStudioVertex);
      sceneDisplayStages.forEach((motionStageRecord) => {
        motionStageRecord.animationStageMixer.stopAllAction();
        motionStageRecord.animationStageMixer.uncacheRoot(motionStageRecord.loadedSceneCopy);
        motionStageRecord.displaySceneRoot.traverse((sceneGraphObject) => {
          sceneGraphObject.geometry?.dispose();
          sceneGraphObject.skeleton?.dispose();
          if (sceneGraphObject.material)
            for (const meshMaterialRecord of [sceneGraphObject.material].flat()) {
              for (const materialPropertyValue of Object.values(meshMaterialRecord))
                if (materialPropertyValue?.isTexture) materialPropertyValue.dispose();
              meshMaterialRecord.dispose();
            }
        });
      });
      studioSceneRenderer.dispose();
    },
  };
}
