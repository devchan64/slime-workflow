'use strict';
// 독립 HTML에서 번들 없이 실행되므로 편집기의 공개 요청 계약을 여기 모은다.
const SPRITE_MANAGEMENT_ENDPOINT = '/management/command';
const SPRITE_ANIMATION_SERVICE = 'character-animation';
const SPRITE_CATALOG_ENDPOINT = '/sprite-assets.json';
const SPRITE_DEFAULT_SOURCE_ID = 'asset:character.default.white-shirt.idle';
const SPRITE_PANE_HIDDEN_EVENT = 'review-pane-hidden';
const SPRITE_SELECTED_SOURCE_KEY = 'sprite-editor-selected-source';
const REGISTERED_SPRITE_PREFIX = 'asset:';
const SPRITE_SOURCE_COMMAND = 'sprite-source';
const SPRITE_LOAD_COMMAND = 'sprite-load';
const SPRITE_HISTORY_DELETE_COMMAND = 'sprite-history-delete';
const SPRITE_HISTORY_RESET_COMMAND = 'sprite-history-reset';
const SPRITE_HISTORY_COMMAND = 'sprite-history';
const SPRITE_SAVE_COMMAND = 'sprite-save';

// 독립 편집기의 동작별 허용값. 같은 이름의 명령도 담당 기능별로 구분한다.
const spriteScope = Object.freeze({
  selected: 'selected',
  direction: 'direction',
  clip: 'clip',
  custom: 'custom',
});
const spriteControlId = Object.freeze({
  spriteAssetLoad: 'sprite-asset-load',
  spriteUndo: 'sprite-undo',
  spriteStop: 'sprite-stop',
  spritePlay: 'sprite-play',
  spriteAsset: 'sprite-asset',
});
const spriteGuideAxis = Object.freeze({
  horizontal: 'horizontal',
  vertical: 'vertical',
});
const spriteBatchAction = Object.freeze({
  floor: 'floor',
  height: 'height',
  center: 'center',
  copy: 'copy',
});
const spriteFieldAction = Object.freeze({
  read: 'read',
  apply: 'apply',
});
const spriteHistoryAction = Object.freeze({
  list: 'list',
  inspect: 'inspect',
  restore: 'restore',
  remove: 'remove',
  reset: 'reset',
});
const spriteGuideAction = Object.freeze({
  read: 'read',
  apply: 'apply',
  remove: 'remove',
});
const spriteAssetAction = Object.freeze({
  load: 'load',
  list: 'list',
});
const spriteViewOption = Object.freeze({
  zoom: 'zoom',
  background: 'background',
  speed: 'speed',
  mode: 'mode',
});
const spritePlaybackAction = Object.freeze({
  prev: 'prev',
  play: 'play',
  stop: 'stop',
  next: 'next',
});
const spriteSelectionAction = Object.freeze({
  all: 'all',
  none: 'none',
});
const spriteEditAction = Object.freeze({
  undo: 'undo',
  reset: 'reset',
});
const spritePointerMode = Object.freeze({
  move: 'move',
  anchor: 'anchor',
  center: 'center',
  floor: 'floor',
  head: 'head',
});
const SPRITE_INITIALIZED = 'true';
const SPRITE_CHECKBOX_TYPE = 'checkbox';
const SPRITE_SCALE_FIELD = 'scale';
const SPRITE_JOYPAD_READ = 'read';
const SPRITE_FIT_ZOOM = 'fit';
const SPRITE_SAVE_ACTION = 'save';

// 출력·좌표 계산은 브라우저 미리보기와 PNG 내보내기가 함께 사용한다.
const SPRITE_DIRECTION_LABELS = {
  down_left: '전방 좌측',
  down_right: '전방 우측',
  up_left: '후방 좌측',
  up_right: '후방 우측',
};
const SPRITE_FRAME_FIELDS = {
  center: '원본 중심 X',
  floor: '원본 바닥 Y',
  head: '원본 머리 Y',
  anchorX: '기준점 X',
  anchorY: '기준점 Y',
  x: '배치 X',
  y: '배치 Y',
  [SPRITE_SCALE_FIELD]: '배율',
};
const SPRITE_OUTPUT_FOOT_RATIO = 0.9;
const SPRITE_UNDO_RECORD_LIMIT = 40;
const SPRITE_SESSION_LOG_LIMIT = 40;
const SPRITE_EXPORT_FRAME_LIMIT = 128;
const SPRITE_CUSTOM_GUIDE_LIMIT = 32;
const SPRITE_NUDGE_DIRECTION_STEPS = {
  up: { x: 0, y: -1 },
  left: { x: -1, y: 0 },
  right: { x: 1, y: 0 },
  down: { x: 0, y: 1 },
};
const SPRITE_GUIDE_COLOR_VALUES = { center: '#00e5ff', floor: '#ffe338', head: '#f18aff', anchor: '#ff646d' };
const SPRITE_GUIDE_DISPLAY_STYLE = {
  outline: '#101820',
  lineWidth: 2,
  outlineWidth: 4,
  dashLength: 7,
  dashGap: 5,
  anchorRadius: 7,
  fontSize: 11,
  labelPadding: 4,
  labelHeight: 19,
  labelInset: 4,
};
function calculateSpriteOutputAnchor(outputCellPixels) {
  return { x: outputCellPixels / 2, y: Math.round(outputCellPixels * SPRITE_OUTPUT_FOOT_RATIO) };
}
function upgradeSpriteProjectDocument(currentProjectDocument) {
  if (currentProjectDocument.version === 3) return currentProjectDocument;
  const previousAnchorHeight =
    currentProjectDocument.version === 1 ? 448 : Math.round(currentProjectDocument.output.cellSize * 0.96);
  if (currentProjectDocument.version === 1)
    currentProjectDocument.output = { cellSize: 512, targetHeight: 80 };
  for (const currentFrameSettings of Object.values(currentProjectDocument.frames))
    currentFrameSettings.y +=
      previousAnchorHeight - calculateSpriteOutputAnchor(currentProjectDocument.output.cellSize).y;
  currentProjectDocument.version = 3;
  return currentProjectDocument;
}
function calculateSpriteDrawRectangle(currentFrameRecord, currentFrameSettings, outputCellPixels) {
  const outputAnchorPoint = calculateSpriteOutputAnchor(outputCellPixels);
  return {
    x:
      outputAnchorPoint.x -
      currentFrameSettings.anchorX * currentFrameSettings.scale +
      currentFrameSettings.x,
    y:
      outputAnchorPoint.y -
      currentFrameSettings.anchorY * currentFrameSettings.scale +
      currentFrameSettings.y,
    width: currentFrameRecord.rect.width * currentFrameSettings.scale,
    height: currentFrameRecord.rect.height * currentFrameSettings.scale,
  };
}
function createSpriteDefaultSettings(
  currentFrameRecord,
  outputCellPixels,
  currentBodyBounds,
  useRegisteredAssetAnchor = false,
) {
  const outputAnchorPoint = calculateSpriteOutputAnchor(outputCellPixels);
  const currentFrameScale = Math.min(
    outputCellPixels / currentFrameRecord.rect.width,
    outputCellPixels / currentFrameRecord.rect.height,
  );
  return {
    center: currentFrameRecord.anchor.x,
    floor: currentBodyBounds.bottom - 1,
    head: currentBodyBounds.top,
    anchorX: currentFrameRecord.anchor.x,
    anchorY: currentFrameRecord.anchor.y,
    x: useRegisteredAssetAnchor ? 0 : currentFrameRecord.anchor.x * currentFrameScale - outputAnchorPoint.x,
    y: useRegisteredAssetAnchor ? 0 : currentFrameRecord.anchor.y * currentFrameScale - outputAnchorPoint.y,
    scale: currentFrameScale,
  };
}
function calculateSpritePointerPosition(pointerClientPosition, canvasClientBounds, outputCellPixels) {
  return {
    x: ((pointerClientPosition.x - canvasClientBounds.left) * outputCellPixels) / canvasClientBounds.width,
    y: ((pointerClientPosition.y - canvasClientBounds.top) * outputCellPixels) / canvasClientBounds.height,
  };
}
function createSpriteSheetLayout(sourceFrameRecords, outputCellPixels) {
  if (!sourceFrameRecords.length || sourceFrameRecords.length > SPRITE_EXPORT_FRAME_LIMIT)
    throw Error('시트는 1~128프레임을 지원합니다.');
  const sourceDirectionNames = Object.keys(SPRITE_DIRECTION_LABELS).filter((directionKeyName) =>
    sourceFrameRecords.some((currentFrameRecord) => currentFrameRecord.direction === directionKeyName),
  );
  if (
    sourceFrameRecords.some(
      (currentFrameRecord) => !sourceDirectionNames.includes(currentFrameRecord.direction),
    )
  )
    throw Error('지원하지 않는 방향입니다.');
  const directionFrameGroups = sourceDirectionNames.map((directionKeyName) =>
    sourceFrameRecords.filter((currentFrameRecord) => currentFrameRecord.direction === directionKeyName),
  );
  const outputColumnCount = Math.max(
    ...directionFrameGroups.map((currentFrameGroup) => currentFrameGroup.length),
  );
  if (
    outputColumnCount * outputCellPixels > 16384 ||
    sourceDirectionNames.length * outputColumnCount * outputCellPixels ** 2 > 33554432
  )
    throw Error('출력 시트가 너무 큽니다. 셀 크기나 프레임 범위를 줄이세요.');
  return {
    width: outputColumnCount * outputCellPixels,
    height: sourceDirectionNames.length * outputCellPixels,
    columns: outputColumnCount,
    rows: sourceDirectionNames.length,
    frames: directionFrameGroups.flatMap((currentFrameGroup, directionRowIndex) =>
      currentFrameGroup.map((currentFrameRecord, frameColumnIndex) => ({
        frame: currentFrameRecord,
        x: frameColumnIndex * outputCellPixels,
        y: directionRowIndex * outputCellPixels,
      })),
    ),
  };
}
function validateSpriteFrameSettings(currentFrameSettings) {
  if (
    Object.keys(currentFrameSettings).length !== Object.keys(SPRITE_FRAME_FIELDS).length ||
    Object.keys(SPRITE_FRAME_FIELDS).some(
      (currentFieldName) =>
        !Number.isFinite(currentFrameSettings[currentFieldName]) ||
        Math.abs(currentFrameSettings[currentFieldName]) > 8192,
    )
  )
    throw Error('좌표는 -8192~8192 범위의 유한한 숫자여야 합니다.');
  if (
    currentFrameSettings.scale < 0.01 ||
    currentFrameSettings.scale > 8 ||
    currentFrameSettings.floor <= currentFrameSettings.head
  )
    throw Error('배율은 0.01~8, 머리선은 바닥선보다 위여야 합니다.');
}
function calculateSpriteScaleNudge(currentFrameSettings, bodyHeightDelta) {
  validateSpriteFrameSettings(currentFrameSettings);
  if (![-1, 1].includes(bodyHeightDelta)) throw Error('크기 조절은 높이 ±1px만 지원합니다.');
  const sourceBodyHeight = currentFrameSettings.floor - currentFrameSettings.head;
  const nextFrameSettings = {
    ...currentFrameSettings,
    scale: (sourceBodyHeight * currentFrameSettings.scale + bodyHeightDelta) / sourceBodyHeight,
  };
  validateSpriteFrameSettings(nextFrameSettings);
  return nextFrameSettings;
}
function calculateSpriteCenterSettings(currentFrameSettings, outputCellPixels) {
  const currentOutputAnchor = calculateSpriteOutputAnchor(outputCellPixels);
  return {
    ...currentFrameSettings,
    x:
      outputCellPixels / 2 -
      currentOutputAnchor.x -
      (currentFrameSettings.center - currentFrameSettings.anchorX) * currentFrameSettings.scale,
  };
}
function calculateSpriteFloorSettings(currentFrameSettings, outputCellPixels, targetFloorPixels) {
  const currentOutputAnchor = calculateSpriteOutputAnchor(outputCellPixels);
  return {
    ...currentFrameSettings,
    y:
      targetFloorPixels -
      currentOutputAnchor.y -
      (currentFrameSettings.floor - currentFrameSettings.anchorY) * currentFrameSettings.scale,
  };
}
function calculateSpriteHeightSettings(currentFrameSettings, targetHeightPixels) {
  if (!Number.isFinite(targetHeightPixels) || targetHeightPixels <= 0)
    throw Error('목표 몸체 높이는 양수여야 합니다.');
  const nextFrameScale = targetHeightPixels / (currentFrameSettings.floor - currentFrameSettings.head);
  return {
    ...currentFrameSettings,
    scale: nextFrameScale,
    x:
      currentFrameSettings.x +
      (currentFrameSettings.center - currentFrameSettings.anchorX) *
        (currentFrameSettings.scale - nextFrameScale),
    y:
      currentFrameSettings.y +
      (currentFrameSettings.floor - currentFrameSettings.anchorY) *
        (currentFrameSettings.scale - nextFrameScale),
  };
}
function buildSpriteBatchSettings(currentFrameRecords, currentSettingsLookup, transformFrameSettings) {
  const nextSettingsLookup = {};
  for (const currentFrameRecord of currentFrameRecords) {
    const nextFrameSettings = transformFrameSettings({
      ...currentSettingsLookup[currentFrameRecord.frameId],
    });
    validateSpriteFrameSettings(nextFrameSettings);
    nextSettingsLookup[currentFrameRecord.frameId] = nextFrameSettings;
  }
  return nextSettingsLookup;
}
function selectSpriteScopeFrames(
  currentFrameRecords,
  currentFrameIdentifier,
  currentScopeName,
  selectedFrameIdentifiers = [],
) {
  const currentSelectedFrame = currentFrameRecords.find(
    (currentFrameRecord) => currentFrameRecord.frameId === currentFrameIdentifier,
  );
  if (!currentSelectedFrame) throw Error('선택한 프레임이 없습니다.');
  if (currentScopeName === spriteScope.selected) return [currentSelectedFrame];
  if (currentScopeName === spriteScope.direction)
    return currentFrameRecords.filter(
      (currentFrameRecord) => currentFrameRecord.direction === currentSelectedFrame.direction,
    );
  if (currentScopeName === spriteScope.clip) return [...currentFrameRecords];
  if (currentScopeName === spriteScope.custom)
    return currentFrameRecords.filter((currentFrameRecord) =>
      selectedFrameIdentifiers.includes(currentFrameRecord.frameId),
    );
  throw Error('지원하지 않는 적용 범위입니다.');
}
function prepareSpriteProjectDocument(
  sourceAssetRecord,
  savedProjectDocument,
  sourceIdentifierValue,
  spriteBodyBounds,
) {
  const firstSourceFrame = sourceAssetRecord.frames[0];
  const sourceCellPixels = Math.max(firstSourceFrame.rect.width, firstSourceFrame.rect.height);
  const hasUniformCells = sourceAssetRecord.frames.every(
    ({ rect }) => rect.width === sourceCellPixels && rect.height === sourceCellPixels,
  );
  if (!hasUniformCells) throw Error('동일 크기의 정사각형 원본 셀만 지원합니다.');

  // 저장한 배치가 있으면 원본 기준점을 다시 적용하지 않는다. 이전 문서는 좌표 형식만 변환한다.
  let loadedProjectDocument = savedProjectDocument;
  if (!loadedProjectDocument) {
    const firstFrameBounds = spriteBodyBounds.get(firstSourceFrame.frameId);
    const sourceReferenceHeight =
      sourceAssetRecord.source?.runtimeScale?.sourceHeight || firstFrameBounds.bottom - firstFrameBounds.top;
    const useRegisteredAnchor = sourceIdentifierValue.startsWith(REGISTERED_SPRITE_PREFIX);
    const defaultFrameSettings = sourceAssetRecord.frames.map((currentFrameRecord) => [
      currentFrameRecord.frameId,
      createSpriteDefaultSettings(
        currentFrameRecord,
        sourceCellPixels,
        spriteBodyBounds.get(currentFrameRecord.frameId),
        useRegisteredAnchor,
      ),
    ]);
    loadedProjectDocument = {
      version: 3,
      source: sourceIdentifierValue,
      output: { cellSize: sourceCellPixels, targetHeight: Math.min(sourceCellPixels, sourceReferenceHeight) },
      frames: Object.fromEntries(defaultFrameSettings),
    };
  }
  upgradeSpriteProjectDocument(loadedProjectDocument);
  for (const currentSourceFrame of sourceAssetRecord.frames) {
    const savedFrameSettings = loadedProjectDocument.frames[currentSourceFrame.frameId];
    if (!savedFrameSettings) throw Error('원본과 저장된 편집 프레임이 다릅니다.');
    validateSpriteFrameSettings(savedFrameSettings);
  }
  return loadedProjectDocument;
}

function selectInitialSpriteAsset(catalogAssets, savedAssetIdentifier) {
  const availableAssetIds = new Set(catalogAssets.map((assetRecord) => assetRecord.id));
  if (availableAssetIds.has(savedAssetIdentifier)) return savedAssetIdentifier;
  return availableAssetIds.has(SPRITE_DEFAULT_SOURCE_ID) ? SPRITE_DEFAULT_SOURCE_ID : null;
}

// 문서당 한 번 초기화한다. 검수 창을 숨겨도 편집 내용은 유지하고 재생만 멈춘다.
function bindSpriteEditorLifecycle(editorWindow, editorDocument, { hasUnsavedChanges, stopPlayback }) {
  editorWindow.addEventListener('beforeunload', (unloadEvent) => {
    if (!hasUnsavedChanges()) return;
    unloadEvent.preventDefault();
    unloadEvent.returnValue = '';
  });
  editorDocument.addEventListener(SPRITE_PANE_HIDDEN_EVENT, () => stopPlayback());
  editorDocument.addEventListener('visibilitychange', () => {
    if (editorDocument.hidden) stopPlayback();
  });
}

if (typeof module !== 'undefined')
  module.exports = {
    bindSpriteEditorLifecycle,
    selectInitialSpriteAsset,
    prepareSpriteProjectDocument,
    calculateSpriteCenterSettings,
    calculateSpriteFloorSettings,
    calculateSpriteHeightSettings,
    buildSpriteBatchSettings,
    selectSpriteScopeFrames,
    upgradeSpriteProjectDocument,
    calculateSpriteScaleNudge,
    calculateSpriteOutputAnchor,
    calculateSpriteDrawRectangle,
    createSpriteDefaultSettings,
    calculateSpritePointerPosition,
    createSpriteSheetLayout,
    validateSpriteFrameSettings,
  };
if (typeof document !== 'undefined')
  void (async function initializeSpriteEditorComponent() {
    const spriteRootElement = document.getElementById('sprite-editor-root') || document.querySelector('main');
    if (spriteRootElement.dataset.initialized === SPRITE_INITIALIZED) return;
    spriteRootElement.dataset.initialized = SPRITE_INITIALIZED;
    const findSpriteElement = (currentElementName) => document.getElementById('sprite-' + currentElementName);
    const spriteServerBase = window.spriteEditorServerBase || window.location.origin;
    const resolveSpriteUrl = (currentPathValue) => new URL(currentPathValue, spriteServerBase).toString();
    const spriteCanvasElement = findSpriteElement('canvas');
    const currentSpriteOptions = {
      zoom: '2',
      background: 'checker',
      speed: '1',
      guides: true,
      onion: false,
      mode: spritePointerMode.move,
    };
    let currentSpriteDirection = 'down_left';
    let currentSpriteScope = spriteScope.selected;
    let currentSelectedFrames = new Set();
    const currentScopeLabels = {
      selected: '현재 프레임',
      direction: '현재 방향',
      clip: '모든 프레임',
      custom: '체크한 프레임',
    };
    const readSpriteScopeName = () =>
      findSpriteElement('scope')?.querySelector('input:checked')?.value || currentSpriteScope;
    function selectSpriteCustomScope() {
      currentSpriteScope = spriteScope.custom;
      const currentScopeInput = findSpriteElement('scope')?.querySelector('input[value="custom"]');
      if (currentScopeInput) currentScopeInput.checked = true;
    }
    window.spriteEditorScopeControls = (currentScopeName) => {
      if (!Object.hasOwn(currentScopeLabels, currentScopeName)) throw Error('지원하지 않는 편집 범위입니다.');
      currentSpriteScope = currentScopeName;
      updateSpriteScopeSummary();
      return `${currentScopeLabels[currentScopeName]}에 적용합니다. 실제 대상 수는 편집 화면에서 확인하세요.`;
    };
    let currentAssetChoices = [];
    const readSpriteViewOption = (currentOptionName) => {
      const currentInputElement = findSpriteElement(currentOptionName);
      return currentInputElement
        ? currentInputElement.type === SPRITE_CHECKBOX_TYPE
          ? currentInputElement.checked
          : currentInputElement.value
        : currentSpriteOptions[currentOptionName];
    };
    const spriteImageCache = new Map(),
      spriteBodyBounds = new Map(),
      spriteUndoRecords = [];
    let spriteSourceRecord = null,
      spriteProjectDocument = null,
      spriteFramePosition = 0,
      spritePlaybackHandle = null,
      spriteLoadingVersion = 0,
      spriteDirtyState = false,
      spriteBusyState = false,
      spriteDragOrigin = null,
      spriteSavedSnapshot = null;
    const readSpriteCellPixels = () =>
      spriteProjectDocument?.output.cellSize || spriteSourceRecord?.frames[0].rect.width || 384;
    const readSpriteDirectionFrames = () =>
      spriteSourceRecord?.frames.filter(
        (currentFrameRecord) =>
          currentFrameRecord.direction === (findSpriteElement('direction')?.value || currentSpriteDirection),
      ) || [];
    const readSpriteCurrentFrame = () => readSpriteDirectionFrames()[spriteFramePosition];
    const readSpriteCurrentSettings = () => spriteProjectDocument?.frames[readSpriteCurrentFrame()?.frameId];
    const currentSessionLogs = [];
    window.spriteEditorReadLog = () => currentSessionLogs.join('\n');
    function appendSpriteStatusMessage(currentStatusText) {
      findSpriteElement('status').textContent = currentStatusText;
      currentSessionLogs.push(new Date().toLocaleTimeString() + ' / sprite-editor / ' + currentStatusText);
      if (currentSessionLogs.length > SPRITE_SESSION_LOG_LIMIT) currentSessionLogs.shift();
      const currentLogElement = findSpriteElement('log');
      if (currentLogElement) currentLogElement.textContent = window.spriteEditorReadLog();
    }
    function updateSpriteControlStates() {
      for (const currentButtonElement of spriteRootElement.querySelectorAll('button')) {
        const currentButtonName = currentButtonElement.id;
        let disabledReasonText = spriteBusyState
          ? '원본 로딩 완료 후 사용할 수 있습니다.'
          : !spriteSourceRecord
            ? '에셋을 선택한 뒤 불러오세요.'
            : '';
        if (currentButtonName === spriteControlId.spriteAssetLoad)
          disabledReasonText = spriteBusyState ? '현재 작업 완료 후 다시 불러오세요.' : '';
        if (currentButtonName === spriteControlId.spriteUndo && !spriteUndoRecords.length)
          disabledReasonText = '편집한 뒤 실행 취소할 수 있습니다.';
        if (currentButtonName === spriteControlId.spriteStop && spritePlaybackHandle === null)
          disabledReasonText = '재생 버튼을 누르면 일시정지할 수 있습니다.';
        if (currentButtonName === spriteControlId.spritePlay && spritePlaybackHandle !== null)
          disabledReasonText = '현재 재생 중입니다. 일시정지 후 다시 재생하세요.';
        currentButtonElement.disabled = Boolean(disabledReasonText);
        currentButtonElement.title = disabledReasonText;
        currentButtonElement.setAttribute('aria-description', disabledReasonText);
      }
      for (const currentInputElement of spriteRootElement.querySelectorAll('input,select')) {
        const nextDisabledState =
          spriteBusyState || (!spriteSourceRecord && currentInputElement.id !== spriteControlId.spriteAsset);
        if (currentInputElement.disabled !== nextDisabledState)
          currentInputElement.disabled = nextDisabledState;
      }
    }
    function stopSpritePlayback() {
      if (spritePlaybackHandle !== null) cancelAnimationFrame(spritePlaybackHandle);
      spritePlaybackHandle = null;
      updateSpriteControlStates();
    }
    function rememberSpriteDocumentChange() {
      stopSpritePlayback();
      spriteUndoRecords.push(structuredClone(spriteProjectDocument));
      if (spriteUndoRecords.length > SPRITE_UNDO_RECORD_LIMIT) spriteUndoRecords.shift();
      spriteDirtyState = true;
    }
    async function requestSpriteManagementCommand(currentCommandName, currentCommandPayload) {
      const commandResponseValue = await fetch(resolveSpriteUrl(SPRITE_MANAGEMENT_ENDPOINT), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          service: SPRITE_ANIMATION_SERVICE,
          command: currentCommandName,
          payload: currentCommandPayload,
        }),
      });
      const commandResultValue = await commandResponseValue.json();
      if (!commandResponseValue.ok || commandResultValue.error)
        throw Error(commandResultValue.error || '관리 명령 실패');
      return commandResultValue;
    }
    async function loadSpriteSourceImage(currentImageUrl) {
      const resolvedImageUrl = resolveSpriteUrl(currentImageUrl);
      if (!spriteImageCache.has(resolvedImageUrl)) {
        const loadedImageValue = await new Promise((resolveImageLoad, rejectImageLoad) => {
          const currentImageElement = new Image();
          currentImageElement.onload = () => resolveImageLoad(currentImageElement);
          currentImageElement.onerror = () => rejectImageLoad(Error('이미지 로드 실패: ' + currentImageUrl));
          currentImageElement.src = resolvedImageUrl;
        });
        spriteImageCache.set(resolvedImageUrl, loadedImageValue);
      }
      return spriteImageCache.get(resolvedImageUrl);
    }
    function measureSpriteBodyBounds(currentFrameRecord) {
      const measureCanvasElement = document.createElement('canvas');
      measureCanvasElement.width = currentFrameRecord.rect.width;
      measureCanvasElement.height = currentFrameRecord.rect.height;
      const measureCanvasContext = measureCanvasElement.getContext('2d', { willReadFrequently: true }),
        currentFrameRect = currentFrameRecord.rect;
      measureCanvasContext.drawImage(
        spriteImageCache.get(resolveSpriteUrl(currentFrameRecord.url)),
        currentFrameRect.x,
        currentFrameRect.y,
        currentFrameRect.width,
        currentFrameRect.height,
        0,
        0,
        currentFrameRect.width,
        currentFrameRect.height,
      );
      const measuredImagePixels = measureCanvasContext.getImageData(
        0,
        0,
        measureCanvasElement.width,
        measureCanvasElement.height,
      ).data;
      let firstOpaqueRow = measureCanvasElement.height,
        lastOpaqueRow = -1;
      for (let currentPixelIndex = 3; currentPixelIndex < measuredImagePixels.length; currentPixelIndex += 4)
        if (measuredImagePixels[currentPixelIndex] >= 128) {
          const currentPixelRow = Math.floor((currentPixelIndex - 3) / 4 / measureCanvasElement.width);
          firstOpaqueRow = Math.min(firstOpaqueRow, currentPixelRow);
          lastOpaqueRow = Math.max(lastOpaqueRow, currentPixelRow);
        }
      if (lastOpaqueRow <= firstOpaqueRow)
        throw Error('검수할 불투명 몸체 영역이 없습니다: ' + currentFrameRecord.frameId);
      return { top: firstOpaqueRow, bottom: lastOpaqueRow + 1 };
    }
    function drawSpriteFrameImage(
      currentCanvasContext,
      currentFrameRecord,
      currentFrameSettings,
      outputCellPixels,
    ) {
      const currentFrameRect = currentFrameRecord.rect,
        currentDrawRect = calculateSpriteDrawRectangle(
          currentFrameRecord,
          currentFrameSettings,
          outputCellPixels,
        );
      currentCanvasContext.drawImage(
        spriteImageCache.get(resolveSpriteUrl(currentFrameRecord.url)),
        currentFrameRect.x,
        currentFrameRect.y,
        currentFrameRect.width,
        currentFrameRect.height,
        currentDrawRect.x,
        currentDrawRect.y,
        currentDrawRect.width,
        currentDrawRect.height,
      );
    }
    function prepareSpriteCanvasContext(currentCanvasElement, outputCellPixels) {
      currentCanvasElement.width = outputCellPixels;
      currentCanvasElement.height = outputCellPixels;
      return currentCanvasElement.getContext('2d');
    }
    function drawSpriteGuideLines(currentCanvasContext, currentFrameSettings, outputCellPixels) {
      const outputAnchorPoint = calculateSpriteOutputAnchor(outputCellPixels);
      const transformSpriteGuidePoint = (sourcePointX, sourcePointY) => ({
        x:
          outputAnchorPoint.x +
          (sourcePointX - currentFrameSettings.anchorX) * currentFrameSettings.scale +
          currentFrameSettings.x,
        y:
          outputAnchorPoint.y +
          (sourcePointY - currentFrameSettings.anchorY) * currentFrameSettings.scale +
          currentFrameSettings.y,
      });
      const guideDisplayStyle = SPRITE_GUIDE_DISPLAY_STYLE;
      const guidePixelRatio =
        outputCellPixels / Math.max(1, currentCanvasContext.canvas.getBoundingClientRect().width);
      function strokeSpriteGuideLine(firstPointX, firstPointY, lastPointX, lastPointY, guideColorValue) {
        currentCanvasContext.beginPath();
        currentCanvasContext.moveTo(firstPointX, firstPointY);
        currentCanvasContext.lineTo(lastPointX, lastPointY);
        currentCanvasContext.strokeStyle = guideDisplayStyle.outline;
        currentCanvasContext.lineWidth = guideDisplayStyle.outlineWidth * guidePixelRatio;
        currentCanvasContext.stroke();
        currentCanvasContext.strokeStyle = guideColorValue;
        currentCanvasContext.lineWidth = guideDisplayStyle.lineWidth * guidePixelRatio;
        currentCanvasContext.stroke();
      }
      function drawSpriteGuideLabel(currentLabelText, currentLabelPosition, currentLabelColor) {
        const currentLabelPadding = guideDisplayStyle.labelPadding * guidePixelRatio,
          currentLabelHeight = guideDisplayStyle.labelHeight * guidePixelRatio,
          currentLabelInset = guideDisplayStyle.labelInset * guidePixelRatio;
        const currentLabelWidth =
          currentCanvasContext.measureText(currentLabelText).width + currentLabelPadding * 2;
        const currentLabelTop = Math.max(
          currentLabelInset,
          Math.min(
            outputCellPixels - currentLabelHeight - currentLabelInset,
            currentLabelPosition - currentLabelHeight / 2,
          ),
        );
        currentCanvasContext.fillStyle = guideDisplayStyle.outline;
        currentCanvasContext.fillRect(
          currentLabelInset,
          currentLabelTop,
          currentLabelWidth,
          currentLabelHeight,
        );
        currentCanvasContext.fillStyle = currentLabelColor;
        currentCanvasContext.fillText(
          currentLabelText,
          currentLabelInset + currentLabelPadding,
          currentLabelTop + currentLabelHeight / 2,
        );
      }
      const headGuidePoint = transformSpriteGuidePoint(
          currentFrameSettings.center,
          currentFrameSettings.head,
        ),
        floorGuidePoint = transformSpriteGuidePoint(currentFrameSettings.center, currentFrameSettings.floor),
        anchorGuidePoint = transformSpriteGuidePoint(
          currentFrameSettings.anchorX,
          currentFrameSettings.anchorY,
        );
      currentCanvasContext.save();
      currentCanvasContext.lineCap = 'butt';
      currentCanvasContext.setLineDash([
        guideDisplayStyle.dashLength * guidePixelRatio,
        guideDisplayStyle.dashGap * guidePixelRatio,
      ]);
      strokeSpriteGuideLine(
        outputAnchorPoint.x,
        0,
        outputAnchorPoint.x,
        outputCellPixels,
        SPRITE_GUIDE_COLOR_VALUES.center,
      );
      strokeSpriteGuideLine(
        0,
        outputAnchorPoint.y,
        outputCellPixels,
        outputAnchorPoint.y,
        SPRITE_GUIDE_COLOR_VALUES.floor,
      );
      currentCanvasContext.setLineDash([]);
      strokeSpriteGuideLine(
        headGuidePoint.x,
        headGuidePoint.y,
        floorGuidePoint.x,
        floorGuidePoint.y,
        SPRITE_GUIDE_COLOR_VALUES.center,
      );
      strokeSpriteGuideLine(
        0,
        headGuidePoint.y,
        outputCellPixels,
        headGuidePoint.y,
        SPRITE_GUIDE_COLOR_VALUES.head,
      );
      strokeSpriteGuideLine(
        0,
        floorGuidePoint.y,
        outputCellPixels,
        floorGuidePoint.y,
        SPRITE_GUIDE_COLOR_VALUES.floor,
      );
      const anchorMarkerRadius = guideDisplayStyle.anchorRadius * guidePixelRatio;
      currentCanvasContext.beginPath();
      currentCanvasContext.arc(anchorGuidePoint.x, anchorGuidePoint.y, anchorMarkerRadius, 0, Math.PI * 2);
      currentCanvasContext.fillStyle = guideDisplayStyle.outline;
      currentCanvasContext.fill();
      currentCanvasContext.strokeStyle = SPRITE_GUIDE_COLOR_VALUES.anchor;
      currentCanvasContext.lineWidth = guideDisplayStyle.lineWidth * guidePixelRatio;
      currentCanvasContext.stroke();
      strokeSpriteGuideLine(
        anchorGuidePoint.x - anchorMarkerRadius,
        anchorGuidePoint.y,
        anchorGuidePoint.x + anchorMarkerRadius,
        anchorGuidePoint.y,
        SPRITE_GUIDE_COLOR_VALUES.anchor,
      );
      strokeSpriteGuideLine(
        anchorGuidePoint.x,
        anchorGuidePoint.y - anchorMarkerRadius,
        anchorGuidePoint.x,
        anchorGuidePoint.y + anchorMarkerRadius,
        SPRITE_GUIDE_COLOR_VALUES.anchor,
      );
      currentCanvasContext.font = `bold ${guideDisplayStyle.fontSize * guidePixelRatio}px sans-serif`;
      currentCanvasContext.textBaseline = 'middle';
      drawSpriteGuideLabel('머리', headGuidePoint.y, SPRITE_GUIDE_COLOR_VALUES.head);
      drawSpriteGuideLabel(
        '중심',
        (headGuidePoint.y + floorGuidePoint.y) / 2,
        SPRITE_GUIDE_COLOR_VALUES.center,
      );
      drawSpriteGuideLabel('바닥', floorGuidePoint.y, SPRITE_GUIDE_COLOR_VALUES.floor);
      for (const [currentGuideIndex, currentGuideRecord] of (spriteProjectDocument.guides || []).entries()) {
        const currentGuidePosition = currentGuideRecord.position * outputCellPixels;
        currentCanvasContext.setLineDash([
          guideDisplayStyle.dashLength * guidePixelRatio,
          guideDisplayStyle.dashGap * guidePixelRatio,
        ]);
        if (currentGuideRecord.axis === spriteGuideAxis.horizontal)
          strokeSpriteGuideLine(
            0,
            currentGuidePosition,
            outputCellPixels,
            currentGuidePosition,
            SPRITE_GUIDE_COLOR_VALUES.head,
          );
        else
          strokeSpriteGuideLine(
            currentGuidePosition,
            0,
            currentGuidePosition,
            outputCellPixels,
            SPRITE_GUIDE_COLOR_VALUES.center,
          );
        currentCanvasContext.setLineDash([]);
      }
      currentCanvasContext.restore();
    }
    function renderSpriteSheetCanvas(currentCanvasElement, sourceFrameRecords, currentProjectSnapshot) {
      const outputCellPixels = currentProjectSnapshot.output.cellSize,
        currentSheetLayout = createSpriteSheetLayout(sourceFrameRecords, outputCellPixels);
      currentCanvasElement.width = currentSheetLayout.width;
      currentCanvasElement.height = currentSheetLayout.height;
      const currentCanvasContext = currentCanvasElement.getContext('2d');
      for (const currentSheetCell of currentSheetLayout.frames) {
        currentCanvasContext.save();
        currentCanvasContext.beginPath();
        currentCanvasContext.rect(currentSheetCell.x, currentSheetCell.y, outputCellPixels, outputCellPixels);
        currentCanvasContext.clip();
        currentCanvasContext.translate(currentSheetCell.x, currentSheetCell.y);
        drawSpriteFrameImage(
          currentCanvasContext,
          currentSheetCell.frame,
          currentProjectSnapshot.frames[currentSheetCell.frame.frameId],
          outputCellPixels,
        );
        currentCanvasContext.restore();
      }
      return currentSheetLayout;
    }
    function rebuildSpriteDirectionCanvases() {
      if (!spriteSourceRecord) return;
      findSpriteElement('directions')?.replaceChildren(
        ...Object.keys(SPRITE_DIRECTION_LABELS)
          .filter((currentDirectionName) =>
            spriteSourceRecord.frames.some(
              (currentFrameRecord) => currentFrameRecord.direction === currentDirectionName,
            ),
          )
          .map((directionKeyName) => {
            const directionFigureElement = document.createElement('figure'),
              directionCanvasElement = document.createElement('canvas'),
              directionCaptionElement = document.createElement('figcaption');
            directionCaptionElement.textContent = SPRITE_DIRECTION_LABELS[directionKeyName];
            directionCanvasElement.className = 'sprite-preview';
            directionCanvasElement.dataset.direction = directionKeyName;
            directionCanvasElement.setAttribute(
              'aria-label',
              SPRITE_DIRECTION_LABELS[directionKeyName] + ' 동기 재생',
            );
            directionFigureElement.append(directionCaptionElement, directionCanvasElement);
            return directionFigureElement;
          }),
      );
    }
    window.spriteEditorDirectionPreview = () => {
      requestAnimationFrame(() => {
        rebuildSpriteDirectionCanvases();
        renderSpriteEditorFrame();
      });
    };
    let currentSheetVisible = false;
    window.spriteEditorSheetVisibility = (currentPanelVisible) => {
      currentSheetVisible = currentPanelVisible;
      requestAnimationFrame(refreshSpriteSheetOverview);
    };
    function refreshSpriteSheetOverview() {
      if (!spriteSourceRecord || !(findSpriteElement('sheet-details')?.open ?? currentSheetVisible)) return;
      try {
        const currentSheetLayout = renderSpriteSheetCanvas(
          findSpriteElement('sheet'),
          spriteSourceRecord.frames,
          spriteProjectDocument,
        );
        findSpriteElement('sheet-info').textContent =
          `${currentSheetLayout.columns}열 × ${currentSheetLayout.rows}행 · ${currentSheetLayout.width}×${currentSheetLayout.height}px · 가이드 없는 편집본`;
      } catch (currentErrorValue) {
        appendSpriteStatusMessage(currentErrorValue.message);
      }
    }
    function renderSpriteEditorFrame() {
      updateSpriteDisplayZoom();
      const currentFrameRecord = readSpriteCurrentFrame();
      if (!currentFrameRecord) return;
      updateSpriteScopeSummary();
      spriteDirtyState = JSON.stringify(spriteProjectDocument) !== spriteSavedSnapshot;
      const currentFrameSettings = readSpriteCurrentSettings(),
        outputCellPixels = readSpriteCellPixels(),
        directionFrameRecords = readSpriteDirectionFrames();
      const editedCanvasContext = prepareSpriteCanvasContext(spriteCanvasElement, outputCellPixels);
      if (readSpriteViewOption('onion') && directionFrameRecords.length > 1) {
        const previousFrameRecord =
          directionFrameRecords[
            (spriteFramePosition + directionFrameRecords.length - 1) % directionFrameRecords.length
          ];
        editedCanvasContext.globalAlpha = 0.22;
        drawSpriteFrameImage(
          editedCanvasContext,
          previousFrameRecord,
          spriteProjectDocument.frames[previousFrameRecord.frameId],
          outputCellPixels,
        );
        editedCanvasContext.globalAlpha = 1;
      }
      drawSpriteFrameImage(editedCanvasContext, currentFrameRecord, currentFrameSettings, outputCellPixels);
      if (readSpriteViewOption('guides'))
        drawSpriteGuideLines(editedCanvasContext, currentFrameSettings, outputCellPixels);
      for (const currentFieldName of Object.keys(SPRITE_FRAME_FIELDS))
        if (findSpriteElement('field-' + currentFieldName))
          findSpriteElement('field-' + currentFieldName).value =
            currentFieldName === SPRITE_SCALE_FIELD
              ? currentFrameSettings[currentFieldName].toFixed(2)
              : Math.round(currentFrameSettings[currentFieldName]);
      findSpriteElement('timeline').max = directionFrameRecords.length - 1;
      findSpriteElement('timeline').value = spriteFramePosition;
      findSpriteElement('position').textContent =
        `${spriteFramePosition + 1} / ${directionFrameRecords.length} · ${spriteSourceRecord.fps} FPS · ${spritePlaybackHandle === null ? '정지' : '재생 중'}`;
      findSpriteElement('output-info').textContent =
        `출력 ${outputCellPixels}×${outputCellPixels}px · 기준점 (${calculateSpriteOutputAnchor(outputCellPixels).x}, ${calculateSpriteOutputAnchor(outputCellPixels).y})`;
      findSpriteElement('nudge-position').textContent =
        `X ${currentFrameSettings.x}px · Y ${currentFrameSettings.y}px`;
      const currentBodyHeight =
        (currentFrameSettings.floor - currentFrameSettings.head) * currentFrameSettings.scale;
      findSpriteElement('scale-position').textContent =
        `몸체 높이 ${currentBodyHeight.toFixed(2)}px · 배율 ${currentFrameSettings.scale.toFixed(2)}`;
      const currentDrawRect = calculateSpriteDrawRectangle(
        currentFrameRecord,
        currentFrameSettings,
        outputCellPixels,
      );
      const currentHeadPosition = currentDrawRect.y + currentFrameSettings.head * currentFrameSettings.scale,
        currentFloorPosition = currentDrawRect.y + currentFrameSettings.floor * currentFrameSettings.scale;
      findSpriteElement('measurement').textContent =
        `${currentFrameRecord.frameId} · 몸체 높이 ${currentBodyHeight.toFixed(1)}px · 머리 ${currentHeadPosition.toFixed(1)} / 바닥 ${currentFloorPosition.toFixed(1)}px${currentHeadPosition < 0 || currentFloorPosition >= outputCellPixels ? ' · 주의: 몸체가 출력 셀 밖으로 벗어납니다.' : ''}${spriteDirtyState ? ' · 저장 전 변경 있음' : ''}`;
      for (const [currentFrameIndex, currentButtonElement] of [
        ...findSpriteElement('strip').children,
      ].entries())
        currentButtonElement.setAttribute('aria-pressed', String(currentFrameIndex === spriteFramePosition));
      for (const currentDirectionCanvas of findSpriteElement('directions')?.querySelectorAll('canvas') ||
        []) {
        const syncFrameRecords = spriteSourceRecord.frames.filter(
            (currentSourceFrame) => currentSourceFrame.direction === currentDirectionCanvas.dataset.direction,
          ),
          syncFrameRecord = syncFrameRecords[spriteFramePosition % syncFrameRecords.length];
        const syncCanvasContext = prepareSpriteCanvasContext(currentDirectionCanvas, outputCellPixels);
        drawSpriteFrameImage(
          syncCanvasContext,
          syncFrameRecord,
          spriteProjectDocument.frames[syncFrameRecord.frameId],
          outputCellPixels,
        );
      }
      updateSpriteControlStates();
    }
    function rebuildSpriteFrameStrip() {
      findSpriteElement('strip').replaceChildren(
        ...readSpriteDirectionFrames().map((currentFrameRecord, currentFrameIndex) => {
          const currentButtonElement = document.createElement('button'),
            currentPreviewCanvas = document.createElement('canvas');
          currentButtonElement.setAttribute('aria-label', '프레임 ' + (currentFrameIndex + 1));
          const previewCanvasContext = prepareSpriteCanvasContext(
            currentPreviewCanvas,
            readSpriteCellPixels(),
          );
          drawSpriteFrameImage(
            previewCanvasContext,
            currentFrameRecord,
            spriteProjectDocument.frames[currentFrameRecord.frameId],
            readSpriteCellPixels(),
          );
          currentButtonElement.append(
            currentPreviewCanvas,
            document.createTextNode(String(currentFrameIndex + 1)),
          );
          currentButtonElement.onclick = () => {
            stopSpritePlayback();
            spriteFramePosition = currentFrameIndex;
            renderSpriteEditorFrame();
          };
          return currentButtonElement;
        }),
      );
    }
    function refreshSpriteEditedViews() {
      renderSpriteCustomGuides();
      rebuildSpriteFrameStrip();
      renderSpriteEditorFrame();
      refreshSpriteSheetOverview();
    }
    function restoreSpriteOutputControls() {
      const sourceCellPixels = spriteSourceRecord.frames[0].rect.width,
        previousCellPixels = spriteProjectDocument.output.cellSize;
      if (sourceCellPixels === previousCellPixels) return;
      const cellSizeRatio = sourceCellPixels / previousCellPixels,
        previousAnchorPoint = calculateSpriteOutputAnchor(previousCellPixels),
        nextAnchorPoint = calculateSpriteOutputAnchor(sourceCellPixels);
      for (const currentFrameSettings of Object.values(spriteProjectDocument.frames)) {
        currentFrameSettings.x =
          (previousAnchorPoint.x + currentFrameSettings.x) * cellSizeRatio - nextAnchorPoint.x;
        currentFrameSettings.y =
          (previousAnchorPoint.y + currentFrameSettings.y) * cellSizeRatio - nextAnchorPoint.y;
        currentFrameSettings.scale *= cellSizeRatio;
        validateSpriteFrameSettings(currentFrameSettings);
      }
      spriteProjectDocument.output = {
        cellSize: sourceCellPixels,
        targetHeight: spriteProjectDocument.output.targetHeight * cellSizeRatio,
      };
    }
    async function openSpriteSourceDocument(sourceIdentifierValue) {
      if (!sourceIdentifierValue) {
        appendSpriteStatusMessage('불러올 에셋을 선택하세요.');
        return;
      }
      if (spriteDirtyState && !confirm('저장하지 않은 편집이 있습니다. 다른 원본을 불러올까요?')) return;
      stopSpritePlayback();
      spriteBusyState = true;
      updateSpriteControlStates();
      const currentLoadingVersion = ++spriteLoadingVersion;
      appendSpriteStatusMessage('원본 이미지와 저장된 편집을 불러오는 중…');
      try {
        const sourceAssetRecord = await requestSpriteManagementCommand(SPRITE_SOURCE_COMMAND, {
            id: sourceIdentifierValue,
          }),
          savedProjectRecord = await requestSpriteManagementCommand(SPRITE_LOAD_COMMAND, {
            id: sourceIdentifierValue,
          });
        if (
          !sourceAssetRecord.frames?.length ||
          !Number.isFinite(sourceAssetRecord.fps) ||
          sourceAssetRecord.fps <= 0
        )
          throw Error('원본의 프레임 목록 또는 FPS가 올바르지 않습니다.');
        spriteImageCache.clear();
        spriteBodyBounds.clear();
        for (const currentImageUrl of new Set(
          sourceAssetRecord.frames.map((currentFrameRecord) => currentFrameRecord.url),
        ))
          await loadSpriteSourceImage(currentImageUrl);
        for (const currentFrameRecord of sourceAssetRecord.frames)
          spriteBodyBounds.set(currentFrameRecord.frameId, measureSpriteBodyBounds(currentFrameRecord));
        if (currentLoadingVersion !== spriteLoadingVersion) return;
        const loadedProjectDocument = prepareSpriteProjectDocument(
          sourceAssetRecord,
          savedProjectRecord.document,
          sourceIdentifierValue,
          spriteBodyBounds,
        );
        localStorage.setItem(SPRITE_SELECTED_SOURCE_KEY, sourceIdentifierValue);
        spriteSourceRecord = sourceAssetRecord;
        spriteProjectDocument = loadedProjectDocument;
        spriteSavedSnapshot = JSON.stringify(loadedProjectDocument);
        spriteFramePosition = 0;
        spriteUndoRecords.length = 0;
        spriteDirtyState = false;
        restoreSpriteOutputControls();
        spriteSavedSnapshot = JSON.stringify(spriteProjectDocument);
        const sourceDirectionNames = Object.keys(SPRITE_DIRECTION_LABELS).filter((directionKeyName) =>
          sourceAssetRecord.frames.some(
            (currentFrameRecord) => currentFrameRecord.direction === directionKeyName,
          ),
        );
        currentSpriteDirection = sourceDirectionNames[0];
        if (findSpriteElement('direction'))
          findSpriteElement('direction').replaceChildren(
            ...sourceDirectionNames.map(
              (directionKeyName) => new Option(SPRITE_DIRECTION_LABELS[directionKeyName], directionKeyName),
            ),
          );
        rebuildSpriteDirectionCanvases();
        findSpriteElement('summary').textContent =
          `${sourceAssetRecord.label} · 원본 셀 ${sourceAssetRecord.frames[0].rect.width}×${sourceAssetRecord.frames[0].rect.height} · ${sourceAssetRecord.frames.length}프레임 / ${sourceDirectionNames.length}방향 · ${sourceAssetRecord.fps} FPS · 검수 사본`;
        spriteHistoryViewState.page = 0;
        spriteHistoryViewState.selected = null;
        if (findSpriteElement('history-input')) findSpriteElement('history-input').textContent = '';
        await refreshSpriteSavedHistory();
        rebuildSpriteFrameSelection();
        if (findSpriteElement('target-floor'))
          findSpriteElement('target-floor').value = Math.round(readSpriteCellPixels() * 0.98);
        if (findSpriteElement('target-height'))
          findSpriteElement('target-height').value = Math.min(
            Math.round(readSpriteCellPixels() * 0.94),
            spriteProjectDocument.output.targetHeight,
          );
        refreshSpriteEditedViews();
        appendSpriteStatusMessage(
          (savedProjectRecord.warning ? savedProjectRecord.warning + ' · ' : '') +
            (savedProjectRecord.revision
              ? '저장본 복원: ' + savedProjectRecord.revision
              : '원본 로딩 완료 · 등록 에셋은 런타임 기준점 정렬을 적용합니다. 가이드는 필요 시 직접 조정하세요.'),
        );
      } catch (currentErrorValue) {
        spriteSourceRecord = null;
        spriteProjectDocument = null;
        appendSpriteStatusMessage(currentErrorValue.message);
      } finally {
        spriteBusyState = false;
        updateSpriteControlStates();
      }
    }
    function selectedSpriteScopeFrames() {
      return selectSpriteScopeFrames(
        spriteSourceRecord.frames,
        readSpriteCurrentFrame().frameId,
        readSpriteScopeName(),
        Array.from(currentSelectedFrames),
      );
    }
    function applySpriteBatchChange(transformFrameSettings) {
      const currentScopeFrames = selectedSpriteScopeFrames();
      if (!currentScopeFrames.length) throw Error('적용할 프레임을 하나 이상 선택하세요.');
      const nextSettingsLookup = buildSpriteBatchSettings(
        currentScopeFrames,
        spriteProjectDocument.frames,
        transformFrameSettings,
      );
      rememberSpriteDocumentChange();
      Object.assign(spriteProjectDocument.frames, nextSettingsLookup);
      refreshSpriteEditedViews();
      appendSpriteStatusMessage(`${currentScopeFrames.length}프레임 변경 · 실행 취소 가능 · 저장 전 변경`);
    }
    function updateSpriteScopeSummary() {
      if (spriteSourceRecord)
        findSpriteElement('scope-summary').textContent =
          `적용 대상: ${currentScopeLabels[readSpriteScopeName()]} · ${selectedSpriteScopeFrames().length}프레임 · 좌표 입력·미세 조절·정렬에 적용`;
    }
    for (const currentScopeInput of findSpriteElement('scope')?.querySelectorAll('input') || [])
      currentScopeInput.onchange = updateSpriteScopeSummary;
    window.spriteEditorAlignmentControls = (currentActionName, currentTargetValue) => {
      if (spriteBusyState) throw Error('에셋을 불러오는 중입니다. 완료 후 다시 시도하세요.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      if (!Object.values(spriteBatchAction).includes(currentActionName))
        throw Error('지원하지 않는 정렬 명령입니다.');
      if ([spriteBatchAction.floor, spriteBatchAction.height].includes(currentActionName)) {
        if (
          typeof currentTargetValue !== 'number' ||
          !Number.isFinite(currentTargetValue) ||
          currentTargetValue <= 0 ||
          currentTargetValue >= readSpriteCellPixels()
        )
          throw Error(`목표값은 0보다 크고 ${readSpriteCellPixels()}보다 작아야 합니다.`);
        applySpriteBatchChange((currentFrameSettings) =>
          currentActionName === spriteBatchAction.height
            ? calculateSpriteHeightSettings(currentFrameSettings, currentTargetValue)
            : calculateSpriteFloorSettings(currentFrameSettings, readSpriteCellPixels(), currentTargetValue),
        );
      } else if (currentActionName === spriteBatchAction.center)
        applySpriteBatchChange((currentFrameSettings) =>
          calculateSpriteCenterSettings(currentFrameSettings, readSpriteCellPixels()),
        );
      else {
        const currentCopiedSettings = structuredClone(readSpriteCurrentSettings());
        applySpriteBatchChange(() => ({ ...currentCopiedSettings }));
      }
      return `${selectedSpriteScopeFrames().length}프레임에 적용했습니다. 실행 취소할 수 있으며 저장 전 변경입니다.`;
    };
    function applySpriteAlignmentChange(normalizeBodyHeight) {
      try {
        window.spriteEditorAlignmentControls(
          normalizeBodyHeight ? spriteBatchAction.height : spriteBatchAction.floor,
          Number(findSpriteElement(normalizeBodyHeight ? 'target-height' : 'target-floor').value),
        );
      } catch (currentErrorValue) {
        appendSpriteStatusMessage(currentErrorValue.message);
      }
    }

    window.spriteEditorNumericControls = (currentActionName, currentFieldName, currentFieldValue) => {
      if (spriteBusyState) throw Error('에셋 로딩이 끝난 뒤 사용하세요.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      if (!['center', 'floor', 'head', 'anchorX', 'anchorY'].includes(currentFieldName))
        throw Error('지원하지 않는 기준 수치입니다.');
      if (currentActionName === spriteFieldAction.read)
        return [readSpriteCurrentSettings()[currentFieldName], '현재 프레임의 값을 읽었습니다.'];
      if (currentActionName !== spriteFieldAction.apply) throw Error('지원하지 않는 수치 명령입니다.');
      if (typeof currentFieldValue !== 'number' || !Number.isFinite(currentFieldValue))
        throw Error('유한한 숫자를 입력하세요.');
      applySpriteBatchChange((currentFrameSettings) => ({
        ...currentFrameSettings,
        [currentFieldName]: currentFieldValue,
      }));
      return [
        currentFieldValue,
        `${selectedSpriteScopeFrames().length}프레임에 기준 수치를 적용했습니다. 실행 취소할 수 있습니다.`,
      ];
    };
    if (findSpriteElement('fields')) {
      for (const [currentFieldName, currentFieldLabel] of Object.entries(SPRITE_FRAME_FIELDS)) {
        const currentFieldInput = document.createElement('input'),
          currentFieldWrapper = document.createElement('label');
        currentFieldInput.type = 'number';
        currentFieldInput.step = currentFieldName === SPRITE_SCALE_FIELD ? '0.01' : '1';
        currentFieldInput.id = 'sprite-field-' + currentFieldName;
        currentFieldWrapper.textContent = currentFieldLabel;
        currentFieldWrapper.append(currentFieldInput);
        const currentFieldGroup = ['center', 'floor', 'head'].includes(currentFieldName)
          ? 'guide-fields'
          : ['anchorX', 'anchorY'].includes(currentFieldName)
            ? 'anchor-fields'
            : currentFieldName === SPRITE_SCALE_FIELD
              ? 'scale-fields'
              : 'placement-fields';
        findSpriteElement(currentFieldGroup).append(currentFieldWrapper);
        currentFieldInput.onchange = () => {
          if (!spriteProjectDocument) return;
          try {
            if (!currentFieldInput.value.trim()) throw Error('숫자를 입력하세요.');
            applySpriteBatchChange((currentFrameSettings) => ({
              ...currentFrameSettings,
              [currentFieldName]:
                currentFieldName === SPRITE_SCALE_FIELD
                  ? Math.round(Number(currentFieldInput.value) * 100) / 100
                  : Math.round(Number(currentFieldInput.value)),
            }));
          } catch (currentErrorValue) {
            appendSpriteStatusMessage(currentErrorValue.message);
            renderSpriteEditorFrame();
          }
        };
      }
      const scaleStepControls = document.createElement('div');
      scaleStepControls.className = 'sprite-scale-buttons';
      for (const currentScaleDelta of [-0.01, 0.01]) {
        const currentScaleButton = document.createElement('button');
        currentScaleButton.type = 'button';
        currentScaleButton.textContent = currentScaleDelta < 0 ? '−0.01' : '+0.01';
        currentScaleButton.onclick = () => {
          if (!spriteProjectDocument || spriteBusyState) return;
          try {
            applySpriteBatchChange((currentFrameSettings) => ({
              ...currentFrameSettings,
              scale: Math.round((currentFrameSettings.scale + currentScaleDelta) * 100) / 100,
            }));
          } catch (currentErrorValue) {
            appendSpriteStatusMessage(currentErrorValue.message);
          }
        };
        scaleStepControls.append(currentScaleButton);
      }
      findSpriteElement('scale-fields').append(scaleStepControls);
      const resetScaleButton = document.createElement('button');
      resetScaleButton.id = 'sprite-scale-reset';
      resetScaleButton.type = 'button';
      resetScaleButton.textContent = '1배로 초기화';
      resetScaleButton.setAttribute('aria-describedby', 'sprite-scale-reset-help');
      const resetScaleDescription = document.createElement('p');
      resetScaleDescription.id = 'sprite-scale-reset-help';
      resetScaleDescription.textContent = '편집 범위의 배율만 1로 변경합니다. 좌표·기준점은 유지됩니다.';
      findSpriteElement('scale-fields').append(resetScaleButton, resetScaleDescription);
      resetScaleButton.onclick = () => {
        if (!spriteProjectDocument || spriteBusyState) return;
        try {
          applySpriteBatchChange((currentFrameSettings) => ({ ...currentFrameSettings, scale: 1 }));
        } catch (currentErrorValue) {
          appendSpriteStatusMessage(currentErrorValue.message);
        }
      };
    }
    const spriteHistoryViewState = { page: 0, selected: null };
    let currentSavedHistoryRecords = [];
    let currentSavedHistoryActions = null;
    async function resetSpriteSavedHistory(selectedHistoryRecord) {
      const currentSourceIdentifier = spriteProjectDocument?.source;
      if (!currentSourceIdentifier) return;
      const currentTargetLabel = selectedHistoryRecord
        ? selectedHistoryRecord.id
        : currentSourceIdentifier + '의 전체 저장 이력';
      if (
        !confirm(
          currentTargetLabel +
            '\n이력 목록에서만 제외합니다. 원본 이미지와 저장 JSON 파일, 현재 편집은 유지됩니다. 초기화할까요?',
        )
      )
        return;
      try {
        await requestSpriteManagementCommand(
          selectedHistoryRecord ? SPRITE_HISTORY_DELETE_COMMAND : SPRITE_HISTORY_RESET_COMMAND,
          {
            id: currentSourceIdentifier,
            ...(selectedHistoryRecord ? { revision: selectedHistoryRecord.id } : {}),
          },
        );
        if (spriteProjectDocument?.source !== currentSourceIdentifier) return;
        spriteHistoryViewState.selected = null;
        if (findSpriteElement('history-input')) findSpriteElement('history-input').textContent = '';
        if (findSpriteElement('history-details')) findSpriteElement('history-details').open = false;
        await refreshSpriteSavedHistory();
        appendSpriteStatusMessage('이력 초기화 완료 · 저장 파일은 보존됩니다.');
      } catch (currentErrorValue) {
        appendSpriteStatusMessage('이력 초기화 실패: ' + currentErrorValue.message);
        throw currentErrorValue;
      }
    }
    async function refreshSpriteSavedHistory() {
      const currentSourceIdentifier = spriteProjectDocument?.source;
      if (!currentSourceIdentifier) return;
      try {
        const currentHistoryResponse = await requestSpriteManagementCommand(SPRITE_HISTORY_COMMAND, {
          id: currentSourceIdentifier,
        });
        if (spriteProjectDocument?.source !== currentSourceIdentifier) return;
        currentSavedHistoryRecords = currentHistoryResponse.items;
        currentSavedHistoryActions = {
          refresh: refreshSpriteSavedHistory,
          remove: resetSpriteSavedHistory,
          reset: () => resetSpriteSavedHistory(null),
          inspect: (currentHistoryRecord) => {
            if (!findSpriteElement('history-input')) return;
            findSpriteElement('history-input').textContent = JSON.stringify(
              currentHistoryRecord.document,
              null,
              2,
            );
            findSpriteElement('history-details').open = true;
          },
          restore: (currentHistoryRecord) => {
            if (!currentHistoryRecord.compatible) {
              appendSpriteStatusMessage('원본 버전이 다른 이력입니다. 입력값 조회만 가능합니다.');
              return;
            }
            if (
              spriteDirtyState &&
              !confirm('저장 전 변경을 선택한 이력으로 교체할까요? 실행 취소로 되돌릴 수 있습니다.')
            )
              return;
            stopSpritePlayback();
            rememberSpriteDocumentChange();
            spriteProjectDocument = structuredClone(currentHistoryRecord.document);
            upgradeSpriteProjectDocument(spriteProjectDocument);
            restoreSpriteOutputControls();
            refreshSpriteEditedViews();
            appendSpriteStatusMessage(
              '이력 불러오기: ' +
                currentHistoryRecord.id +
                ' · 프로젝트 저장으로 새 이력을 남길 수 있습니다.',
            );
          },
        };
        if (!findSpriteElement('history')) return;
        renderSavedRecordHistory(
          findSpriteElement('history'),
          currentHistoryResponse.items,
          spriteHistoryViewState,
          currentSavedHistoryActions,
        );
        if (!currentHistoryResponse.items.length)
          findSpriteElement('history').append(
            document.createTextNode('저장된 이력이 없습니다. 프로젝트 저장으로 첫 이력을 남기세요.'),
          );
      } catch (currentErrorValue) {
        currentSavedHistoryRecords = [];
        currentSavedHistoryActions = null;
        appendSpriteStatusMessage('저장 이력 조회 실패: ' + currentErrorValue.message);
        throw currentErrorValue;
      }
    }
    window.spriteEditorHistoryControls = async (currentActionName, currentRevisionId) => {
      if (spriteBusyState) throw Error('에셋 로딩 또는 저장이 끝난 뒤 사용하세요.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      if (!Object.values(spriteHistoryAction).includes(currentActionName))
        throw Error('지원하지 않는 이력 명령입니다.');
      const currentRequestedSource = spriteProjectDocument.source;
      await refreshSpriteSavedHistory();
      if (spriteBusyState || spriteProjectDocument?.source !== currentRequestedSource)
        throw Error('조회 중 에셋이 변경되었습니다. 이력 목록을 다시 읽으세요.');
      const currentHistoryRecord = currentSavedHistoryRecords.find(
        (currentRecordValue) => currentRecordValue.id === currentRevisionId,
      );
      if (![spriteHistoryAction.list, spriteHistoryAction.reset].includes(currentActionName) && !currentHistoryRecord)
        throw Error('이력을 선택하고 다시 시도하세요.');
      if (currentActionName === spriteHistoryAction.restore) {
        if (!currentHistoryRecord.compatible)
          throw Error('원본 버전이 다른 이력은 입력값 조회만 가능합니다.');
        currentSavedHistoryActions.restore(currentHistoryRecord);
      }
      if (currentActionName === spriteHistoryAction.remove) await resetSpriteSavedHistory(currentHistoryRecord);
      if (currentActionName === spriteHistoryAction.reset) await resetSpriteSavedHistory(null);
      const currentSelectedRecord = currentSavedHistoryRecords.find(
        (currentRecordValue) => currentRecordValue.id === currentRevisionId,
      );
      return [
        {
          __type__: 'update',
          choices: currentSavedHistoryRecords.map((currentRecordValue) => [
            currentRecordValue.id + (currentRecordValue.compatible ? '' : ' · 조회 전용'),
            currentRecordValue.id,
          ]),
          value: currentSelectedRecord?.id || null,
        },
        currentSelectedRecord ? JSON.stringify(currentSelectedRecord.document, null, 2) : '',
        `저장 이력 ${currentSavedHistoryRecords.length}건 · 실제 편집 상태는 작업 화면을 확인하세요.`,
      ];
    };
    window.spriteEditorGuideControls = (currentActionName, currentGuideNumber, currentGuidePosition) => {
      if (spriteBusyState) throw Error('에셋 로딩이 끝난 뒤 사용하세요.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      const currentGuideRecords = spriteProjectDocument.guides || [];
      if (![...Object.values(spriteGuideAction), ...Object.values(spriteGuideAxis)].includes(currentActionName))
        throw Error('지원하지 않는 가이드 명령입니다.');
      const currentGuideIndex = currentGuideNumber - 1;
      if (
        [spriteGuideAction.apply, spriteGuideAction.remove].includes(currentActionName) &&
        (!Number.isInteger(currentGuideNumber) || !currentGuideRecords[currentGuideIndex])
      )
        throw Error('가이드 번호를 확인하세요.');
      if (Object.values(spriteGuideAxis).includes(currentActionName)) {
        if (currentGuideRecords.length >= SPRITE_CUSTOM_GUIDE_LIMIT) throw Error('가이드는 최대 32개입니다.');
        rememberSpriteDocumentChange();
        (spriteProjectDocument.guides ??= []).push({ axis: currentActionName, position: 0.5 });
      } else if (currentActionName === spriteGuideAction.apply) {
        if (
          typeof currentGuidePosition !== 'number' ||
          !Number.isFinite(currentGuidePosition) ||
          currentGuidePosition < 0 ||
          currentGuidePosition > readSpriteCellPixels()
        )
          throw Error(`가이드 위치는 0~${readSpriteCellPixels()}px입니다.`);
        rememberSpriteDocumentChange();
        currentGuideRecords[currentGuideIndex].position = currentGuidePosition / readSpriteCellPixels();
      } else if (currentActionName === spriteGuideAction.remove) {
        rememberSpriteDocumentChange();
        currentGuideRecords.splice(currentGuideIndex, 1);
      }
      if (currentActionName !== spriteGuideAction.read) refreshSpriteEditedViews();
      return (
        (spriteProjectDocument.guides || [])
          .map(
            (currentGuideRecord, currentRecordIndex) =>
              `${currentRecordIndex + 1}. ${currentGuideRecord.axis === spriteGuideAxis.horizontal ? '가로 Y' : '세로 X'}: ${Math.round(currentGuideRecord.position * readSpriteCellPixels() * 100) / 100}px`,
          )
          .join('\n') || '추가 가이드가 없습니다. 가로 또는 세로 가이드를 추가하세요.'
      );
    };
    function renderSpriteCustomGuides() {
      const currentGuideList = findSpriteElement('guide-list');
      if (!currentGuideList) return;
      currentGuideList.replaceChildren();
      for (const currentGuideAxis of Object.values(spriteGuideAxis))
        findSpriteElement('guide-' + currentGuideAxis).disabled =
          !spriteProjectDocument || (spriteProjectDocument.guides || []).length >= SPRITE_CUSTOM_GUIDE_LIMIT;
      if (!spriteProjectDocument) {
        currentGuideList.textContent = '원본을 불러오면 가이드를 추가할 수 있습니다.';
        return;
      }
      currentGuideList.textContent = (spriteProjectDocument.guides || []).length
        ? '최대 32개 · 변경 후 프로젝트 저장으로 보존합니다.'
        : '추가 가이드가 없습니다. 가로 또는 세로 가이드 추가를 누르세요.';
      for (const [currentGuideIndex, currentGuideRecord] of (spriteProjectDocument.guides || []).entries()) {
        const currentGuideRow = document.createElement('div'),
          currentGuideLabel = document.createElement('label'),
          currentGuideInput = document.createElement('input'),
          currentDeleteButton = document.createElement('button');
        currentGuideRow.className = 'sprite-toolbar';
        currentGuideLabel.textContent = `${currentGuideIndex + 1}. ${currentGuideRecord.axis === spriteGuideAxis.horizontal ? '가로 Y' : '세로 X'} (px)`;
        currentGuideInput.type = 'number';
        currentGuideInput.min = 0;
        currentGuideInput.max = readSpriteCellPixels();
        currentGuideInput.step = '1';
        currentGuideInput.value = Math.round(currentGuideRecord.position * readSpriteCellPixels());
        currentGuideInput.onchange = () => {
          const nextGuidePosition = Math.round(Number(currentGuideInput.value));
          if (
            !currentGuideInput.value.trim() ||
            !Number.isFinite(nextGuidePosition) ||
            nextGuidePosition < 0 ||
            nextGuidePosition > readSpriteCellPixels()
          ) {
            appendSpriteStatusMessage('가이드 위치는 0부터 출력 셀 크기 사이의 숫자여야 합니다.');
            renderSpriteCustomGuides();
            return;
          }
          rememberSpriteDocumentChange();
          currentGuideRecord.position = nextGuidePosition / readSpriteCellPixels();
          refreshSpriteEditedViews();
        };
        currentDeleteButton.textContent = '삭제';
        currentDeleteButton.setAttribute('aria-label', `${currentGuideIndex + 1}번 가이드 삭제`);
        currentDeleteButton.onclick = () => {
          rememberSpriteDocumentChange();
          spriteProjectDocument.guides.splice(currentGuideIndex, 1);
          refreshSpriteEditedViews();
        };
        currentGuideLabel.append(currentGuideInput);
        currentGuideRow.append(currentGuideLabel, currentDeleteButton);
        currentGuideList.append(currentGuideRow);
      }
    }
    for (const currentGuideAxis of Object.values(spriteGuideAxis))
      if (findSpriteElement('guide-' + currentGuideAxis))
        findSpriteElement('guide-' + currentGuideAxis).onclick = () => {
          if (
            !spriteProjectDocument ||
            (spriteProjectDocument.guides || []).length >= SPRITE_CUSTOM_GUIDE_LIMIT
          )
            return;
          rememberSpriteDocumentChange();
          (spriteProjectDocument.guides ??= []).push({ axis: currentGuideAxis, position: 0.5 });
          if (findSpriteElement('guides')) findSpriteElement('guides').checked = true;
          refreshSpriteEditedViews();
        };
    renderSpriteCustomGuides();
    for (const [currentScaleAction, currentHeightDelta] of [
      ['grow', 1],
      ['shrink', -1],
    ])
      if (findSpriteElement('scale-' + currentScaleAction))
        findSpriteElement('scale-' + currentScaleAction).onclick = () => {
          if (!spriteProjectDocument || spriteBusyState) return;
          try {
            applySpriteBatchChange((currentFrameSettings) =>
              calculateSpriteScaleNudge(currentFrameSettings, currentHeightDelta),
            );
          } catch (currentErrorValue) {
            appendSpriteStatusMessage(currentErrorValue.message);
          }
        };
    for (const [currentDirectionName, currentDirectionStep] of Object.entries(SPRITE_NUDGE_DIRECTION_STEPS))
      if (findSpriteElement('nudge-' + currentDirectionName))
        findSpriteElement('nudge-' + currentDirectionName).onclick = () => {
          if (!spriteProjectDocument || spriteBusyState) return;
          try {
            applySpriteBatchChange((currentFrameSettings) => ({
              ...currentFrameSettings,
              x: currentFrameSettings.x + currentDirectionStep.x,
              y: currentFrameSettings.y + currentDirectionStep.y,
            }));
          } catch (currentErrorValue) {
            appendSpriteStatusMessage(currentErrorValue.message);
          }
        };
    if (findSpriteElement('asset-load'))
      findSpriteElement('asset-load').onclick = () =>
        openSpriteSourceDocument(findSpriteElement('asset').value);
    if (findSpriteElement('direction'))
      findSpriteElement('direction').onchange = () => {
        stopSpritePlayback();
        spriteFramePosition = 0;
        refreshSpriteEditedViews();
      };
    for (const currentToggleName of ['guides', 'onion'])
      if (findSpriteElement(currentToggleName))
        findSpriteElement(currentToggleName).onchange = renderSpriteEditorFrame;
    function updateSpriteDisplayZoom() {
      const selectedDisplayZoom = readSpriteViewOption(spriteViewOption.zoom);
      spriteRootElement.style.setProperty(
        '--sprite-display-size',
        selectedDisplayZoom === SPRITE_FIT_ZOOM ? '100%' : `${readSpriteCellPixels() * Number(selectedDisplayZoom)}px`,
      );
    }
    if (findSpriteElement('zoom'))
      findSpriteElement('zoom').onchange = () => {
        updateSpriteDisplayZoom();
        renderSpriteEditorFrame();
      };
    if (findSpriteElement('background'))
      findSpriteElement('background').onchange = () => {
        spriteRootElement.dataset.background = findSpriteElement('background').value;
      };
    window.spriteEditorJoypadControls = (currentActionName, currentInputValues) => {
      if (spriteBusyState) throw Error('에셋을 불러오는 중입니다.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      const currentTargetFrames = selectedSpriteScopeFrames();
      const currentTransforms = currentTargetFrames.map(
        (currentFrameRecord) => spriteProjectDocument.frames[currentFrameRecord.frameId],
      );
      const currentNextTransforms = window.calculateJoypadTransforms(
        currentActionName,
        currentInputValues,
        currentTransforms,
      );
      if (currentActionName !== SPRITE_JOYPAD_READ) {
        currentNextTransforms.forEach(validateSpriteFrameSettings);
        rememberSpriteDocumentChange();
        currentTargetFrames.forEach((currentFrameRecord, currentRecordIndex) => {
          spriteProjectDocument.frames[currentFrameRecord.frameId] =
            currentNextTransforms[currentRecordIndex];
        });
        refreshSpriteEditedViews();
      }
      return {
        ...currentNextTransforms[0],
        message:
          currentActionName === SPRITE_JOYPAD_READ
            ? '첫 번째 편집 대상의 현재 값을 읽었습니다.'
            : '조이패드 적용 완료 · 실행 취소 가능 · 저장 전입니다.',
      };
    };
    window.spriteEditorSourceControls = async (currentCommandName, currentAssetValue) => {
      if (spriteBusyState) throw Error('에셋을 불러오는 중입니다. 완료 후 다시 시도하세요.');
      if (!currentAssetChoices.length)
        throw Error('등록 에셋 목록을 불러오지 못했습니다. 실행 로그를 확인하고 새로고침하세요.');
      if (currentCommandName === spriteAssetAction.load) {
        if (!currentAssetChoices.some((currentChoiceRecord) => currentChoiceRecord[1] === currentAssetValue))
          throw Error('등록 에셋을 선택하세요.');
        await openSpriteSourceDocument(currentAssetValue);
      } else if (currentCommandName !== spriteAssetAction.list) throw Error('지원하지 않는 에셋 명령입니다.');
      const currentDirectionNames = Object.keys(SPRITE_DIRECTION_LABELS).filter((currentDirectionName) =>
        spriteSourceRecord?.frames.some(
          (currentFrameRecord) => currentFrameRecord.direction === currentDirectionName,
        ),
      );
      return [
        { __type__: 'update', choices: currentAssetChoices, value: spriteProjectDocument?.source || null },
        {
          __type__: 'update',
          choices: currentDirectionNames.map((currentDirectionName) => [
            SPRITE_DIRECTION_LABELS[currentDirectionName],
            currentDirectionName,
          ]),
          value: currentDirectionNames.includes(currentSpriteDirection) ? currentSpriteDirection : null,
        },
        findSpriteElement('status').textContent,
      ];
    };
    window.spriteEditorDirectionControls = (currentDirectionValue) => {
      if (spriteBusyState) throw Error('에셋을 불러오는 중입니다. 완료 후 다시 시도하세요.');
      if (
        !spriteSourceRecord?.frames.some(
          (currentFrameRecord) => currentFrameRecord.direction === currentDirectionValue,
        )
      )
        throw Error('불러온 에셋에 없는 방향입니다. 에셋 목록을 읽으세요.');
      stopSpritePlayback();
      currentSpriteDirection = currentDirectionValue;
      spriteFramePosition = 0;
      refreshSpriteEditedViews();
      return `${SPRITE_DIRECTION_LABELS[currentDirectionValue]} · 1번 프레임으로 이동했습니다.`;
    };
    window.spriteEditorViewControls = (currentOptionName, currentOptionValue) => {
      const currentAllowedOptions = {
        [spriteViewOption.zoom]: [SPRITE_FIT_ZOOM, '1', '1.5', '2', '3', '4'],
        [spriteViewOption.background]: ['checker', 'dark', 'white'],
        [spriteViewOption.speed]: ['0.5', '1', '2'],
        guides: [true, false],
        onion: [true, false],
        [spriteViewOption.mode]: Object.values(spritePointerMode),
      };
      if (
        !Object.hasOwn(currentAllowedOptions, currentOptionName) ||
        !currentAllowedOptions[currentOptionName].includes(currentOptionValue)
      )
        throw Error('지원하지 않는 화면 설정입니다.');
      currentSpriteOptions[currentOptionName] = currentOptionValue;
      if (currentOptionName === spriteViewOption.zoom) updateSpriteDisplayZoom();
      if (currentOptionName === spriteViewOption.background) {
        spriteRootElement.dataset.background = currentOptionValue;
        const currentResultsRoot = document.getElementById('sprite-results-root');
        if (currentResultsRoot) currentResultsRoot.dataset.background = currentOptionValue;
      }
      if (currentOptionName === spriteViewOption.speed) stopSpritePlayback();
      renderSpriteEditorFrame();
      return currentOptionName === spriteViewOption.speed
        ? '재생 속도를 변경했습니다. 재생 버튼으로 시작하세요.'
        : '비교 화면 표시를 변경했습니다.';
    };
    window.spriteEditorSeekControls = (currentFrameNumber) => {
      if (spriteBusyState) throw Error('에셋을 불러오는 중입니다. 완료 후 다시 시도하세요.');
      const currentFrameCount = spriteProjectDocument ? readSpriteDirectionFrames().length : 0;
      if (!currentFrameCount) throw Error('등록 에셋을 먼저 불러오세요.');
      if (
        !Number.isInteger(currentFrameNumber) ||
        currentFrameNumber < 1 ||
        currentFrameNumber > currentFrameCount
      )
        throw Error(`프레임 번호는 1~${currentFrameCount}입니다.`);
      stopSpritePlayback();
      spriteFramePosition = currentFrameNumber - 1;
      renderSpriteEditorFrame();
      return `${currentFrameNumber} / ${currentFrameCount} 프레임으로 이동했습니다.`;
    };
    window.spriteEditorPlaybackControls = (currentActionName) => {
      if (spriteBusyState) throw Error('에셋을 불러오는 중입니다. 완료 후 다시 시도하세요.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      const currentFrameCount = readSpriteDirectionFrames().length;
      if (!currentFrameCount) throw Error('재생할 프레임이 없습니다.');
      if (!Object.values(spritePlaybackAction).includes(currentActionName))
        throw Error('지원하지 않는 재생 명령입니다.');
      stopSpritePlayback();
      if (currentActionName === spritePlaybackAction.prev || currentActionName === spritePlaybackAction.next)
        spriteFramePosition =
          (spriteFramePosition + (currentActionName === spritePlaybackAction.prev ? -1 : 1) + currentFrameCount) %
          currentFrameCount;
      if (currentActionName === spritePlaybackAction.play) {
        const currentInitialFrame = spriteFramePosition,
          currentPlaybackStart = performance.now(),
          currentFrameDuration = 1000 / spriteSourceRecord.fps / Number(readSpriteViewOption(spriteViewOption.speed));
        function advanceSpritePlaybackFrame(currentTimestampValue) {
          const nextFramePosition =
            (currentInitialFrame +
              Math.floor((currentTimestampValue - currentPlaybackStart) / currentFrameDuration)) %
            readSpriteDirectionFrames().length;
          if (nextFramePosition !== spriteFramePosition) {
            spriteFramePosition = nextFramePosition;
            renderSpriteEditorFrame();
          }
          spritePlaybackHandle = requestAnimationFrame(advanceSpritePlaybackFrame);
        }
        spritePlaybackHandle = requestAnimationFrame(advanceSpritePlaybackFrame);
      }
      renderSpriteEditorFrame();
      return currentActionName === spritePlaybackAction.play
        ? '재생 중입니다.'
        : `일시정지 · ${spriteFramePosition + 1} / ${currentFrameCount} 프레임`;
    };
    for (const currentActionName of Object.values(spritePlaybackAction)) {
      const currentButtonElement = findSpriteElement(currentActionName);
      if (currentButtonElement)
        currentButtonElement.onclick = () => {
          try {
            window.spriteEditorPlaybackControls(currentActionName);
          } catch (currentErrorValue) {
            appendSpriteStatusMessage(currentErrorValue.message);
          }
        };
    }
    findSpriteElement('timeline').oninput = () => {
      stopSpritePlayback();
      spriteFramePosition = Number(findSpriteElement('timeline').value);
      renderSpriteEditorFrame();
    };
    if (findSpriteElement('speed'))
      findSpriteElement('speed').onchange = () => {
        stopSpritePlayback();
        renderSpriteEditorFrame();
      };
    if (findSpriteElement('align-floor'))
      findSpriteElement('align-floor').onclick = () => applySpriteAlignmentChange(false);
    if (findSpriteElement('align-center'))
      findSpriteElement('align-center').onclick = () => {
        if (!spriteProjectDocument) return;
        try {
          applySpriteBatchChange((currentFrameSettings) =>
            calculateSpriteCenterSettings(currentFrameSettings, readSpriteCellPixels()),
          );
        } catch (currentErrorValue) {
          appendSpriteStatusMessage(currentErrorValue.message);
        }
      };
    if (findSpriteElement('normalize'))
      findSpriteElement('normalize').onclick = () => applySpriteAlignmentChange(true);
    function updateSpriteFrameSelection() {
      const currentSelectedCount = currentSelectedFrames.size;
      if (findSpriteElement('frame-summary'))
        findSpriteElement('frame-summary').textContent =
          `체크한 프레임: ${currentSelectedCount} / ${spriteSourceRecord?.frames.length || 0}`;
      updateSpriteScopeSummary();
    }
    function rebuildSpriteFrameSelection() {
      currentSelectedFrames.clear();
      findSpriteElement('frame-options')?.replaceChildren();
      for (const currentFrameRecord of spriteSourceRecord.frames) {
        if (!findSpriteElement('frame-options')) break;
        const currentFrameLabel = document.createElement('label'),
          currentFrameCheckbox = document.createElement('input');
        currentFrameCheckbox.type = SPRITE_CHECKBOX_TYPE;
        currentFrameCheckbox.value = currentFrameRecord.frameId;
        currentFrameCheckbox.onchange = () => {
          if (currentFrameCheckbox.checked) currentSelectedFrames.add(currentFrameRecord.frameId);
          else currentSelectedFrames.delete(currentFrameRecord.frameId);
          selectSpriteCustomScope();
          updateSpriteFrameSelection();
        };
        currentFrameLabel.append(currentFrameCheckbox, document.createTextNode(currentFrameRecord.frameId));
        findSpriteElement('frame-options').append(currentFrameLabel);
      }
      updateSpriteFrameSelection();
    }
    window.spriteEditorFrameChoices = (currentFrameSelection = null) => {
      const currentAvailableFrames =
        spriteSourceRecord?.frames.map((currentFrameRecord) => currentFrameRecord.frameId) || [];
      if (currentFrameSelection !== null) {
        if (spriteBusyState || !spriteProjectDocument)
          throw Error('등록 에셋 로딩 완료 후 프레임을 선택하세요.');
        if (
          !Array.isArray(currentFrameSelection) ||
          currentFrameSelection.some((currentFrameId) => !currentAvailableFrames.includes(currentFrameId))
        )
          throw Error('원본에 없는 프레임을 선택했습니다. 목록을 다시 확인하세요.');
        currentSelectedFrames = new Set(currentFrameSelection);
        selectSpriteCustomScope();
        updateSpriteFrameSelection();
      }
      return {
        __type__: 'update',
        choices: currentAvailableFrames.map((currentFrameId) => [currentFrameId, currentFrameId]),
        value: Array.from(currentSelectedFrames),
      };
    };
    window.spriteEditorSelectionControls = (currentActionName) => {
      if (spriteBusyState) throw Error('에셋을 불러오는 중입니다. 완료 후 다시 시도하세요.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      if (!Object.values(spriteSelectionAction).includes(currentActionName)) throw Error('지원하지 않는 프레임 선택 명령입니다.');
      currentSelectedFrames = new Set(
        currentActionName === spriteSelectionAction.all
          ? spriteSourceRecord.frames.map((currentFrameRecord) => currentFrameRecord.frameId)
          : [],
      );
      for (const currentFrameCheckbox of findSpriteElement('frame-options')?.querySelectorAll('input') || [])
        currentFrameCheckbox.checked = currentActionName === spriteSelectionAction.all;
      selectSpriteCustomScope();
      updateSpriteFrameSelection();
      return currentActionName === spriteSelectionAction.all
        ? `${spriteSourceRecord.frames.length}프레임을 선택했습니다.`
        : '선택을 해제했습니다. 편집하려면 프레임을 체크하거나 편집 범위를 변경하세요.';
    };
    for (const [currentButtonName, currentActionName] of [
      ['frames-all', spriteSelectionAction.all],
      ['frames-none', spriteSelectionAction.none],
    ]) {
      const currentButtonElement = findSpriteElement(currentButtonName);
      if (currentButtonElement)
        currentButtonElement.onclick = () => {
          try {
            window.spriteEditorSelectionControls(currentActionName);
          } catch (currentErrorValue) {
            appendSpriteStatusMessage(currentErrorValue.message);
          }
        };
    }
    if (findSpriteElement('apply'))
      findSpriteElement('apply').onclick = () => {
        if (!spriteProjectDocument) return;
        try {
          const copiedFrameSettings = structuredClone(readSpriteCurrentSettings());
          applySpriteBatchChange(() => ({ ...copiedFrameSettings }));
        } catch (currentErrorValue) {
          appendSpriteStatusMessage(currentErrorValue.message);
        }
      };
    window.spriteEditorEditControls = (currentActionName) => {
      if (spriteBusyState) throw Error('에셋을 불러오는 중입니다. 완료 후 다시 시도하세요.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      if (!Object.values(spriteEditAction).includes(currentActionName)) throw Error('지원하지 않는 편집 명령입니다.');
      if (currentActionName === spriteEditAction.undo) {
        if (!spriteUndoRecords.length)
          throw Error('실행 취소할 편집이 없습니다. 먼저 위치나 배율을 조정하세요.');
        stopSpritePlayback();
        spriteProjectDocument = spriteUndoRecords.pop();
        spriteDirtyState = true;
        restoreSpriteOutputControls();
      } else {
        rememberSpriteDocumentChange();
        const currentFrameRecord = readSpriteCurrentFrame();
        spriteProjectDocument.frames[currentFrameRecord.frameId] = createSpriteDefaultSettings(
          currentFrameRecord,
          readSpriteCellPixels(),
          spriteBodyBounds.get(currentFrameRecord.frameId),
          spriteProjectDocument.source.startsWith(REGISTERED_SPRITE_PREFIX),
        );
      }
      refreshSpriteEditedViews();
      return currentActionName === spriteEditAction.undo
        ? '이전 편집 상태로 되돌렸습니다.'
        : '선택 프레임의 원본 설정을 복원했습니다. 저장 전 실행 취소할 수 있습니다.';
    };
    for (const currentActionName of Object.values(spriteEditAction)) {
      const currentButtonElement = findSpriteElement(currentActionName);
      if (currentButtonElement)
        currentButtonElement.onclick = () => {
          try {
            window.spriteEditorEditControls(currentActionName);
          } catch (currentErrorValue) {
            appendSpriteStatusMessage(currentErrorValue.message);
          }
        };
    }
    window.spriteEditorSaveControls = async (currentActionName) => {
      if (currentActionName !== SPRITE_SAVE_ACTION) throw Error('지원하지 않는 저장 명령입니다.');
      if (spriteBusyState) throw Error('에셋 로딩 또는 저장이 끝난 뒤 다시 시도하세요.');
      if (!spriteProjectDocument) throw Error('등록 에셋을 먼저 불러오세요.');
      const currentProjectSnapshot = structuredClone(spriteProjectDocument);
      spriteBusyState = true;
      updateSpriteControlStates();
      try {
        const savedProjectRecord = await requestSpriteManagementCommand(SPRITE_SAVE_COMMAND, {
          id: currentProjectSnapshot.source,
          document: currentProjectSnapshot,
        });
        if (currentProjectSnapshot.source === spriteProjectDocument?.source)
          spriteSavedSnapshot = JSON.stringify(currentProjectSnapshot);
        const currentSaveMessage = `정렬 시트 저장 완료 · ${savedProjectRecord.sheet.width}×${savedProjectRecord.sheet.height}px · ${savedProjectRecord.revision}`;
        appendSpriteStatusMessage(currentSaveMessage);
        renderSpriteEditorFrame();
        await refreshSpriteSavedHistory();
        return currentSaveMessage;
      } finally {
        spriteBusyState = false;
        updateSpriteControlStates();
      }
    };
    if (findSpriteElement('save'))
      findSpriteElement('save').onclick = async () => {
        try {
          await window.spriteEditorSaveControls(SPRITE_SAVE_ACTION);
        } catch (currentErrorValue) {
          appendSpriteStatusMessage(currentErrorValue.message);
        }
      };
    if (findSpriteElement('sheet-details'))
      findSpriteElement('sheet-details').ontoggle = refreshSpriteSheetOverview;
    spriteCanvasElement.onpointerdown = (currentPointerEvent) => {
      if (!spriteProjectDocument || spriteBusyState) return;
      const currentFrameSettings = readSpriteCurrentSettings(),
        currentPointerPosition = calculateSpritePointerPosition(
          { x: currentPointerEvent.clientX, y: currentPointerEvent.clientY },
          spriteCanvasElement.getBoundingClientRect(),
          readSpriteCellPixels(),
        ),
        currentOutputAnchor = calculateSpriteOutputAnchor(readSpriteCellPixels()),
        currentModeValue = readSpriteViewOption(spriteViewOption.mode);
      rememberSpriteDocumentChange();
      if (currentModeValue === spritePointerMode.move) {
        spriteDragOrigin = {
          point: currentPointerPosition,
          x: currentFrameSettings.x,
          y: currentFrameSettings.y,
        };
        spriteCanvasElement.setPointerCapture(currentPointerEvent.pointerId);
      } else {
        const sourcePointX =
            (currentPointerPosition.x - currentOutputAnchor.x - currentFrameSettings.x) /
              currentFrameSettings.scale +
            currentFrameSettings.anchorX,
          sourcePointY =
            (currentPointerPosition.y - currentOutputAnchor.y - currentFrameSettings.y) /
              currentFrameSettings.scale +
            currentFrameSettings.anchorY;
        const nextFrameSettings = { ...currentFrameSettings };
        if (currentModeValue === spritePointerMode.anchor) {
          nextFrameSettings.anchorX = Math.round(sourcePointX);
          nextFrameSettings.anchorY = Math.round(sourcePointY);
        } else
          nextFrameSettings[currentModeValue] = Math.round(
            currentModeValue === spritePointerMode.center ? sourcePointX : sourcePointY,
          );
        try {
          validateSpriteFrameSettings(nextFrameSettings);
          Object.assign(currentFrameSettings, nextFrameSettings);
        } catch (currentErrorValue) {
          appendSpriteStatusMessage(currentErrorValue.message);
        }
        refreshSpriteEditedViews();
      }
    };
    spriteCanvasElement.onpointermove = (currentPointerEvent) => {
      if (!spriteDragOrigin) return;
      const currentPointerPosition = calculateSpritePointerPosition(
          { x: currentPointerEvent.clientX, y: currentPointerEvent.clientY },
          spriteCanvasElement.getBoundingClientRect(),
          readSpriteCellPixels(),
        ),
        currentFrameSettings = readSpriteCurrentSettings();
      currentFrameSettings.x = Math.max(
        -8192,
        Math.min(8192, Math.round(spriteDragOrigin.x + currentPointerPosition.x - spriteDragOrigin.point.x)),
      );
      currentFrameSettings.y = Math.max(
        -8192,
        Math.min(8192, Math.round(spriteDragOrigin.y + currentPointerPosition.y - spriteDragOrigin.point.y)),
      );
      renderSpriteEditorFrame();
    };
    spriteCanvasElement.onpointerup = spriteCanvasElement.onpointercancel = () => {
      spriteDragOrigin = null;
      refreshSpriteEditedViews();
    };
    bindSpriteEditorLifecycle(window, document, {
      hasUnsavedChanges: () => spriteDirtyState,
      stopPlayback: stopSpritePlayback,
    });
    updateSpriteControlStates();
    try {
      const catalogResponseValue = await fetch(resolveSpriteUrl(SPRITE_CATALOG_ENDPOINT), {
        cache: 'no-store',
      });
      if (!catalogResponseValue.ok)
        throw Error('등록 스프라이트 목록을 불러오지 못했습니다. 관리도구 게시 상태를 확인하세요.');
      const sourceCatalogRecord = await catalogResponseValue.json();
      currentAssetChoices = sourceCatalogRecord.assets.map((currentAssetRecord) => [
        currentAssetRecord.label,
        currentAssetRecord.id,
      ]);
      if (findSpriteElement('asset'))
        findSpriteElement('asset').append(
          ...sourceCatalogRecord.assets.map(
            (currentAssetRecord) => new Option(currentAssetRecord.label, currentAssetRecord.id),
          ),
        );
      const savedAssetIdentifier = localStorage.getItem(SPRITE_SELECTED_SOURCE_KEY);
      const defaultAssetIdentifier = selectInitialSpriteAsset(sourceCatalogRecord.assets, savedAssetIdentifier);
      if (defaultAssetIdentifier !== null) {
        if (findSpriteElement('asset')) findSpriteElement('asset').value = defaultAssetIdentifier;
        await openSpriteSourceDocument(defaultAssetIdentifier);
      } else appendSpriteStatusMessage('검수할 에셋을 선택하세요.');
    } catch (currentErrorValue) {
      appendSpriteStatusMessage(currentErrorValue.message);
    }
  })();
